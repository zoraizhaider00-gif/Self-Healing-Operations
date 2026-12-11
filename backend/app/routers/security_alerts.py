"""Security Monitoring & Alerts API Router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.services.audit import record_activity
from app.services.security_monitoring import (
    list_security_alerts,
    record_security_alert,
    serialize_alert,
    update_alert_status,
)

router = APIRouter(prefix="/api/zero-trust/security-alerts", tags=["Zero Trust Alerts"])


class SimulateAlertBody(BaseModel):
    alert_type: str = Field(default="SIMULATED_THREAT_DRILL", max_length=64)
    severity: str = Field(default="high", pattern=r"^(low|medium|high|critical)$")
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=3, max_length=1000)
    username: str = Field(default="", max_length=64)
    resource: str = Field(default="", max_length=100)


@router.get("")
def get_alerts(
    status_filter: str = "",
    severity_filter: str = "",
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {"items": list_security_alerts(db, status_filter=status_filter, severity_filter=severity_filter)}


@router.post("/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    try:
        alert = update_alert_status(db, alert_id, "acknowledged", admin.username)
        record_activity(
            db,
            actor_username=admin.username,
            action="ZT_ALERT_ACKNOWLEDGED",
            target_type="SecurityAlert",
            target_name=f"Alert #{alert_id}",
            request=request,
        )
        return {"alert": alert}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/{alert_id}/resolve")
def resolve_alert(
    alert_id: int,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    try:
        alert = update_alert_status(db, alert_id, "resolved", admin.username)
        record_activity(
            db,
            actor_username=admin.username,
            action="ZT_ALERT_RESOLVED",
            target_type="SecurityAlert",
            target_name=f"Alert #{alert_id}",
            request=request,
        )
        return {"alert": alert}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/simulate", status_code=status.HTTP_201_CREATED)
def trigger_simulated_alert(
    payload: SimulateAlertBody,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    alert = record_security_alert(
        db,
        alert_type=payload.alert_type,
        severity=payload.severity,
        title=payload.title,
        description=payload.description,
        username=payload.username,
        resource=payload.resource,
        is_simulated=True,
    )
    record_activity(
        db,
        actor_username=admin.username,
        action="ZT_SIMULATED_ALERT_CREATED",
        target_type="SecurityAlert",
        target_name=alert.title,
        request=request,
    )
    return {"alert": serialize_alert(alert)}
