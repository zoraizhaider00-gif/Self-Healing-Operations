"""Self-Healing Operations platform API.

Endpoints
---------
GET  /api/health/live               liveness probe (no auth)
GET  /api/health/ready              readiness probe (no auth)
GET  /api/platform/overview         dashboard data (admin session)
GET  /api/platform/events           healing event history (admin session)
POST /api/platform/events           controller -> backend event ingestion (controller token)
GET  /api/platform/site-summary     peer site -> this site status (site token)
POST /api/platform/alerts/webhook   Alertmanager webhook receiver (site token, Bearer)
POST /api/platform/chaos/{action}   demo fault injection (admin session + NEXUS_CHAOS_ENABLED)
GET  /metrics                       Prometheus metrics (cluster-internal only; not routed by ingress)
"""

from __future__ import annotations

import hmac
import os
import threading
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import config
from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser, HealingEvent
from app.services import platform_service as ps
from app.services.audit import record_activity

router = APIRouter(tags=["Self-Healing Platform"])


def _token_matches(expected: str, provided: Optional[str]) -> bool:
    if not expected or not provided:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8"))


def require_controller_token(x_nexus_controller_token: Optional[str] = Header(default=None)) -> None:
    if not config.CONTROLLER_TOKEN:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Controller token not configured on this site.")
    if not _token_matches(config.CONTROLLER_TOKEN, x_nexus_controller_token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid controller token.")


def require_site_token(
    x_nexus_site_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> None:
    if not config.SITE_TOKEN:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Site token not configured on this site.")
    provided = x_nexus_site_token
    if not provided and authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    if not _token_matches(config.SITE_TOKEN, provided):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid site token.")


# ---------------------------------------------------------------------------
# Probes
# ---------------------------------------------------------------------------
@router.get("/api/health/live")
def liveness():
    """Liveness: fails only when the process is wedged (fault injected).

    Kubernetes restarts the container after consecutive failures, which
    clears the in-memory fault - a genuine container-level self-heal.
    """
    with ps.RUNTIME.lock:
        forced = ps.RUNTIME.forced_unhealthy
        if forced:
            ps.RUNTIME.health_failures += 1
    if forced:
        return JSONResponse({"status": "unhealthy", "pod": config.POD_NAME}, status_code=503)
    return {"status": "alive", "pod": config.POD_NAME}


@router.get("/api/health/ready")
def readiness(db: Session = Depends(get_db)):
    health = ps.local_health(db)
    if health["status"] != "healthy":
        with ps.RUNTIME.lock:
            ps.RUNTIME.health_failures += 1
        return JSONResponse(health, status_code=503)
    return health


@router.get("/metrics", include_in_schema=False)
def metrics(db: Session = Depends(get_db)):
    return PlainTextResponse(ps.metrics_text(db), media_type="text/plain; version=0.0.4")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@router.get("/api/platform/overview")
def platform_overview(
    _auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return ps.overview(db)


@router.get("/api/platform/events")
def list_events(
    limit: int = Query(100, ge=1, le=500),
    site: Optional[str] = Query(None, max_length=40),
    _auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {"items": ps.recent_events(db, limit=limit, site=site)}


class HealingEventIn(BaseModel):
    site: str = Field(..., min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    source: str = Field("selfheal-controller", max_length=60)
    kind: Literal["detection", "action", "verification", "escalation", "info"]
    condition: str = Field(..., min_length=1, max_length=80)
    target: str = Field(..., min_length=1, max_length=160)
    action: str = Field("", max_length=80)
    status: Literal["detected", "in_progress", "succeeded", "failed", "skipped", "info"]
    incident_id: str = Field("", max_length=64)
    message: str = Field("", max_length=2000)
    details: str = Field("", max_length=4000)


class HealingEventBatch(BaseModel):
    events: list[HealingEventIn] = Field(..., min_length=1, max_length=100)


@router.post("/api/platform/events", status_code=201, dependencies=[Depends(require_controller_token)])
def ingest_events(batch: HealingEventBatch, db: Session = Depends(get_db)):
    for e in batch.events:
        db.add(HealingEvent(**e.model_dump()))
    db.commit()
    return {"stored": len(batch.events)}


@router.get("/api/platform/site-summary", dependencies=[Depends(require_site_token)])
def site_summary(db: Session = Depends(get_db)):
    summary = ps.site_summary(db)
    summary["recent_events"] = ps.recent_events(db, limit=15)
    return summary


@router.get("/api/platform/metrics", dependencies=[Depends(require_site_token)], include_in_schema=False)
def site_metrics(db: Session = Depends(get_db)):
    """Site-level metrics for a remote Prometheus (bearer site token).

    Concatenates this backend pod's metrics with the site controller's, so the
    monitoring stack at the other site can scrape one authenticated URL over
    the inter-site link instead of exposing internal ports.
    """
    body = ps.metrics_text(db)
    if config.CONTROLLER_URL:
        try:
            r = httpx.get(f"{config.CONTROLLER_URL}/metrics", timeout=config.PLATFORM_HTTP_TIMEOUT)
            if r.status_code == 200:
                body += r.text
        except httpx.HTTPError:
            body += "# controller metrics unavailable\n"
    return PlainTextResponse(body, media_type="text/plain; version=0.0.4")


@router.post("/api/platform/alerts/webhook", dependencies=[Depends(require_site_token)])
async def alertmanager_webhook(request: Request, db: Session = Depends(get_db)):
    try:
        payload = await request.json()
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON payload.")
    if not isinstance(payload, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payload must be an object.")
    return {"stored": ps.store_alertmanager_payload(db, payload)}


# ---------------------------------------------------------------------------
# Demonstration fault injection
# ---------------------------------------------------------------------------
@router.post("/api/platform/chaos/{action}")
def chaos(
    action: Literal["fail-health", "crash", "recover"],
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Inject a fault into the backend pod that serves this request.

    Disabled unless NEXUS_CHAOS_ENABLED=true. Every call is audit-logged.
    """
    if not config.CHAOS_ENABLED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Fault injection is disabled (NEXUS_CHAOS_ENABLED=false).")
    admin, _ = auth
    with ps.RUNTIME.lock:
        if action == "fail-health":
            ps.RUNTIME.forced_unhealthy = True
            ps.RUNTIME.forced_unhealthy_reason = f"Injected by {admin.username}"
        elif action == "recover":
            ps.RUNTIME.forced_unhealthy = False
            ps.RUNTIME.forced_unhealthy_reason = ""
    record_activity(
        db,
        actor_username=admin.username,
        action=f"Chaos: {action}",
        target_type="Pod",
        target_name=config.POD_NAME,
        status="success",
        mode="platform",
        details={"site": config.SITE_NAME},
        request=request,
    )
    if action == "crash":
        # Exit after the response is sent; kubelet restarts the container.
        threading.Timer(0.5, lambda: os._exit(1)).start()
    return {"action": action, "pod": config.POD_NAME, "site": config.SITE_NAME}
