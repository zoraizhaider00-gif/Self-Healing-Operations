"""Dashboard telemetry & Active Directory health summary router."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import ActivityLog, AdminSession, AdminUser
from app.services.ad_client import ADConnectionError, ADOperationError
from app.services.directory_service import DirectoryService

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    recent_logs = (
        db.query(ActivityLog)
        .order_by(ActivityLog.timestamp.desc())
        .limit(8)
        .all()
    )
    serialized_logs = [
        {
            "id": l.id,
            "timestamp": l.timestamp.isoformat(),
            "actor_username": l.actor_username,
            "action": l.action,
            "target_type": l.target_type,
            "target_name": l.target_name,
            "status": l.status,
            "mode": l.mode,
            "details": l.details,
        }
        for l in recent_logs
    ]

    try:
        health = svc.test_connection()
        users = svc.list_users()
        departments = svc.list_departments()
        groups = svc.list_groups()
        computers = svc.list_computers()

        total_users = len(users)
        active_users = sum(1 for u in users if u["enabled"] and not u["locked"])
        disabled_users = sum(1 for u in users if not u["enabled"])
        locked_users = sum(1 for u in users if u["locked"])

        dept_counts: dict[str, int] = {}
        for d in departments:
            dept_counts[d["name"]] = 0
        for u in users:
            dept = u.get("department") or "Unassigned"
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        department_chart = [{"department": k, "users": v} for k, v in dept_counts.items()]
        status_chart = [
            {"name": "Active", "value": active_users, "color": "#10b981"},
            {"name": "Disabled", "value": disabled_users, "color": "#64748b"},
            {"name": "Locked", "value": locked_users, "color": "#ef4444"},
        ]

        recent_users = sorted(
            users,
            key=lambda u: u.get("created_at") or "",
            reverse=True,
        )[:5]

        return {
            "directory_mode": svc.mode,
            "connected": True,
            "error": None,
            "health": health,
            "stats": {
                "total_users": total_users,
                "active_users": active_users,
                "disabled_users": disabled_users,
                "locked_users": locked_users,
                "total_departments": len(departments),
                "security_groups": len(groups),
                "domain_computers": len(computers),
            },
            "department_chart": department_chart,
            "status_chart": status_chart,
            "recent_users": recent_users,
            "recent_activities": serialized_logs,
        }
    except (ADConnectionError, ADOperationError) as exc:
        # Strict requirement: DO NOT fabricate statistics in real mode when AD is unavailable.
        return {
            "directory_mode": svc.mode,
            "connected": False,
            "error": str(exc),
            "health": {
                "connected": False,
                "mode": svc.mode,
                "dc_host": svc.config.dc_host,
                "port": svc.config.ldaps_port if svc.config.use_ldaps else svc.config.ldap_port,
                "protocol": "LDAPS" if svc.config.use_ldaps else "LDAP",
                "domain_name": svc.config.domain_name,
            },
            "stats": None,
            "department_chart": [],
            "status_chart": [],
            "recent_users": [],
            "recent_activities": serialized_logs,
        }
