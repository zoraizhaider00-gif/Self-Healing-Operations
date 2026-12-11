"""Security Monitoring & Configurable Alerting Service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models.security_event import AccessRequestLog, AuthenticationEvent, SecurityAlert


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def serialize_alert(a: SecurityAlert) -> dict[str, Any]:
    return {
        "id": a.id,
        "alert_type": a.alert_type,
        "severity": a.severity,
        "title": a.title,
        "description": a.description,
        "username": a.username,
        "device_id": a.device_id,
        "resource": a.resource,
        "status": a.status,
        "is_simulated": a.is_simulated,
        "acknowledged_by": a.acknowledged_by,
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def record_security_alert(
    db: Session,
    *,
    alert_type: str,
    severity: str,
    title: str,
    description: str,
    username: str = "",
    device_id: Optional[int] = None,
    resource: str = "",
    is_simulated: bool = False,
) -> SecurityAlert:
    alert = SecurityAlert(
        alert_type=alert_type,
        severity=severity,
        title=title,
        description=description,
        username=username,
        device_id=device_id,
        resource=resource,
        status="open",
        is_simulated=is_simulated,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def evaluate_auth_anomaly(
    db: Session,
    *,
    username: str,
    source_ip: str = "127.0.0.1",
    is_simulated: bool = False,
) -> Optional[SecurityAlert]:
    window_start = _utcnow() - timedelta(minutes=15)
    failed_count = (
        db.query(AuthenticationEvent)
        .filter(
            AuthenticationEvent.username == username,
            AuthenticationEvent.outcome == "failure",
            AuthenticationEvent.created_at >= window_start,
        )
        .count()
    )
    if failed_count >= 3:
        return record_security_alert(
            db,
            alert_type="REPEATED_AUTH_FAILURE",
            severity="high",
            title="Multiple failed authentication attempts detected.",
            description=f"{failed_count} failed authentication attempts for '{username}' from {source_ip} in the last 15 minutes.",
            username=username,
            is_simulated=is_simulated,
        )
    return None


def evaluate_denied_access_anomaly(
    db: Session,
    *,
    username: str,
    resource: str,
    device_id: Optional[int] = None,
    is_simulated: bool = False,
) -> Optional[SecurityAlert]:
    window_start = _utcnow() - timedelta(minutes=15)
    denied_count = (
        db.query(AccessRequestLog)
        .filter(
            AccessRequestLog.username == username,
            AccessRequestLog.decision == "DENY",
            AccessRequestLog.created_at >= window_start,
        )
        .count()
    )
    if denied_count >= 3:
        return record_security_alert(
            db,
            alert_type="REPEATED_UNAUTHORIZED_ACCESS",
            severity="critical",
            title="Repeated unauthorized access attempts detected.",
            description=f"User '{username}' triggered {denied_count} denied access requests within 15 minutes (latest target: {resource}).",
            username=username,
            device_id=device_id,
            resource=resource,
            is_simulated=is_simulated,
        )
    return None


def list_security_alerts(db: Session, status_filter: str = "", severity_filter: str = "") -> list[dict[str, Any]]:
    query = db.query(SecurityAlert)
    if status_filter and status_filter.lower() != "all":
        query = query.filter(SecurityAlert.status == status_filter.lower())
    if severity_filter and severity_filter.lower() != "all":
        query = query.filter(SecurityAlert.severity == severity_filter.lower())
    rows = query.order_by(SecurityAlert.created_at.desc()).limit(200).all()
    return [serialize_alert(r) for r in rows]


def update_alert_status(db: Session, alert_id: int, new_status: str, actor_username: str) -> dict[str, Any]:
    alert = db.query(SecurityAlert).filter(SecurityAlert.id == alert_id).first()
    if not alert:
        raise ValueError("Security alert not found.")
    alert.status = new_status
    alert.acknowledged_by = actor_username
    alert.acknowledged_at = _utcnow()
    db.commit()
    db.refresh(alert)
    return serialize_alert(alert)
