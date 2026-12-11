"""Device Trust & Signed Device Credential Enrollment Service.

Prototype disclaimer: Simple application-level device enrollment and HMAC-signed
credentials demonstrate Zero Trust device identity in a university lab; they
do not provide TPM hardware attestation or full MDM/EDR posture compliance.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import get_jwt_secret
from app.models.device import DeviceAccessHistory, DeviceCredential, RegisteredDevice


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _sign_device_payload(device_uid: str, key_id: str, expires_iso: str) -> str:
    msg = f"{device_uid}:{key_id}:{expires_iso}".encode("utf-8")
    return hmac.new(get_jwt_secret().encode("utf-8"), msg, hashlib.sha256).hexdigest()


def serialize_device(d: RegisteredDevice) -> dict[str, Any]:
    return {
        "id": d.id,
        "device_uid": d.device_uid,
        "device_name": d.device_name,
        "owner_username": d.owner_username,
        "department": d.department,
        "operating_system": d.operating_system,
        "os_version": d.os_version,
        "device_fingerprint": d.device_fingerprint,
        "trust_status": d.trust_status,
        "registration_status": d.registration_status,
        "approved_by": d.approved_by,
        "approved_at": d.approved_at.isoformat() if d.approved_at else None,
        "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
        "notes": d.notes,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


def list_devices(db: Session) -> list[dict[str, Any]]:
    rows = db.query(RegisteredDevice).order_by(RegisteredDevice.created_at.desc()).all()
    return [serialize_device(r) for r in rows]


def get_device_by_id(db: Session, device_id: int) -> Optional[RegisteredDevice]:
    return db.query(RegisteredDevice).filter(RegisteredDevice.id == device_id).first()


def get_device_by_uid(db: Session, device_uid: str) -> Optional[RegisteredDevice]:
    if not device_uid:
        return None
    return db.query(RegisteredDevice).filter(RegisteredDevice.device_uid == device_uid).first()


def register_device(
    db: Session,
    *,
    device_name: str,
    owner_username: str,
    department: str = "",
    operating_system: str = "Windows 10 Pro",
    os_version: str = "",
    device_fingerprint: str = "",
    notes: str = "",
    auto_trust: bool = False,
    approved_by: Optional[str] = None,
) -> dict[str, Any]:
    device_uid = f"DEV-{uuid.uuid4().hex[:12].upper()}"
    fingerprint = device_fingerprint.strip() or hashlib.sha256(
        f"{device_name}:{owner_username}:{secrets.token_hex(8)}".encode("utf-8")
    ).hexdigest()[:24]

    now = _utcnow()
    device = RegisteredDevice(
        device_uid=device_uid,
        device_name=device_name.strip(),
        owner_username=owner_username.strip(),
        department=department.strip(),
        operating_system=operating_system.strip(),
        os_version=os_version.strip(),
        device_fingerprint=fingerprint,
        trust_status="trusted" if auto_trust else "untrusted",
        registration_status="approved" if auto_trust else "pending_approval",
        approved_by=approved_by if auto_trust else None,
        approved_at=now if auto_trust else None,
        last_seen_at=now,
        notes=notes.strip(),
    )
    db.add(device)
    db.flush()

    # Issue signed application-level device credential (hash + HMAC signature stored; raw secret returned once)
    key_id = f"KEY-{uuid.uuid4().hex[:10].upper()}"
    raw_secret = secrets.token_urlsafe(32)
    expires_at = now + timedelta(days=90)
    expires_iso = expires_at.isoformat()
    signature = _sign_device_payload(device_uid, key_id, expires_iso)

    cred = DeviceCredential(
        device_id=device.id,
        key_id=key_id,
        credential_hash=hashlib.sha256(raw_secret.encode("utf-8")).hexdigest(),
        signed_signature=signature,
        issued_at=now,
        expires_at=expires_at,
        revoked=False,
    )
    db.add(cred)
    db.commit()
    db.refresh(device)

    return {
        "device": serialize_device(device),
        "credential": {
            "key_id": key_id,
            "device_uid": device_uid,
            "signed_signature": signature,
            "enrollment_secret": raw_secret,
            "expires_at": expires_iso,
            "prototype_notice": (
                "Application-level signed device credential for lab enrollment. "
                "Does not represent hardware TPM attestation."
            ),
        },
    }


def approve_device(db: Session, device_id: int, actor_username: str) -> RegisteredDevice:
    device = get_device_by_id(db, device_id)
    if not device:
        raise ValueError("Device not found.")
    now = _utcnow()
    device.trust_status = "trusted"
    device.registration_status = "approved"
    device.approved_by = actor_username
    device.approved_at = now
    device.last_seen_at = now

    # Re-enable or issue credential if all existing credentials were revoked
    active_cred = (
        db.query(DeviceCredential)
        .filter(DeviceCredential.device_id == device.id, DeviceCredential.revoked.is_(False))
        .first()
    )
    if not active_cred:
        key_id = f"KEY-{uuid.uuid4().hex[:10].upper()}"
        expires_at = now + timedelta(days=90)
        db.add(
            DeviceCredential(
                device_id=device.id,
                key_id=key_id,
                credential_hash=hashlib.sha256(secrets.token_bytes(32)).hexdigest(),
                signed_signature=_sign_device_payload(device.device_uid, key_id, expires_at.isoformat()),
                issued_at=now,
                expires_at=expires_at,
                revoked=False,
            )
        )
    db.commit()
    db.refresh(device)
    return device


def revoke_device(db: Session, device_id: int) -> RegisteredDevice:
    device = get_device_by_id(db, device_id)
    if not device:
        raise ValueError("Device not found.")
    now = _utcnow()
    device.trust_status = "revoked"
    device.registration_status = "revoked"
    creds = db.query(DeviceCredential).filter(DeviceCredential.device_id == device.id, DeviceCredential.revoked.is_(False)).all()
    for c in creds:
        c.revoked = True
        c.revoked_at = now
    db.commit()
    db.refresh(device)
    return device


def set_device_trust(db: Session, device_id: int, trusted: bool, actor_username: str) -> RegisteredDevice:
    device = get_device_by_id(db, device_id)
    if not device:
        raise ValueError("Device not found.")
    now = _utcnow()
    if trusted:
        device.trust_status = "trusted"
        if device.registration_status == "pending_approval":
            device.registration_status = "approved"
            device.approved_by = actor_username
            device.approved_at = now
    else:
        device.trust_status = "untrusted"
    db.commit()
    db.refresh(device)
    return device


def verify_device_credential(db: Session, device: RegisteredDevice) -> tuple[bool, str]:
    cred = (
        db.query(DeviceCredential)
        .filter(DeviceCredential.device_id == device.id, DeviceCredential.revoked.is_(False))
        .order_by(DeviceCredential.issued_at.desc())
        .first()
    )
    if not cred:
        return False, "Device has no active non-revoked credential."
    if cred.expires_at <= _utcnow():
        return False, "Device credential has expired."
    expected = _sign_device_payload(device.device_uid, cred.key_id, cred.expires_at.isoformat())
    if not hmac.compare_digest(expected, cred.signed_signature):
        return False, "Device credential signature verification failed."
    return True, "Valid signed device credential."


def record_device_history(
    db: Session,
    *,
    device: RegisteredDevice,
    username: str,
    resource: str,
    decision: str,
    source_ip: str = "127.0.0.1",
    source_vlan: Optional[int] = None,
    details: str = "",
) -> None:
    device.last_seen_at = _utcnow()
    db.add(
        DeviceAccessHistory(
            device_id=device.id,
            username=username,
            resource=resource,
            decision=decision,
            source_ip=source_ip,
            source_vlan=source_vlan,
            details=details,
        )
    )
    db.commit()


def get_device_history(db: Session, device_id: int) -> list[dict[str, Any]]:
    rows = (
        db.query(DeviceAccessHistory)
        .filter(DeviceAccessHistory.device_id == device_id)
        .order_by(DeviceAccessHistory.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "device_id": r.device_id,
            "username": r.username,
            "resource": r.resource,
            "decision": r.decision,
            "source_ip": r.source_ip,
            "source_vlan": r.source_vlan,
            "details": r.details,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
