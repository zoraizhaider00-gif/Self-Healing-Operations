"""Platform telemetry for the Self-Healing Operations dashboard.

Every value returned here comes from a real source:

* Kubernetes API (nodes, deployments, pods, metrics.k8s.io)
* the self-healing controller's /status endpoint
* the peer site's /api/platform/site-summary endpoint
* Prometheus /api/v1/alerts and the Alertmanager webhook table
* the local SQLite database (healing events)

When a source cannot be reached the corresponding section is returned with
``available: false`` and a ``reason`` so the UI can say so explicitly.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import config
from app.db.models import HealingEvent, PlatformAlert
from app.services.k8s_client import K8sReadClient, KubernetesUnavailable


# ---------------------------------------------------------------------------
# Per-process runtime state (used by probes, chaos injection and /metrics)
# ---------------------------------------------------------------------------
class _RuntimeState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.started_at = time.time()
        self.forced_unhealthy = False
        self.forced_unhealthy_reason = ""
        self.request_count = 0
        self.health_failures = 0


RUNTIME = _RuntimeState()


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_k8s_time(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _age_seconds(value: Optional[str]) -> Optional[int]:
    ts = _parse_k8s_time(value)
    if not ts:
        return None
    return int((datetime.now(timezone.utc) - ts).total_seconds())


# ---------------------------------------------------------------------------
# Local application health
# ---------------------------------------------------------------------------
def database_ok(db: Session) -> tuple[bool, str]:
    try:
        db.execute(text("SELECT 1"))
        return True, ""
    except Exception as exc:  # pragma: no cover - defensive
        return False, str(exc)


def local_health(db: Session) -> dict[str, Any]:
    db_ok, db_err = database_ok(db)
    with RUNTIME.lock:
        forced = RUNTIME.forced_unhealthy
        reason = RUNTIME.forced_unhealthy_reason
    healthy = db_ok and not forced
    return {
        "status": "healthy" if healthy else "unhealthy",
        "pod": config.POD_NAME,
        "database": "ok" if db_ok else f"error: {db_err}",
        "fault_injected": forced,
        "fault_reason": reason,
        "uptime_seconds": int(time.time() - RUNTIME.started_at),
    }


# ---------------------------------------------------------------------------
# Kubernetes cluster view
# ---------------------------------------------------------------------------
def _node_view(node: dict[str, Any], usage: dict[str, dict[str, str]]) -> dict[str, Any]:
    meta = node.get("metadata", {})
    status = node.get("status", {})
    conditions = {c.get("type"): c.get("status") for c in status.get("conditions", [])}
    labels = meta.get("labels", {})
    roles = sorted(k.split("/", 1)[1] for k in labels if k.startswith("node-role.kubernetes.io/")) or ["worker"]
    name = meta.get("name", "")
    return {
        "name": name,
        "ready": conditions.get("Ready") == "True",
        "roles": roles,
        "kubelet_version": status.get("nodeInfo", {}).get("kubeletVersion", ""),
        "os_image": status.get("nodeInfo", {}).get("osImage", ""),
        "cpu_capacity": status.get("capacity", {}).get("cpu", ""),
        "memory_capacity": status.get("capacity", {}).get("memory", ""),
        "cpu_usage": usage.get(name, {}).get("cpu"),
        "memory_usage": usage.get(name, {}).get("memory"),
        "pressure": [k for k, v in conditions.items() if k != "Ready" and v == "True"],
        "internal_ip": next(
            (a.get("address") for a in status.get("addresses", []) if a.get("type") == "InternalIP"), ""
        ),
        "age_seconds": _age_seconds(meta.get("creationTimestamp")),
    }


def _deployment_view(dep: dict[str, Any]) -> dict[str, Any]:
    meta = dep.get("metadata", {})
    spec = dep.get("spec", {})
    status = dep.get("status", {})
    ann = meta.get("annotations", {}) or {}
    labels = meta.get("labels", {}) or {}
    desired = spec.get("replicas", 0) or 0
    ready = status.get("readyReplicas", 0) or 0
    containers = spec.get("template", {}).get("spec", {}).get("containers", [])
    return {
        "name": meta.get("name", ""),
        "desired": desired,
        "ready": ready,
        "available": status.get("availableReplicas", 0) or 0,
        "updated": status.get("updatedReplicas", 0) or 0,
        "min_replicas": int(ann.get("selfheal.nexus/min-replicas", 0) or 0),
        "managed": labels.get("selfheal.nexus/managed") == "true",
        "image": containers[0].get("image", "") if containers else "",
        "healthy": desired > 0 and ready >= desired,
        "strategy": spec.get("strategy", {}).get("type", ""),
    }


def _pod_view(pod: dict[str, Any]) -> dict[str, Any]:
    meta = pod.get("metadata", {})
    status = pod.get("status", {})
    cstatuses = status.get("containerStatuses", []) or []
    restarts = sum(int(c.get("restartCount", 0)) for c in cstatuses)
    ready = bool(cstatuses) and all(c.get("ready") for c in cstatuses)
    reason = ""
    for c in cstatuses:
        waiting = (c.get("state") or {}).get("waiting")
        if waiting:
            reason = waiting.get("reason", "")
            break
    last_term = ""
    for c in cstatuses:
        lt = (c.get("lastState") or {}).get("terminated")
        if lt:
            last_term = f"{lt.get('reason', '')} (exit {lt.get('exitCode')})"
    return {
        "name": meta.get("name", ""),
        "app": (meta.get("labels") or {}).get("app.kubernetes.io/name", ""),
        "phase": status.get("phase", ""),
        "ready": ready,
        "restarts": restarts,
        "reason": reason or ("Terminating" if meta.get("deletionTimestamp") else ""),
        "last_termination": last_term,
        "node": pod.get("spec", {}).get("nodeName", ""),
        "pod_ip": status.get("podIP", ""),
        "age_seconds": _age_seconds(meta.get("creationTimestamp")),
    }


def cluster_summary(client: Optional[K8sReadClient] = None) -> dict[str, Any]:
    client = client or K8sReadClient()
    if not client.available:
        return {"available": False, "reason": client.reason}
    ns = config.K8S_NAMESPACE
    try:
        nodes_raw = client.get("/api/v1/nodes").get("items", [])
        deps_raw = client.get(f"/apis/apps/v1/namespaces/{ns}/deployments").get("items", [])
        pods_raw = client.get(f"/api/v1/namespaces/{ns}/pods").get("items", [])
    except (KubernetesUnavailable, httpx.HTTPError) as exc:
        return {"available": False, "reason": str(exc)}

    usage: dict[str, dict[str, str]] = {}
    metrics_available = True
    try:
        for item in client.get("/apis/metrics.k8s.io/v1beta1/nodes").get("items", []):
            usage[item["metadata"]["name"]] = item.get("usage", {})
    except Exception:
        metrics_available = False

    nodes = [_node_view(n, usage) for n in nodes_raw]
    deployments = [_deployment_view(d) for d in deps_raw]
    pods = [_pod_view(p) for p in pods_raw]
    return {
        "available": True,
        "namespace": ns,
        "metrics_server": metrics_available,
        "nodes": nodes,
        "deployments": deployments,
        "pods": pods,
        "totals": {
            "nodes": len(nodes),
            "nodes_ready": sum(1 for n in nodes if n["ready"]),
            "deployments": len(deployments),
            "deployments_healthy": sum(1 for d in deployments if d["healthy"]),
            "pods": len(pods),
            "pods_ready": sum(1 for p in pods if p["ready"]),
            "restarts": sum(p["restarts"] for p in pods),
        },
    }


# ---------------------------------------------------------------------------
# Controller, peer site, Prometheus
# ---------------------------------------------------------------------------
def _http_json(url: str, headers: Optional[dict[str, str]] = None) -> tuple[Optional[dict[str, Any]], str, float]:
    started = time.perf_counter()
    try:
        r = httpx.get(url, headers=headers or {}, timeout=config.PLATFORM_HTTP_TIMEOUT)
        latency = round((time.perf_counter() - started) * 1000, 1)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}", latency
        return r.json(), "", latency
    except (httpx.HTTPError, ValueError) as exc:
        latency = round((time.perf_counter() - started) * 1000, 1)
        return None, f"{type(exc).__name__}: {exc}", latency


def controller_status() -> dict[str, Any]:
    if not config.CONTROLLER_URL:
        return {"available": False, "reason": "NEXUS_CONTROLLER_URL not configured."}
    data, err, latency = _http_json(f"{config.CONTROLLER_URL}/status")
    if data is None:
        return {"available": False, "reason": f"Controller unreachable ({err})."}
    data["available"] = True
    data["latency_ms"] = latency
    return data


def peer_site_summary() -> dict[str, Any]:
    if not config.PEER_SITE_URL:
        return {"configured": False, "reachable": False, "reason": "No peer site configured."}
    if not config.SITE_TOKEN:
        return {"configured": True, "reachable": False, "reason": "NEXUS_SITE_TOKEN not configured."}
    data, err, latency = _http_json(
        f"{config.PEER_SITE_URL}/api/platform/site-summary",
        headers={"X-Nexus-Site-Token": config.SITE_TOKEN},
    )
    if data is None:
        return {
            "configured": True,
            "reachable": False,
            "name": config.PEER_SITE_NAME,
            "url": config.PEER_SITE_URL,
            "latency_ms": latency,
            "reason": f"Peer site unreachable ({err}).",
        }
    return {"configured": True, "reachable": True, "latency_ms": latency, "url": config.PEER_SITE_URL, **data}


def prometheus_alerts() -> dict[str, Any]:
    if not config.PROMETHEUS_URL:
        return {"available": False, "reason": "Prometheus is not deployed at this site.", "alerts": []}
    data, err, _ = _http_json(f"{config.PROMETHEUS_URL}/api/v1/alerts")
    if data is None:
        return {"available": False, "reason": f"Prometheus unreachable ({err}).", "alerts": []}
    alerts = []
    for a in data.get("data", {}).get("alerts", []):
        labels = a.get("labels", {})
        alerts.append(
            {
                "alertname": labels.get("alertname", ""),
                "severity": labels.get("severity", "warning"),
                "site": labels.get("site", ""),
                "state": a.get("state", ""),
                "summary": (a.get("annotations") or {}).get("summary", ""),
                "active_at": a.get("activeAt", ""),
            }
        )
    return {"available": True, "alerts": alerts}


def prometheus_targets() -> dict[str, Any]:
    if not config.PROMETHEUS_URL:
        return {"available": False}
    data, err, _ = _http_json(f"{config.PROMETHEUS_URL}/api/v1/targets?state=active")
    if data is None:
        return {"available": False, "reason": err}
    targets = data.get("data", {}).get("activeTargets", [])
    return {
        "available": True,
        "total": len(targets),
        "up": sum(1 for t in targets if t.get("health") == "up"),
        "targets": [
            {"job": t.get("labels", {}).get("job", ""), "instance": t.get("labels", {}).get("instance", ""),
             "health": t.get("health", ""), "last_error": t.get("lastError", "")}
            for t in targets
        ],
    }


# ---------------------------------------------------------------------------
# Healing events
# ---------------------------------------------------------------------------
def serialize_event(e: HealingEvent) -> dict[str, Any]:
    return {
        "id": e.id,
        "timestamp": e.timestamp.isoformat(),
        "site": e.site,
        "source": e.source,
        "kind": e.kind,
        "condition": e.condition,
        "target": e.target,
        "action": e.action,
        "status": e.status,
        "incident_id": e.incident_id,
        "message": e.message,
        "details": e.details,
    }


def recent_events(db: Session, limit: int = 50, site: Optional[str] = None) -> list[dict[str, Any]]:
    q = db.query(HealingEvent)
    if site:
        q = q.filter(HealingEvent.site == site)
    return [serialize_event(e) for e in q.order_by(HealingEvent.timestamp.desc(), HealingEvent.id.desc()).limit(limit)]


def stored_alerts(db: Session, limit: int = 30) -> list[dict[str, Any]]:
    rows = db.query(PlatformAlert).order_by(PlatformAlert.received_at.desc()).limit(limit).all()
    return [
        {
            "alertname": r.alertname,
            "severity": r.severity,
            "status": r.status,
            "site": r.site,
            "summary": r.summary,
            "starts_at": r.starts_at,
            "ends_at": r.ends_at,
            "received_at": r.received_at.isoformat(),
        }
        for r in rows
    ]


def store_alertmanager_payload(db: Session, payload: dict[str, Any]) -> int:
    count = 0
    for a in payload.get("alerts", [])[:200]:
        labels = a.get("labels", {}) or {}
        db.add(
            PlatformAlert(
                fingerprint=str(a.get("fingerprint", ""))[:64],
                alertname=str(labels.get("alertname", "unknown"))[:120],
                severity=str(labels.get("severity", "warning"))[:30],
                status=str(a.get("status", "firing"))[:20],
                site=str(labels.get("site", ""))[:40],
                summary=str((a.get("annotations") or {}).get("summary", ""))[:2000],
                starts_at=str(a.get("startsAt", ""))[:40],
                ends_at=str(a.get("endsAt", ""))[:40],
                labels=json.dumps(labels)[:4000],
            )
        )
        count += 1
    db.commit()
    return count


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------
def site_summary(db: Session) -> dict[str, Any]:
    cluster = cluster_summary()
    controller = controller_status()
    app = local_health(db)
    return {
        "name": config.SITE_NAME,
        "role": config.SITE_ROLE,
        "region": config.SITE_REGION,
        "generated_at": utcnow_iso(),
        "status": evaluate_site_status(cluster, controller, app),
        "app": app,
        "cluster": cluster,
        "controller": controller,
    }


def evaluate_site_status(cluster: dict[str, Any], controller: dict[str, Any], app: dict[str, Any]) -> str:
    if app.get("status") != "healthy":
        return "degraded"
    if not cluster.get("available"):
        return "unknown"
    totals = cluster.get("totals", {})
    if totals.get("nodes_ready", 0) == 0:
        return "critical"
    managed = [d for d in cluster.get("deployments", []) if d.get("managed")]
    if any(d["ready"] == 0 and d["desired"] > 0 for d in managed):
        return "critical"
    if any(not d["healthy"] for d in managed) or totals.get("nodes_ready") != totals.get("nodes"):
        return "degraded"
    if controller.get("available") is False:
        return "degraded"
    return "healthy"


def overall_status(local: str, peer: dict[str, Any], firing_critical: int) -> str:
    states = [local]
    if peer.get("configured"):
        states.append(peer.get("status", "unreachable") if peer.get("reachable") else "unreachable")
    if "critical" in states and all(s in {"critical", "unreachable", "unknown"} for s in states):
        return "critical"
    if firing_critical or any(s != "healthy" for s in states):
        return "degraded"
    return "healthy"


def overview(db: Session) -> dict[str, Any]:
    local = site_summary(db)
    peer = peer_site_summary()
    alerts = prometheus_alerts()
    firing_critical = sum(1 for a in alerts["alerts"] if a["state"] == "firing" and a["severity"] == "critical")
    return {
        "generated_at": utcnow_iso(),
        "overall_status": overall_status(local["status"], peer, firing_critical),
        "local_site": local,
        "peer_site": peer,
        "alerts": alerts,
        "alert_history": stored_alerts(db),
        "events": recent_events(db, limit=40),
        "monitoring": {
            "prometheus_url_configured": bool(config.PROMETHEUS_URL),
            "grafana_url": config.GRAFANA_URL,
            "targets": prometheus_targets(),
        },
        "chaos_enabled": config.CHAOS_ENABLED,
    }


def metrics_text(db: Session) -> str:
    """Prometheus exposition format for this backend process."""
    db_ok, _ = database_ok(db)
    with RUNTIME.lock:
        forced = RUNTIME.forced_unhealthy
        req = RUNTIME.request_count
        fails = RUNTIME.health_failures
    healthy = 1 if db_ok and not forced else 0
    events_total = db.query(HealingEvent).count()
    site = config.SITE_NAME
    lines = [
        "# HELP nexus_backend_up Backend self-reported health (1 healthy, 0 unhealthy).",
        "# TYPE nexus_backend_up gauge",
        f'nexus_backend_up{{site="{site}",pod="{config.POD_NAME}"}} {healthy}',
        "# HELP nexus_backend_requests_total HTTP requests served by this process.",
        "# TYPE nexus_backend_requests_total counter",
        f'nexus_backend_requests_total{{site="{site}",pod="{config.POD_NAME}"}} {req}',
        "# HELP nexus_backend_health_failures_total Failed readiness/liveness evaluations.",
        "# TYPE nexus_backend_health_failures_total counter",
        f'nexus_backend_health_failures_total{{site="{site}",pod="{config.POD_NAME}"}} {fails}',
        "# HELP nexus_healing_events_recorded Healing events stored in the site database.",
        "# TYPE nexus_healing_events_recorded gauge",
        f'nexus_healing_events_recorded{{site="{site}"}} {events_total}',
        "# HELP nexus_backend_uptime_seconds Process uptime.",
        "# TYPE nexus_backend_uptime_seconds gauge",
        f'nexus_backend_uptime_seconds{{site="{site}",pod="{config.POD_NAME}"}} {int(time.time() - RUNTIME.started_at)}',
    ]
    return "\n".join(lines) + "\n"
