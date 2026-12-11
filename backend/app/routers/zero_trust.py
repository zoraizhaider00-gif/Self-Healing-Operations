"""Zero Trust Dashboard, Identity Verification, Policies, Access Evaluation & Network Security Router."""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.models.access_policy import AccessPolicy, MFASetting
from app.models.device import RegisteredDevice
from app.models.security_event import AccessRequestLog, AuthenticationEvent, SecurityAlert
from app.services.audit import record_activity
from app.services.cisco_lab import get_cisco_lab_blueprint
from app.services.directory_service import DirectoryService
from app.services.policy_service import create_policy, list_policies, update_policy
from app.services.zero_trust_engine import authenticate_ad_identity, evaluate_zero_trust_access

router = APIRouter(prefix="/api/zero-trust", tags=["Zero Trust Security"])


class IdentityAuthRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class PolicyCreateBody(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    description: str = Field(default="", max_length=500)
    resource: str = Field(..., min_length=2, max_length=100)
    department_scope: str = Field(default="All", max_length=64)
    allowed_roles: list[str] = Field(default_factory=list)
    allowed_groups: list[str] = Field(default_factory=list)
    allowed_vlans: list[int] = Field(default_factory=list)
    require_trusted_device: bool = True
    require_mfa: bool = True
    require_admin_approval_on_untrusted: bool = True
    effect: str = Field(default="ALLOW", pattern=r"^(ALLOW|DENY)$")
    priority: int = Field(default=100, ge=1, le=1000)
    is_active: bool = True


class PolicyUpdateBody(BaseModel):
    name: Optional[str] = Field(default=None, min_length=3, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    resource: Optional[str] = Field(default=None, min_length=2, max_length=100)
    department_scope: Optional[str] = Field(default=None, max_length=64)
    allowed_roles: Optional[list[str]] = None
    allowed_groups: Optional[list[str]] = None
    allowed_vlans: Optional[list[int]] = None
    require_trusted_device: Optional[bool] = None
    require_mfa: Optional[bool] = None
    require_admin_approval_on_untrusted: Optional[bool] = None
    effect: Optional[str] = Field(default=None, pattern=r"^(ALLOW|DENY)$")
    priority: Optional[int] = Field(default=None, ge=1, le=1000)
    is_active: Optional[bool] = None


class AccessEvaluateBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    resource: str = Field(..., min_length=2, max_length=100)
    device_uid: Optional[str] = None
    source_vlan: Optional[int] = Field(default=None, ge=1, le=4094)
    source_ip: str = Field(default="127.0.0.1", max_length=64)
    action: str = Field(default="access", max_length=40)
    mfa_code: Optional[str] = None
    mfa_verified: bool = False
    simulate_mfa_failure: bool = False
    is_simulated: bool = False


@router.get("/dashboard")
def get_zero_trust_dashboard(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    total_devices = db.query(RegisteredDevice).count()
    trusted_devices = db.query(RegisteredDevice).filter(RegisteredDevice.trust_status == "trusted").count()
    untrusted_devices = total_devices - trusted_devices

    total_requests = db.query(AccessRequestLog).count()
    allowed_requests = db.query(AccessRequestLog).filter(AccessRequestLog.decision == "ALLOW").count()
    denied_requests = db.query(AccessRequestLog).filter(AccessRequestLog.decision == "DENY").count()
    challenge_requests = total_requests - allowed_requests - denied_requests

    open_alerts = db.query(SecurityAlert).filter(SecurityAlert.status == "open").count()
    total_alerts = db.query(SecurityAlert).count()
    failed_auth = db.query(AuthenticationEvent).filter(AuthenticationEvent.outcome == "failure").count()
    mfa_enabled_users = db.query(MFASetting).filter(MFASetting.is_enabled.is_(True)).count()

    # Overall posture
    if open_alerts > 0 and denied_requests > allowed_requests:
        overall_status = "Attention Required"
    elif mfa_enabled_users == 0 and total_requests == 0:
        overall_status = "Baseline Ready"
    else:
        overall_status = "Enforcing Zero Trust"

    recent_events = db.query(AccessRequestLog).order_by(AccessRequestLog.created_at.desc()).limit(8).all()
    recent_alerts = db.query(SecurityAlert).order_by(SecurityAlert.created_at.desc()).limit(5).all()

    # Department breakdown from real access logs
    dept_map: dict[str, dict[str, int]] = {}
    for log in db.query(AccessRequestLog).all():
        dept = log.user_department or "Unassigned"
        bucket = dept_map.setdefault(dept, {"department": dept, "allowed": 0, "denied": 0, "challenged": 0})
        if log.decision == "ALLOW":
            bucket["allowed"] += 1
        elif log.decision == "DENY":
            bucket["denied"] += 1
        else:
            bucket["challenged"] += 1

    # Decision distribution
    decision_chart = [
        {"name": "Allow", "value": allowed_requests, "color": "#10b981"},
        {"name": "Deny", "value": denied_requests, "color": "#ef4444"},
        {"name": "Challenge (MFA / Approval)", "value": challenge_requests, "color": "#f59e0b"},
    ]

    device_trust_chart = [
        {"name": "Trusted", "value": trusted_devices, "color": "#10b981"},
        {
            "name": "Untrusted / Pending",
            "value": db.query(RegisteredDevice).filter(RegisteredDevice.trust_status == "untrusted").count(),
            "color": "#f59e0b",
        },
        {
            "name": "Revoked",
            "value": db.query(RegisteredDevice).filter(RegisteredDevice.trust_status == "revoked").count(),
            "color": "#ef4444",
        },
    ]

    return {
        "directory_mode": svc.mode,
        "overall_status": overall_status,
        "metrics": {
            "total_devices": total_devices,
            "trusted_devices": trusted_devices,
            "untrusted_devices": untrusted_devices,
            "total_access_requests": total_requests,
            "allowed_requests": allowed_requests,
            "denied_requests": denied_requests,
            "open_security_alerts": open_alerts,
            "total_security_alerts": total_alerts,
            "failed_auth_attempts": failed_auth,
            "mfa_enabled_users": mfa_enabled_users,
            "active_policies": db.query(AccessPolicy).filter(AccessPolicy.is_active.is_(True)).count(),
        },
        "device_trust_chart": device_trust_chart,
        "access_decision_chart": decision_chart,
        "department_security_stats": list(dept_map.values()),
        "recent_access_events": [
            {
                "id": e.id,
                "request_id": e.request_id,
                "username": e.username,
                "user_department": e.user_department,
                "device_name": e.device_name,
                "resource": e.resource,
                "decision": e.decision,
                "policy_name": e.policy_name,
                "is_simulated": e.is_simulated,
                "created_at": e.created_at.isoformat(),
            }
            for e in recent_events
        ],
        "recent_alerts": [
            {
                "id": a.id,
                "title": a.title,
                "severity": a.severity,
                "status": a.status,
                "is_simulated": a.is_simulated,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_alerts
        ],
    }


@router.post("/identity/authenticate")
def verify_identity(
    payload: IdentityAuthRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    ip = request.client.host if request.client else "127.0.0.1"
    res = authenticate_ad_identity(db, username=payload.username, password=payload.password, source_ip=ip)
    record_activity(
        db,
        actor_username=admin.username,
        action="ZT_IDENTITY_CHECK",
        target_type="DirectoryUser",
        target_name=payload.username,
        status="success" if res.get("authenticated") else "failure",
        mode=res.get("mode", "live"),
        details=res.get("reason") or "Verified AD employee identity.",
        request=request,
    )
    return res


@router.get("/identity/events")
def list_auth_events(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(AuthenticationEvent).order_by(AuthenticationEvent.created_at.desc()).limit(100).all()
    return {
        "items": [
            {
                "id": r.id,
                "username": r.username,
                "auth_method": r.auth_method,
                "outcome": r.outcome,
                "failure_reason": r.failure_reason,
                "source_ip": r.source_ip,
                "device_uid": r.device_uid,
                "is_simulated": r.is_simulated,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/policies")
def get_policies(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return {"items": list_policies(db)}


@router.post("/policies", status_code=status.HTTP_201_CREATED)
def add_policy(
    payload: PolicyCreateBody,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    try:
        pol = create_policy(db, payload.model_dump(), actor=admin.username)
        record_activity(
            db,
            actor_username=admin.username,
            action="ZT_POLICY_CREATED",
            target_type="AccessPolicy",
            target_name=pol["name"],
            details={"resource": pol["resource"], "effect": pol["effect"]},
            request=request,
        )
        return {"policy": pol}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put("/policies/{policy_id}")
def edit_policy(
    policy_id: int,
    payload: PolicyUpdateBody,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    try:
        pol = update_policy(db, policy_id, payload.model_dump(exclude_unset=True))
        record_activity(
            db,
            actor_username=admin.username,
            action="ZT_POLICY_UPDATED",
            target_type="AccessPolicy",
            target_name=pol["name"],
            details=payload.model_dump(exclude_unset=True),
            request=request,
        )
        return {"policy": pol}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/policies/{policy_id}/toggle")
def toggle_policy(
    policy_id: int,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    pol = db.query(AccessPolicy).filter(AccessPolicy.id == policy_id).first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found.")
    updated = update_policy(db, policy_id, {"is_active": not pol.is_active})
    record_activity(
        db,
        actor_username=admin.username,
        action="ZT_POLICY_TOGGLED",
        target_type="AccessPolicy",
        target_name=updated["name"],
        details={"is_active": updated["is_active"]},
        request=request,
    )
    return {"policy": updated}


@router.post("/access/evaluate")
def evaluate_access(
    payload: AccessEvaluateBody,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    ip = payload.source_ip or (request.client.host if request.client else "127.0.0.1")
    return evaluate_zero_trust_access(
        db,
        username=payload.username,
        resource=payload.resource,
        device_uid=payload.device_uid,
        source_vlan=payload.source_vlan,
        source_ip=ip,
        action=payload.action,
        mfa_code=payload.mfa_code,
        mfa_verified=payload.mfa_verified,
        simulate_mfa_failure=payload.simulate_mfa_failure,
        actor_username=admin.username,
        is_simulated=payload.is_simulated,
    )


@router.get("/access-logs")
def get_access_logs(
    decision: str = "",
    resource: str = "",
    limit: int = 150,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(AccessRequestLog)
    if decision and decision.lower() != "all":
        query = query.filter(AccessRequestLog.decision == decision.upper())
    if resource and resource.lower() != "all":
        query = query.filter(AccessRequestLog.resource == resource)
    rows = query.order_by(AccessRequestLog.created_at.desc()).limit(min(limit, 500)).all()
    return {
        "items": [
            {
                "id": r.id,
                "request_id": r.request_id,
                "username": r.username,
                "user_role": r.user_role,
                "user_department": r.user_department,
                "device_id": r.device_id,
                "device_name": r.device_name,
                "device_trust_status": r.device_trust_status,
                "resource": r.resource,
                "action": r.action,
                "source_vlan": r.source_vlan,
                "source_ip": r.source_ip,
                "mfa_verified": r.mfa_verified,
                "policy_name": r.policy_name,
                "decision": r.decision,
                "reason": r.reason,
                "is_simulated": r.is_simulated,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/network-security")
def get_network_security_overview(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    blueprint = get_cisco_lab_blueprint()
    vlan_blocks = (
        db.query(AccessRequestLog)
        .filter(AccessRequestLog.source_vlan.isnot(None), AccessRequestLog.decision == "DENY")
        .order_by(AccessRequestLog.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "simulation_disclaimer": (
            "Cisco Packet Tracer is an isolated network simulation environment. "
            "Packet Tracer ACLs demonstrate L3/VLAN segmentation inside the lab topology and do NOT "
            "enforce traffic between your Windows 10 Pro host and VMware Ubuntu VM. "
            "Actual application access control is enforced by the Python Zero Trust Policy Engine."
        ),
        "vlans": blueprint["vlans"],
        "acl_rules": blueprint["acl_rules"],
        "segmentation_policies": [
            {"source": "VLAN 20 (HR)", "destination": "VLAN 30 (Finance)", "policy": "DENY", "enforcement": "Cisco Extended ACL FINANCE_PROTECT_OUT + Backend Policy Deny-HR-To-Finance-ERP"},
            {"source": "VLAN 30 (Finance)", "destination": "VLAN 20 (HR)", "policy": "DENY", "enforcement": "Cisco Extended ACL HR_PROTECT_OUT + Default-Deny Policy"},
            {"source": "VLAN 10 (IT)", "destination": "VLAN 99 (Management/Server-PT)", "policy": "ALLOW (Verified)", "enforcement": "Trusted Device + TOTP MFA + IT-Admins Group"},
            {"source": "All VLANs (10/20/30)", "destination": "Server-PT (192.168.99.10)", "policy": "ALLOW Services", "enforcement": "DHCP Relay, DNS (53), HTTP (80), FTP (20-21), Syslog (514)"},
        ],
        "simulated_blocked_connections": [
            {"id": "PT-SIM-1", "source_vlan": 20, "source_ip": "192.168.20.11", "dest_ip": "192.168.30.10", "protocol": "ICMP/TCP", "acl": "FINANCE_PROTECT_OUT", "action": "DENIED (Simulated Packet Tracer Reference)"},
            {"id": "PT-SIM-2", "source_vlan": 30, "source_ip": "192.168.30.12", "dest_ip": "192.168.20.10", "protocol": "ICMP/TCP", "acl": "HR_PROTECT_OUT", "action": "DENIED (Simulated Packet Tracer Reference)"},
        ],
        "network_security_events": [
            {
                "id": e.id,
                "request_id": e.request_id,
                "username": e.username,
                "source_vlan": e.source_vlan,
                "source_ip": e.source_ip,
                "resource": e.resource,
                "decision": e.decision,
                "reason": e.reason,
                "is_simulated": e.is_simulated,
                "created_at": e.created_at.isoformat(),
            }
            for e in vlan_blocks
        ],
    }
