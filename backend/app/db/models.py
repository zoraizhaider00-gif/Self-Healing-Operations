"""SQLAlchemy ORM models for NEXUS AD MANAGER."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(40), default="Enterprise Administrator")
    password_hash: Mapped[str] = mapped_column(String(256))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AdminSession(Base):
    __tablename__ = "admin_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    admin_id: Mapped[int] = mapped_column(Integer, ForeignKey("admin_users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="127.0.0.1")
    user_agent: Mapped[str] = mapped_column(String(255), default="")


class ADConfiguration(Base):
    __tablename__ = "ad_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    directory_mode: Mapped[str] = mapped_column(String(16), default="live")  # "live" or "sandbox"
    dc_host: Mapped[str] = mapped_column(String(255), default="dc1.corp.example.test")
    ldap_port: Mapped[int] = mapped_column(Integer, default=389)
    ldaps_port: Mapped[int] = mapped_column(Integer, default=636)
    use_ldaps: Mapped[bool] = mapped_column(Boolean, default=True)
    use_starttls: Mapped[bool] = mapped_column(Boolean, default=False)
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=False)
    domain_name: Mapped[str] = mapped_column(String(255), default="corp.example.test")
    netbios_name: Mapped[str] = mapped_column(String(32), default="CORP")
    base_dn: Mapped[str] = mapped_column(String(255), default="DC=corp,DC=example,DC=test")
    bind_dn: Mapped[str] = mapped_column(String(255), default="Administrator@corp.example.test")
    bind_password_enc: Mapped[str] = mapped_column(Text, default="")
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=5)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)


class DepartmentMetadata(Base):
    __tablename__ = "department_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    code: Mapped[str] = mapped_column(String(24), default="")
    ou_dn: Mapped[str] = mapped_column(String(255), default="")
    manager: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    vlan_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    subnet: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, index=True)
    actor_username: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    target_type: Mapped[str] = mapped_column(String(40))
    target_name: Mapped[str] = mapped_column(String(160))
    target_dn: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(24), default="success")
    mode: Mapped[str] = mapped_column(String(16), default="live")
    details: Mapped[str] = mapped_column(Text, default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="127.0.0.1")


# --- Explicit Offline Sandbox Tables (ONLY queried when directory_mode == "sandbox") ---


class SandboxOU(Base):
    __tablename__ = "sandbox_ous"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    dn: Mapped[str] = mapped_column(String(255), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    manager: Mapped[str] = mapped_column(String(120), default="")
    vlan_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    subnet: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)


class SandboxUser(Base):
    __tablename__ = "sandbox_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(64))
    last_name: Mapped[str] = mapped_column(String(64))
    full_name: Mapped[str] = mapped_column(String(128))
    employee_id: Mapped[str] = mapped_column(String(40), default="")
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(160), default="")
    department: Mapped[str] = mapped_column(String(100), default="")
    job_title: Mapped[str] = mapped_column(String(100), default="")
    ou_dn: Mapped[str] = mapped_column(String(255))
    dn: Mapped[str] = mapped_column(String(255), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    password_hash: Mapped[str] = mapped_column(String(256), default="")
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    last_logon: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SandboxGroup(Base):
    __tablename__ = "sandbox_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    dn: Mapped[str] = mapped_column(String(255), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    scope: Mapped[str] = mapped_column(String(32), default="Global")
    group_type: Mapped[str] = mapped_column(String(32), default="Security")
    ou_dn: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)


class SandboxGroupMember(Base):
    __tablename__ = "sandbox_group_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(Integer, ForeignKey("sandbox_groups.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sandbox_users.id", ondelete="CASCADE"))


class SandboxComputer(Base):
    __tablename__ = "sandbox_computers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    dns_hostname: Mapped[str] = mapped_column(String(255), default="")
    os_name: Mapped[str] = mapped_column(String(120), default="Windows 10 Pro")
    os_version: Mapped[str] = mapped_column(String(64), default="10.0 (19045)")
    ou_dn: Mapped[str] = mapped_column(String(255))
    dn: Mapped[str] = mapped_column(String(255), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    department: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)


class SandboxPolicy(Base):
    __tablename__ = "sandbox_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    min_pwd_length: Mapped[int] = mapped_column(Integer, default=10)
    pwd_history_length: Mapped[int] = mapped_column(Integer, default=12)
    max_pwd_age_days: Mapped[int] = mapped_column(Integer, default=90)
    min_pwd_age_days: Mapped[int] = mapped_column(Integer, default=1)
    lockout_threshold: Mapped[int] = mapped_column(Integer, default=5)
    lockout_duration_mins: Mapped[int] = mapped_column(Integer, default=30)
    lockout_window_mins: Mapped[int] = mapped_column(Integer, default=30)
    complexity_enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class SandboxGPO(Base):
    __tablename__ = "sandbox_gpos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    guid: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    linked_ou: Mapped[str] = mapped_column(String(255))
    sysvol_path: Mapped[str] = mapped_column(String(255))
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(40), default="Enabled")
    description: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)


class HealingEvent(Base):
    """A detection or recovery action recorded by the self-healing controller."""

    __tablename__ = "healing_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, index=True)
    site: Mapped[str] = mapped_column(String(40), index=True)
    source: Mapped[str] = mapped_column(String(60), default="selfheal-controller")
    kind: Mapped[str] = mapped_column(String(40), index=True)  # detection | action | verification | escalation | info
    condition: Mapped[str] = mapped_column(String(80), index=True)
    target: Mapped[str] = mapped_column(String(160))
    action: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(30), default="info")  # detected | in_progress | succeeded | failed | skipped
    incident_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    message: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[str] = mapped_column(Text, default="")


class PlatformAlert(Base):
    """Alerts pushed by Alertmanager (webhook receiver)."""

    __tablename__ = "platform_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    alertname: Mapped[str] = mapped_column(String(120))
    severity: Mapped[str] = mapped_column(String(30), default="warning")
    status: Mapped[str] = mapped_column(String(20), default="firing")
    site: Mapped[str] = mapped_column(String(40), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    starts_at: Mapped[str] = mapped_column(String(40), default="")
    ends_at: Mapped[str] = mapped_column(String(40), default="")
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, index=True)
    labels: Mapped[str] = mapped_column(Text, default="")
