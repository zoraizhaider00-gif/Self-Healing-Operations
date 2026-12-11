"""Trusted Device Management API Router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.services.audit import record_activity
from app.services.device_service import (
    approve_device,
    get_device_history,
    list_devices,
    register_device,
    revoke_device,
    serialize_device,
    set_device_trust,
)
from app.services.security_monitoring import record_security_alert

router = APIRouter(prefix="/api/zero-trust/devices", tags=["Zero Trust Devices"])


class DeviceRegisterRequest(BaseModel):
    device_name: str = Field(..., min_length=2, max_length=120)
    owner_username: str = Field(..., min_length=1, max_length=64)
    department: str = Field(default="", max_length=100)
    operating_system: str = Field(default="Windows 10 Pro", max_length=120)
    os_version: str = Field(default="22H2", max_length=64)
    device_fingerprint: str = Field(default="", max_length=128)
    notes: str = Field(default="", max_length=500)
    auto_trust: bool = False


class DeviceTrustToggleRequest(BaseModel):
    trusted: bool


@router.get("")
def get_devices(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {
        "items": list_devices(db),
        "prototype_notice": (
            "Application-level device enrollment and HMAC-signed credentials are a university lab prototype "
            "and do not constitute hardware TPM attestation or full MDM/EDR endpoint compliance verification."
        ),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_new_device(
    payload: DeviceRegisterRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    result = register_device(
        db,
        device_name=payload.device_name,
        owner_username=payload.owner_username,
        department=payload.department,
        operating_system=payload.operating_system,
        os_version=payload.os_version,
        device_fingerprint=payload.device_fingerprint,
        notes=payload.notes,
        auto_trust=payload.auto_trust,
        approved_by=admin.username if payload.auto_trust else None,
    )
    record_activity(
        db,
        actor_username=admin.username,
        action="ZT_DEVICE_REGISTERED",
        target_type="Device",
        target_name=result["device"]["device_name"],
        details={"device_uid": result["device"]["device_uid"], "owner": payload.owner_username},
        request=request,
    )
    return result


@router.post("/{device_id}/approve")
def approve_registered_device(
    device_id: int,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    try:
        dev = approve_device(db, device_id, admin.username)
        record_activity(
            db,
            actor_username=admin.username,
            action="ZT_DEVICE_APPROVED",
            target_type="Device",
            target_name=dev.device_name,
            details={"device_uid": dev.device_uid},
            request=request,
        )
        return {"device": serialize_device(dev)}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/{device_id}/revoke")
def revoke_registered_device(
    device_id: int,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    try:
        dev = revoke_device(db, device_id)
        record_security_alert(
            db,
            alert_type="DEVICE_TRUST_REVOKED",
            severity="medium",
            title=f"Device trust revoked for '{dev.device_name}'",
            description=f"Administrator '{admin.username}' revoked trust and credentials for device {dev.device_uid} (owner: {dev.owner_username}).",
            username=dev.owner_username,
            device_id=dev.id,
        )
        record_activity(
            db,
            actor_username=admin.username,
            action="ZT_DEVICE_REVOKED",
            target_type="Device",
            target_name=dev.device_name,
            details={"device_uid": dev.device_uid},
            request=request,
        )
        return {"device": serialize_device(dev)}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/{device_id}/trust")
def toggle_device_trust(
    device_id: int,
    payload: DeviceTrustToggleRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    try:
        dev = set_device_trust(db, device_id, payload.trusted, admin.username)
        record_activity(
            db,
            actor_username=admin.username,
            action="ZT_DEVICE_TRUST_UPDATED",
            target_type="Device",
            target_name=dev.device_name,
            details={"trust_status": dev.trust_status},
            request=request,
        )
        return {"device": serialize_device(dev)}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/{device_id}/history")
def device_history(
    device_id: int,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {"items": get_device_history(db, device_id)}
