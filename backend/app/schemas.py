"""Pydantic request and response schemas for NEXUS AD MANAGER."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Optional
from pydantic import BaseModel, Field, StringConstraints

LabEmailStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=5, max_length=160, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]


# --- Auth & Setup ---


class SetupStatusResponse(BaseModel):
    initialized: bool
    directory_mode: str


class AdminSetupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    full_name: str = Field(..., min_length=2, max_length=120)
    email: LabEmailStr
    password: str = Field(..., min_length=10, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class AdminProfile(BaseModel):
    id: int
    username: str
    full_name: str
    email: str
    role: str
    last_login: Optional[datetime] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    admin: AdminProfile


class ChangeAdminPasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=10, max_length=128)


# --- Users ---


class UserCreateRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=64)
    last_name: str = Field(..., min_length=1, max_length=64)
    full_name: Optional[str] = Field(default=None, max_length=128)
    employee_id: str = Field(default="", max_length=40)
    username: str = Field(..., min_length=2, max_length=20, pattern=r"^[a-zA-Z0-9._-]+$")
    email: LabEmailStr
    department: str = Field(..., min_length=1, max_length=100)
    job_title: str = Field(default="", max_length=100)
    ou_dn: Optional[str] = Field(default=None, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    enabled: bool = True
    must_change_password: bool = False


class UserUpdateRequest(BaseModel):
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=64)
    last_name: Optional[str] = Field(default=None, min_length=1, max_length=64)
    full_name: Optional[str] = Field(default=None, max_length=128)
    employee_id: Optional[str] = Field(default=None, max_length=40)
    email: Optional[LabEmailStr] = None
    department: Optional[str] = Field(default=None, max_length=100)
    job_title: Optional[str] = Field(default=None, max_length=100)
    ou_dn: Optional[str] = Field(default=None, max_length=255)


class PasswordResetRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128)
    must_change_password: bool = False


# --- Departments & OUs ---


class DepartmentCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(default="", max_length=24)
    manager: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=500)
    vlan_id: Optional[int] = Field(default=None, ge=1, le=4094)
    subnet: str = Field(default="", max_length=64)
    create_ad_ou: bool = True


class DepartmentUpdateRequest(BaseModel):
    code: Optional[str] = Field(default=None, max_length=24)
    manager: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    vlan_id: Optional[int] = Field(default=None, ge=1, le=4094)
    subnet: Optional[str] = Field(default=None, max_length=64)


# --- Groups ---


class GroupCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=64)
    description: str = Field(default="", max_length=500)
    scope: str = Field(default="Global")  # Global, DomainLocal, Universal
    group_type: str = Field(default="Security")  # Security, Distribution
    ou_dn: Optional[str] = Field(default=None, max_length=255)


class GroupMemberRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)


# --- Computers ---


class ComputerCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=15, pattern=r"^[a-zA-Z0-9-]+$")
    os_name: str = Field(default="Windows 10 Pro", max_length=120)
    os_version: str = Field(default="10.0 (19045)", max_length=64)
    department: str = Field(default="", max_length=100)
    ou_dn: Optional[str] = Field(default=None, max_length=255)


class ComputerMoveRequest(BaseModel):
    ou_dn: str = Field(..., min_length=3, max_length=255)
    department: Optional[str] = None


# --- Policy & Settings ---


class PasswordPolicyUpdateRequest(BaseModel):
    min_pwd_length: int = Field(..., ge=4, le=24)
    pwd_history_length: int = Field(..., ge=0, le=24)
    max_pwd_age_days: int = Field(..., ge=1, le=365)
    min_pwd_age_days: int = Field(..., ge=0, le=90)
    lockout_threshold: int = Field(..., ge=0, le=50)
    lockout_duration_mins: int = Field(..., ge=1, le=1440)
    lockout_window_mins: int = Field(..., ge=1, le=1440)
    complexity_enabled: bool = True


class ADSettingsUpdateRequest(BaseModel):
    directory_mode: str = Field(..., pattern=r"^(live|sandbox)$")
    dc_host: str = Field(..., min_length=1, max_length=255)
    ldap_port: int = Field(default=389, ge=1, le=65535)
    ldaps_port: int = Field(default=636, ge=1, le=65535)
    use_ldaps: bool = True
    use_starttls: bool = False
    verify_tls: bool = False
    domain_name: str = Field(..., min_length=3, max_length=255)
    netbios_name: str = Field(default="CORP", min_length=1, max_length=32)
    base_dn: str = Field(..., min_length=3, max_length=255)
    bind_dn: str = Field(..., min_length=3, max_length=255)
    bind_password: Optional[str] = None
    timeout_seconds: int = Field(default=5, ge=2, le=30)


class GenericActionResponse(BaseModel):
    ok: bool
    message: str
    data: Optional[dict[str, Any]] = None
