"""Safe Predefined Zero Trust Access Policy Management Service."""

from __future__ import annotations

import json
from typing import Any
from sqlalchemy.orm import Session

from app.models.access_policy import AccessPolicy


DEFAULT_ZT_POLICIES = [
    {
        "name": "Deny-HR-To-Finance-ERP",
        "description": "Explicitly deny Human Resources personnel from accessing Finance ERP resources (NIST SP 800-207 segmentation).",
        "resource": "FINANCE_ERP",
        "department_scope": "HR",
        "allowed_roles": ["HR"],
        "allowed_groups": ["HR-Staff"],
        "allowed_vlans": [20],
        "require_trusted_device": True,
        "require_mfa": True,
        "require_admin_approval_on_untrusted": False,
        "effect": "DENY",
        "priority": 10,
        "is_active": True,
    },
    {
        "name": "HR-Portal-ZeroTrust-Access",
        "description": "Allow HR employees (and IT support) access to HR Portal from trusted devices after MFA verification.",
        "resource": "HR_PORTAL",
        "department_scope": "All",
        "allowed_roles": ["HR", "IT"],
        "allowed_groups": ["HR-Staff", "IT-Admins"],
        "allowed_vlans": [10, 20],
        "require_trusted_device": True,
        "require_mfa": True,
        "require_admin_approval_on_untrusted": True,
        "effect": "ALLOW",
        "priority": 20,
        "is_active": True,
    },
    {
        "name": "Finance-ERP-ZeroTrust-Access",
        "description": "Restrict Finance ERP strictly to Finance & Management users on VLAN 30/99 with trusted devices and MFA.",
        "resource": "FINANCE_ERP",
        "department_scope": "All",
        "allowed_roles": ["Finance", "Management"],
        "allowed_groups": ["Finance-Team", "Executive-Board"],
        "allowed_vlans": [30, 99],
        "require_trusted_device": True,
        "require_mfa": True,
        "require_admin_approval_on_untrusted": True,
        "effect": "ALLOW",
        "priority": 30,
        "is_active": True,
    },
    {
        "name": "IT-Management-Console-Access",
        "description": "Allow IT administrators access to infrastructure management resources from trusted devices with MFA.",
        "resource": "IT_MGMT_CONSOLE",
        "department_scope": "IT",
        "allowed_roles": ["IT"],
        "allowed_groups": ["IT-Admins", "Domain Admins"],
        "allowed_vlans": [10, 99],
        "require_trusted_device": True,
        "require_mfa": True,
        "require_admin_approval_on_untrusted": True,
        "effect": "ALLOW",
        "priority": 40,
        "is_active": True,
    },
    {
        "name": "Employee-Records-SelfService",
        "description": "Allow authenticated employees to view approved employee self-service records with MFA and trusted device.",
        "resource": "EMPLOYEE_RECORDS",
        "department_scope": "All",
        "allowed_roles": ["IT", "HR", "Finance", "Management"],
        "allowed_groups": [],
        "allowed_vlans": [10, 20, 30, 99],
        "require_trusted_device": True,
        "require_mfa": True,
        "require_admin_approval_on_untrusted": True,
        "effect": "ALLOW",
        "priority": 50,
        "is_active": True,
    },
]


def ensure_default_policies(db: Session) -> None:
    if db.query(AccessPolicy).count() > 0:
        return
    for p in DEFAULT_ZT_POLICIES:
        db.add(
            AccessPolicy(
                name=p["name"],
                description=p["description"],
                resource=p["resource"],
                department_scope=p["department_scope"],
                allowed_roles_json=json.dumps(p["allowed_roles"]),
                allowed_groups_json=json.dumps(p["allowed_groups"]),
                allowed_vlans_json=json.dumps(p["allowed_vlans"]),
                require_trusted_device=p["require_trusted_device"],
                require_mfa=p["require_mfa"],
                require_admin_approval_on_untrusted=p["require_admin_approval_on_untrusted"],
                effect=p["effect"],
                priority=p["priority"],
                is_active=p["is_active"],
                created_by="system",
            )
        )
    db.commit()


def serialize_policy(p: AccessPolicy) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "resource": p.resource,
        "department_scope": p.department_scope,
        "allowed_roles": json.loads(p.allowed_roles_json or "[]"),
        "allowed_groups": json.loads(p.allowed_groups_json or "[]"),
        "allowed_vlans": json.loads(p.allowed_vlans_json or "[]"),
        "require_trusted_device": p.require_trusted_device,
        "require_mfa": p.require_mfa,
        "require_admin_approval_on_untrusted": p.require_admin_approval_on_untrusted,
        "effect": p.effect,
        "priority": p.priority,
        "is_active": p.is_active,
        "created_by": p.created_by,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def list_policies(db: Session) -> list[dict[str, Any]]:
    ensure_default_policies(db)
    rows = db.query(AccessPolicy).order_by(AccessPolicy.priority.asc(), AccessPolicy.id.asc()).all()
    return [serialize_policy(r) for r in rows]


def create_policy(db: Session, payload: dict[str, Any], actor: str) -> dict[str, Any]:
    ensure_default_policies(db)
    existing = db.query(AccessPolicy).filter(AccessPolicy.name.ilike(payload["name"].strip())).first()
    if existing:
        raise ValueError(f"Policy '{payload['name']}' already exists.")
    pol = AccessPolicy(
        name=payload["name"].strip(),
        description=payload.get("description", "").strip(),
        resource=payload["resource"].strip(),
        department_scope=payload.get("department_scope", "All").strip(),
        allowed_roles_json=json.dumps(payload.get("allowed_roles", [])),
        allowed_groups_json=json.dumps(payload.get("allowed_groups", [])),
        allowed_vlans_json=json.dumps(payload.get("allowed_vlans", [])),
        require_trusted_device=payload.get("require_trusted_device", True),
        require_mfa=payload.get("require_mfa", True),
        require_admin_approval_on_untrusted=payload.get("require_admin_approval_on_untrusted", True),
        effect=payload.get("effect", "ALLOW").upper(),
        priority=int(payload.get("priority", 100)),
        is_active=payload.get("is_active", True),
        created_by=actor,
    )
    db.add(pol)
    db.commit()
    db.refresh(pol)
    return serialize_policy(pol)


def update_policy(db: Session, policy_id: int, updates: dict[str, Any]) -> dict[str, Any]:
    pol = db.query(AccessPolicy).filter(AccessPolicy.id == policy_id).first()
    if not pol:
        raise ValueError("Policy not found.")
    for field in (
        "name",
        "description",
        "resource",
        "department_scope",
        "require_trusted_device",
        "require_mfa",
        "require_admin_approval_on_untrusted",
        "effect",
        "priority",
        "is_active",
    ):
        if field in updates and updates[field] is not None:
            setattr(pol, field, updates[field])
    if "allowed_roles" in updates and updates["allowed_roles"] is not None:
        pol.allowed_roles_json = json.dumps(updates["allowed_roles"])
    if "allowed_groups" in updates and updates["allowed_groups"] is not None:
        pol.allowed_groups_json = json.dumps(updates["allowed_groups"])
    if "allowed_vlans" in updates and updates["allowed_vlans"] is not None:
        pol.allowed_vlans_json = json.dumps(updates["allowed_vlans"])
    db.commit()
    db.refresh(pol)
    return serialize_policy(pol)
