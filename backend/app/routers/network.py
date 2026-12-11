"""Cisco Packet Tracer Network Lab Specification router."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.security import get_current_admin
from app.db.models import AdminSession, AdminUser
from app.services.cisco_lab import get_cisco_lab_blueprint

router = APIRouter(prefix="/api/network", tags=["Cisco Network Lab"])


@router.get("/cisco-lab")
def get_cisco_lab(auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin)):
    return get_cisco_lab_blueprint()
