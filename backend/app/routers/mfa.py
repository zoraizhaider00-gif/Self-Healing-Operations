"""Application-level TOTP Multi-Factor Authentication API Router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.services.audit import record_activity
from app.services.mfa_service import (
    disable_mfa,
    get_mfa_status,
    list_all_mfa_statuses,
    setup_mfa,
    verify_mfa,
)

router = APIRouter(prefix="/api/zero-trust/mfa", tags=["Zero Trust MFA"])


class MFASetupRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)


class MFAVerifyRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    code: str = Field(..., min_length=4, max_length=16)


@router.get("/status")
def mfa_status(
    username: str,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return get_mfa_status(db, username)


@router.get("/list")
def mfa_list(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {
        "items": list_all_mfa_statuses(db),
        "mfa_note": (
            "Application-level RFC 6238 TOTP MFA is implemented independently inside NEXUS AD MANAGER. "
            "Samba AD DC does not natively enforce TOTP MFA."
        ),
    }


@router.post("/setup")
def mfa_setup(
    payload: MFASetupRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    res = setup_mfa(db, payload.username.strip())
    record_activity(
        db,
        actor_username=admin.username,
        action="ZT_MFA_ENROLLED",
        target_type="MFASetting",
        target_name=payload.username.strip(),
        details="Generated encrypted TOTP secret and hashed backup codes.",
        request=request,
    )
    return res


@router.post("/verify")
def mfa_verify(
    payload: MFAVerifyRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    ip = request.client.host if request.client else "127.0.0.1"
    res = verify_mfa(db, payload.username.strip(), payload.code, source_ip=ip)
    record_activity(
        db,
        actor_username=admin.username,
        action="ZT_MFA_VERIFY",
        target_type="MFASetting",
        target_name=payload.username.strip(),
        status="success" if res.get("verified") else "failure",
        details=res.get("reason") or "TOTP verification succeeded.",
        request=request,
    )
    return res


@router.post("/disable")
def mfa_disable(
    payload: MFASetupRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    res = disable_mfa(db, payload.username.strip())
    record_activity(
        db,
        actor_username=admin.username,
        action="ZT_MFA_DISABLED",
        target_type="MFASetting",
        target_name=payload.username.strip(),
        request=request,
    )
    return res
