"""Administrative activity logging helper."""

from __future__ import annotations

import json
from typing import Any, Optional
from fastapi import Request
from sqlalchemy.orm import Session

from app.db.models import ActivityLog


def record_activity(
    db: Session,
    *,
    actor_username: str,
    action: str,
    target_type: str,
    target_name: str,
    target_dn: str = "",
    status: str = "success",
    mode: str = "live",
    details: Optional[dict[str, Any] | str] = None,
    request: Optional[Request] = None,
) -> ActivityLog:
    detail_str = ""
    if isinstance(details, dict):
        detail_str = json.dumps(details, default=str)
    elif isinstance(details, str):
        detail_str = details

    ip_address = request.client.host if request and request.client else "127.0.0.1"
    entry = ActivityLog(
        actor_username=actor_username,
        action=action,
        target_type=target_type,
        target_name=target_name,
        target_dn=target_dn,
        status=status,
        mode=mode,
        details=detail_str,
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
