"""System Settings & Active Directory Connection Diagnostics router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.security import encrypt_secret, get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.schemas import ADSettingsUpdateRequest
from app.services.ad_client import ADConnectionError
from app.services.audit import record_activity
from app.services.directory_service import DirectoryService, get_or_create_ad_config

router = APIRouter(prefix="/api/settings", tags=["System Settings"])


@router.get("")
def get_settings(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = get_or_create_ad_config(db)
    return {
        "directory_mode": cfg.directory_mode,
        "dc_host": cfg.dc_host,
        "ldap_port": cfg.ldap_port,
        "ldaps_port": cfg.ldaps_port,
        "use_ldaps": cfg.use_ldaps,
        "use_starttls": cfg.use_starttls,
        "verify_tls": cfg.verify_tls,
        "domain_name": cfg.domain_name,
        "netbios_name": cfg.netbios_name,
        "base_dn": cfg.base_dn,
        "bind_dn": cfg.bind_dn,
        "has_bind_password": bool(cfg.bind_password_enc),
        "timeout_seconds": cfg.timeout_seconds,
        "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
        "samba_compatibility_notes": [
            "Password provisioning and resets (unicodePwd) require LDAPS (port 636) or LDAP+StartTLS (port 389).",
            "Samba AD DC self-signed TLS certificates require Verify TLS = Off unless you import the DC CA cert into Windows Trusted Root store.",
            "sAMAccountName is limited to 20 characters in Active Directory / Samba AD.",
            "Ubuntu systemd-resolved (127.0.0.53) conflicts with Samba internal DNS on port 53 and must be disabled on the Ubuntu DC VM.",
        ],
    }


@router.put("")
def update_settings(
    payload: ADSettingsUpdateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    cfg = get_or_create_ad_config(db)
    cfg.directory_mode = payload.directory_mode
    cfg.dc_host = payload.dc_host.strip()
    cfg.ldap_port = payload.ldap_port
    cfg.ldaps_port = payload.ldaps_port
    cfg.use_ldaps = payload.use_ldaps
    cfg.use_starttls = payload.use_starttls
    cfg.verify_tls = payload.verify_tls
    cfg.domain_name = payload.domain_name.strip()
    cfg.netbios_name = payload.netbios_name.strip().upper()
    cfg.base_dn = payload.base_dn.strip()
    cfg.bind_dn = payload.bind_dn.strip()
    cfg.timeout_seconds = payload.timeout_seconds
    if payload.bind_password is not None and payload.bind_password != "":
        cfg.bind_password_enc = encrypt_secret(payload.bind_password)
    db.commit()
    db.refresh(cfg)

    record_activity(
        db,
        actor_username=admin.username,
        action="SYSTEM_SETTINGS_UPDATED",
        target_type="ADConfiguration",
        target_name=cfg.dc_host,
        mode=cfg.directory_mode,
        details={"directory_mode": cfg.directory_mode, "domain_name": cfg.domain_name, "use_ldaps": cfg.use_ldaps},
        request=request,
    )
    return {"ok": True, "message": "Directory configuration saved.", "directory_mode": cfg.directory_mode}


@router.post("/test-connection")
def test_ad_connection(
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        result = svc.test_connection()
        record_activity(
            db,
            actor_username=admin.username,
            action="AD_CONNECTION_TEST",
            target_type="DomainController",
            target_name=svc.config.dc_host,
            status="success",
            mode=svc.mode,
            details={"latency_ms": result.get("latency_ms"), "protocol": result.get("protocol")},
            request=request,
        )
        return result
    except ADConnectionError as exc:
        record_activity(
            db,
            actor_username=admin.username,
            action="AD_CONNECTION_TEST",
            target_type="DomainController",
            target_name=svc.config.dc_host,
            status="failure",
            mode=svc.mode,
            details=str(exc),
            request=request,
        )
        return {
            "connected": False,
            "mode": svc.mode,
            "dc_host": svc.config.dc_host,
            "error": str(exc),
        }
