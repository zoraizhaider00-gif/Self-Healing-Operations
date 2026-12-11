"""Application-level RFC 6238 TOTP Multi-Factor Authentication Service.

Note: Samba AD DC does not provide native TOTP MFA out of the box.
NEXUS AD MANAGER implements application-level TOTP separately and stores
only Fernet-encrypted TOTP secrets and SHA-256 hashed backup codes.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, encrypt_secret
from app.models.access_policy import MFASetting
from app.models.security_event import AuthenticationEvent
from app.services.security_monitoring import evaluate_auth_anomaly, record_security_alert


def _totp_at(secret_b32: str, counter: int, digits: int = 6) -> str:
    padded = secret_b32.upper() + "=" * ((8 - len(secret_b32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code_int).zfill(digits)


def verify_totp_code(secret_b32: str, code: str, window: int = 1, period: int = 30) -> bool:
    clean = (code or "").strip().replace(" ", "")
    if not clean.isdigit() or len(clean) != 6:
        return False
    current_step = int(time.time()) // period
    for delta in range(-window, window + 1):
        expected = _totp_at(secret_b32, current_step + delta)
        if hmac.compare_digest(clean, expected):
            return True
    return False


def generate_totp_code(secret_b32: str, period: int = 30) -> str:
    """Compute current 6-digit RFC 6238 TOTP code (for verification/testing)."""
    return _totp_at(secret_b32, int(time.time()) // period)


def _hash_backup_code(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode("utf-8")).hexdigest()


def get_mfa_status(db: Session, username: str) -> dict[str, Any]:
    rec = db.query(MFASetting).filter(MFASetting.username.ilike(username)).first()
    if not rec:
        return {
            "username": username,
            "is_enabled": False,
            "is_verified": False,
            "failed_attempts": 0,
            "last_verified_at": None,
            "backup_codes_remaining": 0,
        }
    codes = json.loads(rec.backup_codes_hash_json or "[]")
    return {
        "username": rec.username,
        "is_enabled": rec.is_enabled,
        "is_verified": rec.is_verified,
        "failed_attempts": rec.failed_attempts,
        "last_verified_at": rec.last_verified_at.isoformat() if rec.last_verified_at else None,
        "backup_codes_remaining": len(codes),
    }


def list_all_mfa_statuses(db: Session) -> list[dict[str, Any]]:
    rows = db.query(MFASetting).order_by(MFASetting.username.asc()).all()
    return [
        {
            "username": r.username,
            "is_enabled": r.is_enabled,
            "is_verified": r.is_verified,
            "failed_attempts": r.failed_attempts,
            "last_verified_at": r.last_verified_at.isoformat() if r.last_verified_at else None,
            "backup_codes_remaining": len(json.loads(r.backup_codes_hash_json or "[]")),
        }
        for r in rows
    ]


def setup_mfa(db: Session, username: str) -> dict[str, Any]:
    """Generate a new Base32 TOTP secret (encrypted at rest) and 6 one-time backup codes."""
    raw_bytes = secrets.token_bytes(20)
    secret_b32 = base64.b32encode(raw_bytes).decode("ascii").rstrip("=")
    backup_codes = [f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}" for _ in range(6)]
    hashed_codes = [_hash_backup_code(c) for c in backup_codes]

    rec = db.query(MFASetting).filter(MFASetting.username.ilike(username)).first()
    if not rec:
        rec = MFASetting(
            username=username,
            totp_secret_enc=encrypt_secret(secret_b32),
            is_enabled=False,
            is_verified=False,
            backup_codes_hash_json=json.dumps(hashed_codes),
            failed_attempts=0,
        )
        db.add(rec)
    else:
        rec.totp_secret_enc = encrypt_secret(secret_b32)
        rec.is_enabled = False
        rec.is_verified = False
        rec.backup_codes_hash_json = json.dumps(hashed_codes)
        rec.failed_attempts = 0
    db.commit()

    issuer = "NEXUS AD MANAGER"
    otpauth_uri = (
        f"otpauth://totp/{quote(issuer)}:{quote(username)}"
        f"?secret={secret_b32}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"
    )
    return {
        "username": username,
        "secret_b32": secret_b32,  # Returned once at enrollment for authenticator app setup
        "otpauth_uri": otpauth_uri,
        "backup_codes": backup_codes,
        "note": "Application-level TOTP secret is encrypted at rest using Fernet. Raw secrets are never stored in plaintext.",
    }


def verify_mfa(
    db: Session,
    username: str,
    code: str,
    *,
    source_ip: str = "127.0.0.1",
    activate_on_success: bool = True,
    is_simulated: bool = False,
) -> dict[str, Any]:
    rec = db.query(MFASetting).filter(MFASetting.username.ilike(username)).first()
    if not rec:
        db.add(
            AuthenticationEvent(
                username=username,
                auth_method="totp_mfa",
                outcome="failure",
                failure_reason="MFA is not configured for user.",
                source_ip=source_ip,
                is_simulated=is_simulated,
            )
        )
        db.commit()
        return {"verified": False, "reason": f"MFA is not enrolled for '{username}'."}

    secret_b32 = decrypt_secret(rec.totp_secret_enc)
    matched = verify_totp_code(secret_b32, code)
    used_backup = False

    if not matched:
        # Check one-time backup codes
        hashed_list: list[str] = json.loads(rec.backup_codes_hash_json or "[]")
        candidate_hash = _hash_backup_code(code)
        if candidate_hash in hashed_list:
            matched = True
            used_backup = True
            hashed_list.remove(candidate_hash)
            rec.backup_codes_hash_json = json.dumps(hashed_list)

    if matched:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if activate_on_success:
            rec.is_enabled = True
            rec.is_verified = True
        rec.failed_attempts = 0
        rec.last_verified_at = now
        db.add(
            AuthenticationEvent(
                username=username,
                auth_method="totp_mfa",
                outcome="success",
                failure_reason="Verified via backup code." if used_backup else "",
                source_ip=source_ip,
                is_simulated=is_simulated,
            )
        )
        db.commit()
        return {
            "verified": True,
            "used_backup_code": used_backup,
            "is_enabled": rec.is_enabled,
            "last_verified_at": now.isoformat(),
        }

    rec.failed_attempts += 1
    db.add(
        AuthenticationEvent(
            username=username,
            auth_method="totp_mfa",
            outcome="failure",
            failure_reason="Invalid TOTP verification code.",
            source_ip=source_ip,
            is_simulated=is_simulated,
        )
    )
    db.commit()

    if rec.failed_attempts >= 3:
        record_security_alert(
            db,
            alert_type="MFA_FAILURE_SPIKE",
            severity="high",
            title=f"Multiple MFA verification failures for '{username}'",
            description=f"User '{username}' accumulated {rec.failed_attempts} consecutive invalid TOTP code attempts.",
            username=username,
            is_simulated=is_simulated,
        )
    evaluate_auth_anomaly(db, username=username, source_ip=source_ip, is_simulated=is_simulated)
    return {"verified": False, "reason": "Invalid TOTP verification code.", "failed_attempts": rec.failed_attempts}


def disable_mfa(db: Session, username: str) -> dict[str, Any]:
    rec = db.query(MFASetting).filter(MFASetting.username.ilike(username)).first()
    if not rec:
        return {"username": username, "is_enabled": False}
    rec.is_enabled = False
    rec.is_verified = False
    db.commit()
    return {"username": username, "is_enabled": False}
