"""Password Policy, Account Lockout Remediation, and Group Policy (GPO) router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.schemas import PasswordPolicyUpdateRequest
from app.services.ad_client import ADConnectionError, ADOperationError
from app.services.audit import record_activity
from app.services.directory_service import DirectoryService

router = APIRouter(prefix="/api/security", tags=["Security & Policies"])


@router.get("/password-policy")
def get_password_policy(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        policy = svc.get_password_policy()
        users = svc.list_users()
        flagged = [u for u in users if u["locked"] or not u["enabled"] or u["must_change_password"]]
        return {
            "mode": svc.mode,
            "policy": policy,
            "attention_accounts": flagged,
        }
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put("/password-policy")
def update_password_policy(
    payload: PasswordPolicyUpdateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        updated = svc.update_password_policy(payload.model_dump())
        record_activity(
            db,
            actor_username=admin.username,
            action="PASSWORD_POLICY_UPDATED",
            target_type="DomainPolicy",
            target_name=svc.config.domain_name,
            target_dn=svc.config.base_dn,
            mode=svc.mode,
            details=payload.model_dump(),
            request=request,
        )
        return {"mode": svc.mode, "policy": updated}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/gpos")
def list_gpos(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        gpos = svc.list_gpos()
        return {
            "mode": svc.mode,
            "items": gpos,
            "samba_notes": [
                "Samba AD DC supports GPO container metadata in LDAP (CN=Policies,CN=System) and SYSVOL file share storage.",
                "Multi-DC SYSVOL replication is NOT built into Samba automatically and requires rsync/osync when running multiple DCs.",
                "Advanced Windows-only Administrative Templates (.admx) are authored via Windows RSAT GPMC against the Samba domain.",
            ],
        }
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
