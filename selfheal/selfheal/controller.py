"""NEXUS self-healing controller.

A small reconcile loop that complements Kubernetes' built-in recovery
(ReplicaSets, liveness/readiness probes) with the cases Kubernetes does not
handle on its own, and records every detection, action and verification.

Lifecycle of an incident
------------------------
1. DETECT   - a rule reports a failure condition (after its threshold).
2. RECORD   - a ``detection`` event is emitted and an incident is opened.
3. ACT      - if the ActionGuard allows it (cooldown + hourly budget), a safe
              recovery action is executed; an ``action`` event is emitted.
4. VERIFY   - on later loops the rule is re-evaluated; when the condition
              clears a ``verification`` event with the recovery time is
              emitted and the incident is closed. If the budget is exhausted
              an ``escalation`` event asks for a human and no further actions
              are taken for that target (no uncontrolled restart loops).

Rules
-----
replicas_degraded    ready < desired. Kubernetes-native recovery is observed
                     and timed; only after ``degraded_grace`` seconds does the
                     controller intervene with a rollout restart.
replica_reduction    spec.replicas below the ``selfheal.nexus/min-replicas``
                     floor (e.g. someone scaled to 0) -> scale back up.
crashloop            container in CrashLoopBackOff with many restarts ->
                     delete the pod so a fresh one is scheduled.
pod_not_ready        pod Running but NotReady longer than ``notready_grace``
                     (readiness failures are not fixed by Kubernetes) ->
                     delete the pod.
endpoint_unhealthy   HTTP health check of a Service fails N times in a row ->
                     rollout restart of the owning Deployment.
peer_site_unreachable the other site's health endpoint fails N times. On a
                     standby site the controller promotes itself by scaling
                     managed Deployments to ``selfheal.nexus/promoted-replicas``
                     and demotes again once the primary is healthy.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Optional

import httpx

from selfheal.k8s import InClusterKubeClient, K8sError, KubeClient

log = logging.getLogger("selfheal")

ANN_MIN = "selfheal.nexus/min-replicas"
ANN_PROMOTED = "selfheal.nexus/promoted-replicas"


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes"}


@dataclass
class Config:
    namespace: str = "nexus"
    site: str = "site-a"
    role: str = "primary"  # primary | standby
    interval: int = 10
    selector: str = "selfheal.nexus/managed=true"
    endpoints: dict[str, str] = field(default_factory=dict)  # deployment -> URL
    endpoint_fail_threshold: int = 3
    cooldown_seconds: int = 90
    max_actions_per_hour: int = 6
    verify_timeout_seconds: int = 180
    crashloop_restart_threshold: int = 5
    notready_grace_seconds: int = 120
    degraded_grace_seconds: int = 240
    peer_url: str = ""
    peer_name: str = ""
    peer_fail_threshold: int = 3
    peer_recover_threshold: int = 3
    promotion_enabled: bool = True
    backend_url: str = ""
    controller_token: str = ""
    dry_run: bool = False
    http_timeout: float = 2.5
    port: int = 8080

    @classmethod
    def from_env(cls) -> "Config":
        endpoints: dict[str, str] = {}
        for item in os.getenv("SELFHEAL_ENDPOINTS", "").split(","):
            if "|" in item:
                dep, url = item.split("|", 1)
                endpoints[dep.strip()] = url.strip()
        return cls(
            namespace=os.getenv("SELFHEAL_NAMESPACE", os.getenv("POD_NAMESPACE", "nexus")),
            site=os.getenv("SELFHEAL_SITE", "site-a"),
            role=os.getenv("SELFHEAL_ROLE", "primary"),
            interval=_env_int("SELFHEAL_INTERVAL", 10),
            selector=os.getenv("SELFHEAL_SELECTOR", "selfheal.nexus/managed=true"),
            endpoints=endpoints,
            endpoint_fail_threshold=_env_int("SELFHEAL_ENDPOINT_FAIL_THRESHOLD", 3),
            cooldown_seconds=_env_int("SELFHEAL_COOLDOWN_SECONDS", 90),
            max_actions_per_hour=_env_int("SELFHEAL_MAX_ACTIONS_PER_HOUR", 6),
            verify_timeout_seconds=_env_int("SELFHEAL_VERIFY_TIMEOUT_SECONDS", 180),
            crashloop_restart_threshold=_env_int("SELFHEAL_CRASHLOOP_RESTARTS", 5),
            notready_grace_seconds=_env_int("SELFHEAL_NOTREADY_GRACE_SECONDS", 120),
            degraded_grace_seconds=_env_int("SELFHEAL_DEGRADED_GRACE_SECONDS", 240),
            peer_url=os.getenv("SELFHEAL_PEER_URL", "").rstrip("/"),
            peer_name=os.getenv("SELFHEAL_PEER_NAME", ""),
            peer_fail_threshold=_env_int("SELFHEAL_PEER_FAIL_THRESHOLD", 3),
            peer_recover_threshold=_env_int("SELFHEAL_PEER_RECOVER_THRESHOLD", 3),
            promotion_enabled=_env_bool("SELFHEAL_PROMOTION_ENABLED", True),
            backend_url=os.getenv("SELFHEAL_BACKEND_URL", "").rstrip("/"),
            controller_token=os.getenv("NEXUS_CONTROLLER_TOKEN", "").strip(),
            dry_run=_env_bool("SELFHEAL_DRY_RUN", False),
            http_timeout=float(os.getenv("SELFHEAL_HTTP_TIMEOUT", "2.5")),
            port=_env_int("SELFHEAL_PORT", 8080),
        )


# ---------------------------------------------------------------------------
# Safety: cooldown + hourly action budget per target
# ---------------------------------------------------------------------------
class ActionGuard:
    def __init__(self, cooldown: int, max_per_hour: int, clock: Callable[[], float]) -> None:
        self.cooldown = cooldown
        self.max_per_hour = max_per_hour
        self.clock = clock
        self.history: dict[str, deque[float]] = {}

    def check(self, target: str) -> tuple[bool, str]:
        now = self.clock()
        h = self.history.setdefault(target, deque())
        while h and now - h[0] > 3600:
            h.popleft()
        if h and now - h[-1] < self.cooldown:
            return False, f"cooldown ({int(self.cooldown - (now - h[-1]))}s remaining)"
        if len(h) >= self.max_per_hour:
            return False, "budget_exhausted"
        return True, ""

    def record(self, target: str) -> None:
        self.history.setdefault(target, deque()).append(self.clock())

    def snapshot(self) -> dict[str, int]:
        now = self.clock()
        return {t: sum(1 for x in h if now - x <= 3600) for t, h in self.history.items()}


# ---------------------------------------------------------------------------
# Incidents and findings
# ---------------------------------------------------------------------------
@dataclass
class Finding:
    key: str  # unique per condition+target, e.g. "crashloop:nexus-backend-xyz"
    condition: str
    target: str  # human readable target
    guard_target: str  # budget bucket (usually the deployment)
    message: str
    action_name: str = ""  # "" means observe only (Kubernetes-native recovery)
    action: Optional[Callable[[], None]] = None


@dataclass
class Incident:
    id: str
    condition: str
    target: str
    guard_target: str
    opened_at: float
    last_action_at: Optional[float] = None
    actions: int = 0
    escalated: bool = False
    message: str = ""


# ---------------------------------------------------------------------------
# Metrics (Prometheus text format, no external dependency)
# ---------------------------------------------------------------------------
class Metrics:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}
        self.gauges: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}

    def inc(self, name: str, value: float = 1, **labels: str) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self.lock:
            self.counters[key] = self.counters.get(key, 0) + value

    def set(self, name: str, value: float, **labels: str) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self.lock:
            self.gauges[key] = value

    def clear_gauge(self, name: str) -> None:
        with self.lock:
            for k in [k for k in self.gauges if k[0] == name]:
                del self.gauges[k]

    def render(self, site: str) -> str:
        out: list[str] = []
        with self.lock:
            for kind, store in (("counter", self.counters), ("gauge", self.gauges)):
                names = sorted({k[0] for k in store})
                for n in names:
                    out.append(f"# TYPE {n} {kind}")
                    for (name, labels), v in sorted(store.items()):
                        if name != n:
                            continue
                        lbl = ",".join([f'site="{site}"'] + [f'{k}="{val}"' for k, val in labels])
                        out.append(f"{name}{{{lbl}}} {v}")
        return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# HTTP prober (injectable for tests)
# ---------------------------------------------------------------------------
class HttpProber:
    def __init__(self, timeout: float) -> None:
        self.timeout = timeout

    def check(self, url: str) -> tuple[bool, str, float]:
        start = time.perf_counter()
        try:
            r = httpx.get(url, timeout=self.timeout)
            ms = (time.perf_counter() - start) * 1000
            return r.status_code < 400, f"HTTP {r.status_code}", ms
        except httpx.HTTPError as exc:
            return False, type(exc).__name__, (time.perf_counter() - start) * 1000


# ---------------------------------------------------------------------------
# Controller
# ---------------------------------------------------------------------------
class Controller:
    def __init__(
        self,
        cfg: Config,
        kube: KubeClient,
        prober: Optional[HttpProber] = None,
        clock: Callable[[], float] = time.time,
        reporter: Optional[Callable[[list[dict[str, Any]]], bool]] = None,
    ) -> None:
        self.cfg = cfg
        self.kube = kube
        self.prober = prober or HttpProber(cfg.http_timeout)
        self.clock = clock
        self.guard = ActionGuard(cfg.cooldown_seconds, cfg.max_actions_per_hour, clock)
        self.metrics = Metrics()
        self.incidents: dict[str, Incident] = {}
        self.events: deque[dict[str, Any]] = deque(maxlen=100)
        self.outbox: deque[dict[str, Any]] = deque(maxlen=500)
        self.reporter = reporter if reporter is not None else self._report_to_backend
        self.endpoint_failures: dict[str, int] = {}
        self.notready_since: dict[str, float] = {}
        self.endpoint_seen_ok: set[str] = set()
        self.endpoint_cold_failures = 0
        self.prev_pods_by_rs: Optional[dict[str, set[str]]] = None
        self.prev_restarts: dict[str, int] = {}
        self.controller_deleted: set[str] = set()
        # incident_id -> (condition, target, pods that must become Ready, opened_at)
        self.pending_native: dict[str, tuple[str, str, set[str], float]] = {}
        self.peer_failures = 0
        self.peer_successes = 0
        self.peer_up: Optional[bool] = None
        self.peer_last_error = ""
        self.peer_latency_ms: Optional[float] = None
        self.promoted = False
        self.last_loop: Optional[float] = None
        self.last_error = ""
        self.deployments_view: list[dict[str, Any]] = []
        self.lock = threading.Lock()

    # ----------------------------------------------------------- events
    def emit(self, kind: str, condition: str, target: str, status: str, message: str,
             action: str = "", incident_id: str = "", details: Optional[dict[str, Any]] = None) -> None:
        ev = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock())),
            "site": self.cfg.site,
            "source": "selfheal-controller",
            "kind": kind,
            "condition": condition,
            "target": target[:160],
            "action": action,
            "status": status,
            "incident_id": incident_id,
            "message": message[:2000],
            "details": json.dumps(details or {})[:4000],
        }
        log.info("event %s", json.dumps(ev))
        with self.lock:
            self.events.appendleft(ev)
            self.outbox.append(ev)
        if kind == "detection":
            self.metrics.inc("selfheal_detections_total", condition=condition)

    def _report_to_backend(self, batch: list[dict[str, Any]]) -> bool:
        if not self.cfg.backend_url or not self.cfg.controller_token:
            return False
        payload = {"events": [{k: v for k, v in e.items() if k != "timestamp"} for e in batch]}
        try:
            r = httpx.post(
                f"{self.cfg.backend_url}/api/platform/events",
                json=payload,
                headers={"X-Nexus-Controller-Token": self.cfg.controller_token},
                timeout=self.cfg.http_timeout,
            )
            return r.status_code == 201
        except httpx.HTTPError:
            return False

    def flush_events(self) -> None:
        with self.lock:
            batch = list(self.outbox)[:100]
        if not batch:
            return
        if self.reporter(batch):
            with self.lock:
                for _ in batch:
                    self.outbox.popleft()
            self.metrics.set("selfheal_event_outbox", len(self.outbox))
        else:
            self.metrics.inc("selfheal_event_report_failures_total")
            self.metrics.set("selfheal_event_outbox", len(self.outbox))

    # ----------------------------------------------------------- rules
    def _floor(self, dep: dict[str, Any]) -> int:
        ann = dep.get("metadata", {}).get("annotations", {}) or {}
        floor = int(ann.get(ANN_MIN, 0) or 0)
        if self.promoted:
            floor = max(floor, int(ann.get(ANN_PROMOTED, 0) or 0))
        return floor

    def evaluate(self, deployments: list[dict[str, Any]], pods: list[dict[str, Any]]) -> list[Finding]:
        ns = self.cfg.namespace
        findings: list[Finding] = []
        now = self.clock()
        dep_names = {d["metadata"]["name"] for d in deployments}

        for dep in deployments:
            name = dep["metadata"]["name"]
            spec_replicas = int(dep.get("spec", {}).get("replicas", 0) or 0)
            ready = int(dep.get("status", {}).get("readyReplicas", 0) or 0)
            floor = self._floor(dep)
            self.metrics.set("selfheal_deployment_desired_replicas", spec_replicas, deployment=name)
            self.metrics.set("selfheal_deployment_ready_replicas", ready, deployment=name)
            self.metrics.set("selfheal_deployment_min_replicas", floor, deployment=name)

            if floor and spec_replicas < floor:
                findings.append(Finding(
                    key=f"replica_reduction:{name}", condition="replica_reduction", target=f"deployment/{name}",
                    guard_target=name, action_name=f"scale {spec_replicas}->{floor}",
                    message=f"spec.replicas={spec_replicas} is below the self-healing floor of {floor}",
                    action=lambda n=name, f=floor: self.kube.scale_deployment(ns, n, f),
                ))
            elif spec_replicas > 0 and ready < spec_replicas:
                key = f"replicas_degraded:{name}"
                inc = self.incidents.get(key)
                age = now - inc.opened_at if inc else 0
                escalate = age >= self.cfg.degraded_grace_seconds
                findings.append(Finding(
                    key=key, condition="replicas_degraded", target=f"deployment/{name}", guard_target=name,
                    message=f"{ready}/{spec_replicas} replicas ready"
                    + ("" if escalate else " - Kubernetes ReplicaSet recovery in progress"),
                    action_name="rollout restart" if escalate else "",
                    action=(lambda n=name: self.kube.restart_deployment(ns, n)) if escalate else None,
                ))

        live_pods: set[str] = set()
        ready_pods: set[str] = set()
        cur_by_rs: dict[str, set[str]] = {}
        cur_restarts: dict[str, int] = {}
        not_ready_by_dep: dict[str, int] = {n: 0 for n in dep_names}
        for pod in pods:
            meta = pod.get("metadata", {})
            pname = meta.get("name", "")
            if meta.get("deletionTimestamp"):
                continue
            live_pods.add(pname)
            owner = self._owner_deployment(pod, dep_names)
            statuses = pod.get("status", {}).get("containerStatuses", []) or []
            rs = next((r.get("name", "") for r in meta.get("ownerReferences", []) or [] if r.get("kind") == "ReplicaSet"), "")
            if rs:
                cur_by_rs.setdefault(rs, set()).add(pname)
            cur_restarts[pname] = sum(int(c.get("restartCount", 0)) for c in statuses)
            if bool(statuses) and all(c.get("ready") for c in statuses):
                ready_pods.add(pname)
            crash = next(
                (c for c in statuses
                 if ((c.get("state") or {}).get("waiting") or {}).get("reason") == "CrashLoopBackOff"
                 and int(c.get("restartCount", 0)) >= self.cfg.crashloop_restart_threshold),
                None,
            )
            if crash:
                if owner:
                    not_ready_by_dep[owner] = not_ready_by_dep.get(owner, 0) + 1
                findings.append(Finding(
                    key=f"crashloop:{pname}", condition="crashloop", target=f"pod/{pname}",
                    guard_target=owner or pname, action_name="delete pod",
                    message=f"container {crash.get('name')} in CrashLoopBackOff after {crash.get('restartCount')} restarts",
                    action=lambda p=pname: self._delete_pod(p),
                ))
                continue
            phase = pod.get("status", {}).get("phase")
            ready = bool(statuses) and all(c.get("ready") for c in statuses)
            if not ready and owner:
                not_ready_by_dep[owner] = not_ready_by_dep.get(owner, 0) + 1
            if phase == "Running" and not ready:
                since = self.notready_since.setdefault(pname, now)
                if now - since >= self.cfg.notready_grace_seconds:
                    findings.append(Finding(
                        key=f"pod_not_ready:{pname}", condition="pod_not_ready", target=f"pod/{pname}",
                        guard_target=owner or pname, action_name="delete pod",
                        message=f"pod Running but NotReady for {int(now - since)}s (readiness probe failing)",
                        action=lambda p=pname: self._delete_pod(p),
                    ))
            else:
                self.notready_since.pop(pname, None)
        for dep_name, count in not_ready_by_dep.items():
            self.metrics.set("selfheal_pods_not_ready", count, deployment=dep_name)
        for gone in set(self.notready_since) - live_pods:
            self.notready_since.pop(gone, None)
        self._track_native_recovery(cur_by_rs, cur_restarts, ready_pods, now)

        for dep_name, url in self.cfg.endpoints.items():
            ok, detail, ms = self.prober.check(url)
            self.metrics.set("selfheal_endpoint_up", 1 if ok else 0, deployment=dep_name)
            self.metrics.set("selfheal_endpoint_latency_ms", round(ms, 1), deployment=dep_name)
            if ok:
                self.endpoint_failures[dep_name] = 0
                self.endpoint_seen_ok.add(dep_name)
                continue
            self.endpoint_failures[dep_name] = self.endpoint_failures.get(dep_name, 0) + 1
            n = self.endpoint_failures[dep_name]
            # Warm-up: an endpoint that has never answered since the controller
            # started (fresh deployment, pods still starting) gets a 4x longer
            # threshold, so a normal cold start never triggers a restart.
            threshold = self.cfg.endpoint_fail_threshold
            if dep_name not in self.endpoint_seen_ok:
                threshold *= 4
            if n >= threshold:
                findings.append(Finding(
                    key=f"endpoint_unhealthy:{dep_name}", condition="endpoint_unhealthy",
                    target=f"service-endpoint/{dep_name}", guard_target=dep_name, action_name="rollout restart",
                    message=f"{url} failed {n} consecutive checks ({detail})",
                    action=lambda d=dep_name: self.kube.restart_deployment(ns, d),
                ))
        return findings

    def _delete_pod(self, name: str) -> None:
        self.controller_deleted.add(name)
        self.kube.delete_pod(self.cfg.namespace, name)

    def _track_native_recovery(self, cur_by_rs: dict[str, set[str]], cur_restarts: dict[str, int],
                               ready_pods: set[str], now: float) -> None:
        """Record recoveries Kubernetes completes between two controller loops.

        * pod_replaced: a pod vanished from a ReplicaSet (deleted, evicted,
          node lost) and the same ReplicaSet created a replacement. Rollouts
          (new ReplicaSet) and scale-downs (no replacement) are ignored.
        * container_restart: restartCount went up (crash or liveness failure).
        The verification is emitted once the replacement/restarted pod is Ready,
        so even sub-interval recoveries appear in the recovery history.
        """
        if self.prev_pods_by_rs is not None:
            for rs, before in self.prev_pods_by_rs.items():
                after = cur_by_rs.get(rs, set())
                lost = before - after - self.controller_deleted
                added = after - before
                if lost and added:
                    inc_id = uuid.uuid4().hex[:12]
                    dep = rs.rsplit("-", 1)[0]
                    self.emit("detection", "pod_replaced", f"deployment/{dep}", "detected",
                              f"pod(s) {', '.join(sorted(lost))} disappeared; ReplicaSet created "
                              f"{', '.join(sorted(added))}", action="observe", incident_id=inc_id)
                    self.metrics.inc("selfheal_native_recoveries_observed_total", kind="pod_replaced")
                    self.pending_native[inc_id] = ("pod_replaced", f"deployment/{dep}", set(added), now)
            for name, count in cur_restarts.items():
                old = self.prev_restarts.get(name)
                if old is not None and count > old:
                    inc_id = uuid.uuid4().hex[:12]
                    self.emit("detection", "container_restart", f"pod/{name}", "detected",
                              f"restartCount {old} -> {count} (container crashed or failed its liveness probe)",
                              action="observe", incident_id=inc_id)
                    self.metrics.inc("selfheal_native_recoveries_observed_total", kind="container_restart")
                    self.pending_native[inc_id] = ("container_restart", f"pod/{name}", {name}, now)
        for inc_id, (cond, target, pods, opened) in list(self.pending_native.items()):
            alive = pods & set(cur_restarts)
            if alive and alive <= ready_pods:
                self.emit("verification", cond, target, "succeeded",
                          f"recovered by Kubernetes ({', '.join(sorted(alive))} Ready)", incident_id=inc_id,
                          details={"observed_recovery_seconds": round(now - opened, 1), "controller_actions": 0})
                del self.pending_native[inc_id]
            elif not alive or now - opened > self.cfg.verify_timeout_seconds * 3:
                del self.pending_native[inc_id]  # pod gone again; other rules take over
        self.prev_pods_by_rs = {k: set(v) for k, v in cur_by_rs.items()}
        self.prev_restarts = dict(cur_restarts)
        # forget controller-initiated deletions once the pod is gone (already excluded above)
        self.controller_deleted &= set(cur_restarts)

    @staticmethod
    def _owner_deployment(pod: dict[str, Any], dep_names: set[str]) -> str:
        for ref in pod.get("metadata", {}).get("ownerReferences", []) or []:
            if ref.get("kind") == "ReplicaSet":
                rs = ref.get("name", "")
                base = rs.rsplit("-", 1)[0]
                if base in dep_names:
                    return base
        return ""

    # ----------------------------------------------------------- peer site
    def check_peer(self, deployments: list[dict[str, Any]]) -> list[Finding]:
        if not self.cfg.peer_url:
            return []
        ok, detail, ms = self.prober.check(f"{self.cfg.peer_url}/api/health")
        self.peer_latency_ms = round(ms, 1)
        if ok:
            self.peer_successes += 1
            self.peer_failures = 0
        else:
            self.peer_failures += 1
            self.peer_successes = 0
            self.peer_last_error = detail
        if self.peer_failures >= self.cfg.peer_fail_threshold:
            self.peer_up = False
        elif self.peer_successes >= self.cfg.peer_recover_threshold or self.peer_up is None and ok:
            self.peer_up = True
        self.metrics.set("selfheal_peer_up", 1 if self.peer_up else 0, peer=self.cfg.peer_name or "peer")
        self.metrics.set("selfheal_peer_latency_ms", self.peer_latency_ms, peer=self.cfg.peer_name or "peer")

        findings: list[Finding] = []
        if self.peer_up is False:
            can_promote = self.cfg.role == "standby" and self.cfg.promotion_enabled and not self.promoted
            findings.append(Finding(
                key="peer_site_unreachable", condition="peer_site_unreachable",
                target=f"site/{self.cfg.peer_name or 'peer'}", guard_target="site-promotion",
                message=f"peer health check failed {self.peer_failures} times ({self.peer_last_error})",
                action_name="promote standby site" if can_promote else "",
                action=(lambda: self._set_promoted(True, deployments)) if can_promote else None,
            ))
        elif self.peer_up and self.promoted:
            # Primary is back: demote (scale back to standby floor). This is a
            # deliberate, guarded action recorded as its own incident.
            ok_guard, reason = self.guard.check("site-promotion-demote")
            if ok_guard:
                self.guard.record("site-promotion-demote")
                inc_id = uuid.uuid4().hex[:12]
                self.emit("detection", "peer_site_recovered", f"site/{self.cfg.peer_name}", "detected",
                          f"primary site healthy for {self.peer_successes} checks", incident_id=inc_id)
                try:
                    self._set_promoted(False, deployments)
                    self.emit("action", "peer_site_recovered", f"site/{self.cfg.site}", "succeeded",
                              "standby site demoted back to standby replica floor",
                              action="demote standby site", incident_id=inc_id)
                except K8sError as exc:
                    self.emit("action", "peer_site_recovered", f"site/{self.cfg.site}", "failed", str(exc),
                              action="demote standby site", incident_id=inc_id)
        return findings

    def _set_promoted(self, promoted: bool, deployments: list[dict[str, Any]]) -> None:
        ns = self.cfg.namespace
        previous = self.promoted
        self.promoted = promoted
        try:
            for dep in deployments:
                name = dep["metadata"]["name"]
                current = int(dep.get("spec", {}).get("replicas", 0) or 0)
                target = self._floor(dep)
                if target and target != current and (promoted and target > current or not promoted):
                    if not self.cfg.dry_run:
                        self.kube.scale_deployment(ns, name, target)
        except K8sError:
            self.promoted = previous
            raise
        self.metrics.set("selfheal_promoted", 1 if self.promoted else 0)

    # ----------------------------------------------------------- incident engine
    def process(self, findings: list[Finding]) -> None:
        now = self.clock()
        active_keys = {f.key for f in findings}

        for f in findings:
            inc = self.incidents.get(f.key)
            if inc is None:
                inc = Incident(id=uuid.uuid4().hex[:12], condition=f.condition, target=f.target,
                               guard_target=f.guard_target, opened_at=now, message=f.message)
                self.incidents[f.key] = inc
                self.emit("detection", f.condition, f.target, "detected", f.message,
                          action=f.action_name or "observe", incident_id=inc.id)
            inc.message = f.message
            if not f.action or inc.escalated:
                continue
            if inc.last_action_at is not None and now - inc.last_action_at < self.cfg.verify_timeout_seconds:
                continue  # still waiting for the previous action to take effect
            if inc.last_action_at is not None:
                self.emit("verification", f.condition, f.target, "failed",
                          f"condition persisted {int(now - inc.last_action_at)}s after '{f.action_name}'",
                          action=f.action_name, incident_id=inc.id)
            allowed, reason = self.guard.check(f.guard_target)
            if not allowed:
                if reason == "budget_exhausted":
                    inc.escalated = True
                    self.metrics.inc("selfheal_escalations_total", condition=f.condition)
                    self.emit("escalation", f.condition, f.target, "skipped",
                              f"action budget ({self.cfg.max_actions_per_hour}/h) exhausted for "
                              f"{f.guard_target}; manual intervention required", action=f.action_name,
                              incident_id=inc.id)
                continue
            self.guard.record(f.guard_target)
            inc.last_action_at = now
            inc.actions += 1
            if self.cfg.dry_run:
                self.metrics.inc("selfheal_actions_total", action=f.action_name, result="dry_run")
                self.emit("action", f.condition, f.target, "skipped", f"DRY RUN: would {f.action_name}",
                          action=f.action_name, incident_id=inc.id)
                continue
            try:
                f.action()
                self.metrics.inc("selfheal_actions_total", action=f.action_name, result="succeeded")
                self.emit("action", f.condition, f.target, "succeeded",
                          f"executed '{f.action_name}' (attempt {inc.actions})", action=f.action_name,
                          incident_id=inc.id)
            except K8sError as exc:
                self.metrics.inc("selfheal_actions_total", action=f.action_name, result="failed")
                self.emit("action", f.condition, f.target, "failed", f"'{f.action_name}' failed: {exc}",
                          action=f.action_name, incident_id=inc.id)

        for key in [k for k in self.incidents if k not in active_keys]:
            inc = self.incidents.pop(key)
            duration = now - inc.opened_at
            self.metrics.set("selfheal_last_recovery_seconds", round(duration, 1), condition=inc.condition)
            self.metrics.inc("selfheal_recoveries_total", condition=inc.condition)
            if inc.actions:
                how = "after controller action"
            elif inc.condition.startswith("peer_site"):
                how = "when the inter-site link/peer recovered (no action needed)"
            else:
                how = "by Kubernetes-native recovery"
            self.emit("verification", inc.condition, inc.target, "succeeded",
                      f"condition cleared {how} in {duration:.0f}s", incident_id=inc.id,
                      details={"recovery_seconds": round(duration, 1), "controller_actions": inc.actions})
        self.metrics.set("selfheal_incidents_open", len(self.incidents))

    # ----------------------------------------------------------- loop
    def run_once(self) -> None:
        start = self.clock()
        try:
            deployments = self.kube.list_deployments(self.cfg.namespace, self.cfg.selector)
            pods = self.kube.list_pods(self.cfg.namespace, self.cfg.selector)
            findings = self.evaluate(deployments, pods)
            findings += self.check_peer(deployments)
            self.process(findings)
            self.deployments_view = [
                {
                    "name": d["metadata"]["name"],
                    "desired": int(d.get("spec", {}).get("replicas", 0) or 0),
                    "ready": int(d.get("status", {}).get("readyReplicas", 0) or 0),
                    "floor": self._floor(d),
                }
                for d in deployments
            ]
            self.last_error = ""
        except K8sError as exc:
            self.last_error = str(exc)
            self.metrics.inc("selfheal_loop_errors_total")
            log.error("reconcile failed: %s", exc)
        self.flush_events()
        self.last_loop = self.clock()
        self.metrics.set("selfheal_last_loop_timestamp", self.last_loop)
        self.metrics.set("selfheal_loop_duration_seconds", round(self.last_loop - start, 3))

    def status(self) -> dict[str, Any]:
        now = self.clock()
        with self.lock:
            events = list(self.events)[:30]
        return {
            "site": self.cfg.site,
            "role": self.cfg.role,
            "promoted": self.promoted,
            "effective_role": "primary (promoted)" if self.promoted else self.cfg.role,
            "dry_run": self.cfg.dry_run,
            "interval_seconds": self.cfg.interval,
            "last_loop_age_seconds": None if self.last_loop is None else round(now - self.last_loop, 1),
            "last_error": self.last_error,
            "peer": {
                "name": self.cfg.peer_name,
                "configured": bool(self.cfg.peer_url),
                "up": self.peer_up,
                "consecutive_failures": self.peer_failures,
                "latency_ms": self.peer_latency_ms,
                "last_error": self.peer_last_error,
            },
            "deployments": self.deployments_view,
            "open_incidents": [
                {"id": i.id, "condition": i.condition, "target": i.target, "open_seconds": int(now - i.opened_at),
                 "actions": i.actions, "escalated": i.escalated, "message": i.message}
                for i in self.incidents.values()
            ],
            "action_budget": {"max_per_hour": self.cfg.max_actions_per_hour,
                              "cooldown_seconds": self.cfg.cooldown_seconds, "used": self.guard.snapshot()},
            "unreported_events": len(self.outbox),
            "recent_events": events,
        }

    def healthy(self) -> bool:
        return self.last_loop is not None and self.clock() - self.last_loop < max(60, self.cfg.interval * 6)


# ---------------------------------------------------------------------------
# HTTP endpoints: /healthz /status /metrics
# ---------------------------------------------------------------------------
def make_handler(ctrl: Controller):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: str, ctype: str) -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/healthz":
                ok = ctrl.healthy() or ctrl.last_loop is None
                self._send(200 if ok else 503, json.dumps({"ok": ok}), "application/json")
            elif self.path == "/status":
                self._send(200, json.dumps(ctrl.status()), "application/json")
            elif self.path == "/metrics":
                self._send(200, ctrl.metrics.render(ctrl.cfg.site), "text/plain; version=0.0.4")
            else:
                self._send(404, '{"error":"not found"}', "application/json")

        def log_message(self, *_args: Any) -> None:
            return

    return Handler


def main() -> None:
    logging.basicConfig(level=os.getenv("SELFHEAL_LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    cfg = Config.from_env()
    kube = InClusterKubeClient()
    ctrl = Controller(cfg, kube)
    server = ThreadingHTTPServer(("0.0.0.0", cfg.port), make_handler(ctrl))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("selfheal controller started site=%s role=%s dry_run=%s endpoints=%s peer=%s",
             cfg.site, cfg.role, cfg.dry_run, list(cfg.endpoints), cfg.peer_url or "-")
    ctrl.emit("info", "controller_started", f"site/{cfg.site}", "info",
              f"self-healing controller online (role={cfg.role}, dry_run={cfg.dry_run})")
    while True:
        ctrl.run_once()
        time.sleep(cfg.interval)


if __name__ == "__main__":
    main()
