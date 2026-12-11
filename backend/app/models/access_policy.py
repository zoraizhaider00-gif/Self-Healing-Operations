"""MFA Settings & Zero Trust Access Policy SQLAlchemy models."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MFASetting(Base):
    __tablename__ = "mfa_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    totp_secret_enc: Mapped[str] = mapped_column(Text)  # Fernet-encrypted Base32 secret; never raw
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    backup_codes_hash_json: Mapped[str] = mapped_column(Text, default="[]")
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)


class AccessPolicy(Base):
    __tablename__ = "access_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    resource: Mapped[str] = mapped_column(String(100), index=True)
    department_scope: Mapped[str] = mapped_column(String(64), default="All")
    allowed_roles_json: Mapped[str] = mapped_column(Text, default="[]")
    allowed_groups_json: Mapped[str] = mapped_column(Text, default="[]")
    allowed_vlans_json: Mapped[str] = mapped_column(Text, default="[]")
    require_trusted_device: Mapped[bool] = mapped_column(Boolean, default=True)
    require_mfa: Mapped[bool] = mapped_column(Boolean, default=True)
    require_admin_approval_on_untrusted: Mapped[bool] = mapped_column(Boolean, default=True)
    effect: Mapped[str] = mapped_column(String(16), default="ALLOW")  # ALLOW or DENY
    priority: Mapped[int] = mapped_column(Integer, default=100, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)
