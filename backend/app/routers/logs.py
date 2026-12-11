"""Administrative Activity Logs & Export router."""

from __future__ import annotations

import csv
import io
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import ActivityLog, AdminSession, AdminUser

router = APIRouter(prefix="/api/logs", tags=["Activity Logs"])


@router.get("")
def list_logs(
    search: str = "",
    status_filter: str = "",
    mode_filter: str = "",
    limit: int = 100,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(ActivityLog)
    if status_filter and status_filter.lower() != "all":
        query = query.filter(ActivityLog.status == status_filter.lower())
    if mode_filter and mode_filter.lower() != "all":
        query = query.filter(ActivityLog.mode == mode_filter.lower())
    logs = query.order_by(ActivityLog.timestamp.desc()).limit(min(limit, 500)).all()

    if search:
        q = search.lower().strip()
        logs = [
            l
            for l in logs
            if q in l.actor_username.lower()
            or q in l.action.lower()
            or q in l.target_name.lower()
            or q in l.details.lower()
        ]

    return {
        "items": [
            {
                "id": l.id,
                "timestamp": l.timestamp.isoformat(),
                "actor_username": l.actor_username,
                "action": l.action,
                "target_type": l.target_type,
                "target_name": l.target_name,
                "target_dn": l.target_dn,
                "status": l.status,
                "mode": l.mode,
                "details": l.details,
                "ip_address": l.ip_address,
            }
            for l in logs
        ],
        "total": len(logs),
    }


@router.get("/export")
def export_logs_csv(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    logs = db.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(1000).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Timestamp (UTC)", "Actor", "Action", "Target Type", "Target Name", "Target DN", "Status", "Mode", "IP Address", "Details"])
    for l in logs:
        writer.writerow([
            l.id,
            l.timestamp.isoformat(),
            l.actor_username,
            l.action,
            l.target_type,
            l.target_name,
            l.target_dn,
            l.status,
            l.mode,
            l.ip_address,
            l.details,
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nexus_ad_activity_logs.csv"},
    )
