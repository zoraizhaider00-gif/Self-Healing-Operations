"""Centralized Zero Trust Policy Engine (NIST SP 800-207 / CISA ZTMM).

Evaluates 7 dimensions before granting access:
1. User identity (existence, enabled/locked status)
2. User role and Active Directory group membership
3. Device trust status & signed device credential validity
4. Requested application/resource
5. Network access context (VLAN/IP when supplied)
6. MFA verification status / TOTP code verification
7. Applicable Zero Trust access policies (default-deny)
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.access_policy import AccessPolicy, MFASetting
from app.models.security_event import AccessRequestLog, AuthenticationEvent
from app.services.ad_client import ADConnectionError, ADOperationError, ADSettingsData, SambaADClient
from app.services.audit import record_activity
from app.core.security import decrypt_secret, verify_password
from app.db.models import SandboxUser
from app.services.device_service import (
    get_device_by_uid,
    record_device_history,
    verify_device_credential,
)
from app.services.directory_service import DirectoryService
from app.services.mfa_service import verify_mfa
from app.services.policy_service import ensure_default_policies
from app.services.security_monitoring import (
    evaluate_auth_anomaly,
    evaluate_denied_access_anomaly,
    record_security_alert,
)


def authenticate_ad_identity(
    db: Session,
    *,
    username: str,
    password: str,
    source_ip: str = "127.0.0.1",
) -> dict[str, Any]:
    """Verify an employee's Active Directory identity without storing their AD password."""
    svc = DirectoryService(db)
    is_sim = svc.mode == "sandbox"

    try:
        user = svc.get_user(username)
    except (ADConnectionError, ADOperationError) as exc:
        db.add(
            AuthenticationEvent(
                username=username,
                auth_method="ad_bind",
                outcome="failure",
                failure_reason=str(exc),
                source_ip=source_ip,
                is_simulated=is_sim,
            )
        )
        db.commit()
        evaluate_auth_anomaly(db, username=username, source_ip=source_ip, is_simulated=is_sim)
        return {"authenticated": False, "reason": str(exc), "mode": svc.mode}

    if not user["enabled"]:
        reason = f"Account '{username}' is disabled in directory."
        db.add(
            AuthenticationEvent(
                username=username,
                auth_method="ad_bind",
                outcome="failure",
                failure_reason=reason,
                source_ip=source_ip,
                is_simulated=is_sim,
            )
        )
        db.commit()
        evaluate_auth_anomaly(db, username=username, source_ip=source_ip, is_simulated=is_sim)
        return {"authenticated": False, "reason": reason, "user": user, "mode": svc.mode}

    if user["locked"]:
        reason = f"Account '{username}' is currently locked out."
        db.add(
            AuthenticationEvent(
                username=username,
                auth_method="ad_bind",
                outcome="failure",
                failure_reason=reason,
                source_ip=source_ip,
                is_simulated=is_sim,
            )
        )
        db.commit()
        evaluate_auth_anomaly(db, username=username, source_ip=source_ip, is_simulated=is_sim)
        return {"authenticated": False, "reason": reason, "user": user, "mode": svc.mode}

    # Verify credential directly against Live Samba AD bind OR Sandbox hash (never persisting raw AD password)
    pwd_valid = False
    if svc.mode == "live":
        try:
            test_client = SambaADClient(
                ADSettingsData(
                    dc_host=svc.config.dc_host,
                    ldap_port=svc.config.ldap_port,
                    ldaps_port=svc.config.ldaps_port,
                    use_ldaps=svc.config.use_ldaps,
                    use_starttls=svc.config.use_starttls,
                    verify_tls=svc.config.verify_tls,
                    domain_name=svc.config.domain_name,
                    netbios_name=svc.config.netbios_name,
                    base_dn=svc.config.base_dn,
                    bind_dn=user.get("upn") or f"{username}@{svc.config.domain_name}",
                    bind_password=password,
                    timeout_seconds=svc.config.timeout_seconds,
                )
            )
            test_client.test_connection()
            pwd_valid = True
        except ADConnectionError:
            pwd_valid = False
    else:
        su = db.query(SandboxUser).filter(SandboxUser.username.ilike(username)).first()
        pwd_valid = bool(su and verify_password(password, su.password_hash))

    if not pwd_valid:
        db.add(
            AuthenticationEvent(
                username=username,
                auth_method="ad_bind",
                outcome="failure",
                failure_reason="Invalid directory password.",
                source_ip=source_ip,
                is_simulated=is_sim,
            )
        )
        db.commit()
        evaluate_auth_anomaly(db, username=username, source_ip=source_ip, is_simulated=is_sim)
        return {"authenticated": False, "reason": "Invalid directory credentials.", "mode": svc.mode}

    mfa_rec = db.query(MFASetting).filter(MFASetting.username.ilike(username)).first()
    db.add(
        AuthenticationEvent(
            username=username,
            auth_method="ad_bind",
            outcome="success",
            failure_reason="",
            source_ip=source_ip,
            is_simulated=is_sim,
        )
    )
    db.commit()
    return {
        "authenticated": True,
        "mode": svc.mode,
        "user": user,
        "mfa_enrolled": bool(mfa_rec and mfa_rec.is_enabled),
    }


def _policy_matches_user(policy: AccessPolicy, department: str, role: str, groups: list[str]) -> bool:
    scope = (policy.department_scope or "All").strip()
    if scope.lower() != "all" and scope.lower() != (department or "").lower():
        return False

    allowed_roles = [r.lower() for r in json.loads(policy.allowed_roles_json or "[]")]
    allowed_groups = [g.lower() for g in json.loads(policy.allowed_groups_json or "[]")]
    user_groups_lower = {g.lower() for g in groups}

    if not allowed_roles and not allowed_groups:
        return True

    role_match = (department or "").lower() in allowed_roles or (role or "").lower() in allowed_roles
    group_match = bool(user_groups_lower.intersection(allowed_groups))
    return role_match or group_match


def evaluate_zero_trust_access(
    db: Session,
    *,
    username: str,
    resource: str,
    device_uid: Optional[str] = None,
    source_vlan: Optional[int] = None,
    source_ip: str = "127.0.0.1",
    action: str = "access",
    mfa_code: Optional[str] = None,
    mfa_verified: bool = False,
    simulate_mfa_failure: bool = False,
    actor_username: str = "policy-engine",
    is_simulated: bool = False,
) -> dict[str, Any]:
    """Run full Zero Trust policy evaluation and emit audit/alert records."""
    ensure_default_policies(db)
    svc = DirectoryService(db)
    effective_sim = is_simulated or (svc.mode == "sandbox")
    request_id = f"ZT-{uuid.uuid4().hex[:10].upper()}"

    checks: dict[str, Any] = {
        "identity_verified": False,
        "account_active": False,
        "device_registered": False,
        "device_trusted": False,
        "credential_valid": False,
        "network_context_ok": True,
        "mfa_verified": False,
        "policy_matched": None,
    }

    def _finalize(
        decision: str,
        reason: str,
        *,
        user_dept: str = "",
        user_role: str = "",
        device_obj=None,
        policy_obj: Optional[AccessPolicy] = None,
        mfa_ok: bool = False,
        alert_triggered: bool = False,
    ) -> dict[str, Any]:
        log_row = AccessRequestLog(
            request_id=request_id,
            username=username,
            user_role=user_role,
            user_department=user_dept,
            device_id=device_obj.id if device_obj else None,
            device_name=device_obj.device_name if device_obj else "Unregistered",
            device_trust_status=device_obj.trust_status if device_obj else "unregistered",
            resource=resource,
            action=action,
            source_vlan=source_vlan,
            source_ip=source_ip,
            mfa_verified=mfa_ok,
            policy_id=policy_obj.id if policy_obj else None,
            policy_name=policy_obj.name if policy_obj else "Default-Deny",
            decision=decision,
            reason=reason,
            is_simulated=effective_sim,
        )
        db.add(log_row)
        db.commit()

        if device_obj:
            record_device_history(
                db,
                device=device_obj,
                username=username,
                resource=resource,
                decision=decision,
                source_ip=source_ip,
                source_vlan=source_vlan,
                details=reason,
            )

        record_activity(
            db,
            actor_username=actor_username,
            action=f"ZT_ACCESS_{decision}",
            target_type="ZeroTrustResource",
            target_name=f"{username} -> {resource}",
            status="success" if decision == "ALLOW" else "failure",
            mode=svc.mode,
            details={"request_id": request_id, "device_uid": device_uid, "reason": reason},
        )

        if decision == "DENY":
            anomaly_alert = evaluate_denied_access_anomaly(
                db,
                username=username,
                resource=resource,
                device_id=device_obj.id if device_obj else None,
                is_simulated=effective_sim,
            )
            if anomaly_alert:
                alert_triggered = True

        return {
            "request_id": request_id,
            "decision": decision,
            "reason": reason,
            "username": username,
            "user_department": user_dept,
            "user_role": user_role,
            "resource": resource,
            "device_uid": device_uid,
            "device_trust_status": device_obj.trust_status if device_obj else "unregistered",
            "policy_name": policy_obj.name if policy_obj else "Default-Deny",
            "checks": checks,
            "alert_triggered": alert_triggered,
            "is_simulated": effective_sim,
        }

    # 1. Verify User Identity & AD Status
    try:
        user = svc.get_user(username)
    except (ADConnectionError, ADOperationError) as exc:
        return _finalize("DENY", f"Identity verification failed: {exc}")

    checks["identity_verified"] = True
    user_dept = user.get("department", "")
    user_role = user.get("job_title") or user_dept
    user_groups = user.get("groups", [])

    if not user.get("enabled") or user.get("locked"):
        reason = "User account is disabled or locked in Active Directory."
        return _finalize("DENY", reason, user_dept=user_dept, user_role=user_role)
    checks["account_active"] = True

    # 2. Evaluate Applicable Active Policies ordered by priority
    policies = (
        db.query(AccessPolicy)
        .filter(AccessPolicy.is_active.is_(True))
        .order_by(AccessPolicy.priority.asc(), AccessPolicy.id.asc())
        .all()
    )
    matching_policies = [
        p
        for p in policies
        if (p.resource == resource or p.resource == "*") and _policy_matches_user(p, user_dept, user_role, user_groups)
    ]

    # Check explicit DENY policies first (least privilege / segmentation)
    deny_pol = next((p for p in matching_policies if p.effect == "DENY"), None)
    if deny_pol:
        checks["policy_matched"] = deny_pol.name
        device_obj = get_device_by_uid(db, device_uid) if device_uid else None
        record_security_alert(
            db,
            alert_type="UNAUTHORIZED_RESOURCE_ACCESS",
            severity="high",
            title=f"Unauthorized access to the {resource} resource was denied.",
            description=f"{user_dept} user '{username}' was blocked by policy '{deny_pol.name}' ({deny_pol.description}).",
            username=username,
            device_id=device_obj.id if device_obj else None,
            resource=resource,
            is_simulated=effective_sim,
        )
        return _finalize(
            "DENY",
            f"Blocked by explicit policy '{deny_pol.name}': {deny_pol.description}",
            user_dept=user_dept,
            user_role=user_role,
            device_obj=device_obj,
            policy_obj=deny_pol,
            alert_triggered=True,
        )

    allow_pol = next((p for p in matching_policies if p.effect == "ALLOW"), None)
    if not allow_pol:
        device_obj = get_device_by_uid(db, device_uid) if device_uid else None
        record_security_alert(
            db,
            alert_type="UNAUTHORIZED_RESOURCE_ACCESS",
            severity="medium",
            title=f"Unauthorized access to the {resource} resource was denied.",
            description=f"No active Zero Trust policy permits {user_dept or 'unknown'} user '{username}' to access '{resource}'.",
            username=username,
            device_id=device_obj.id if device_obj else None,
            resource=resource,
            is_simulated=effective_sim,
        )
        return _finalize(
            "DENY",
            f"Default-Deny: User '{username}' ({user_dept}) lacks permission for '{resource}'.",
            user_dept=user_dept,
            user_role=user_role,
            device_obj=device_obj,
            alert_triggered=True,
        )

    checks["policy_matched"] = allow_pol.name

    # 3. Check Device Registration, Trust Status, and Signed Credential
    device_obj = get_device_by_uid(db, device_uid) if device_uid else None
    if not device_obj:
        if allow_pol.require_admin_approval_on_untrusted:
            return _finalize(
                "REQUIRE_ADMIN_APPROVAL",
                "Unregistered device detected. Device enrollment and administrator approval required before access.",
                user_dept=user_dept,
                user_role=user_role,
                policy_obj=allow_pol,
            )
        return _finalize(
            "DENY",
            "Access denied: request did not originate from a registered device.",
            user_dept=user_dept,
            user_role=user_role,
            policy_obj=allow_pol,
        )

    checks["device_registered"] = True
    if device_obj.trust_status == "revoked" or device_obj.registration_status == "revoked":
        record_security_alert(
            db,
            alert_type="REVOKED_DEVICE_ACCESS",
            severity="critical",
            title=f"Untrusted device attempted to access {resource} resources.",
            description=f"Revoked device '{device_obj.device_name}' ({device_obj.device_uid}) used by '{username}' was denied access.",
            username=username,
            device_id=device_obj.id,
            resource=resource,
            is_simulated=effective_sim,
        )
        return _finalize(
            "DENY",
            f"Device '{device_obj.device_name}' trust has been revoked by an administrator.",
            user_dept=user_dept,
            user_role=user_role,
            device_obj=device_obj,
            policy_obj=allow_pol,
            alert_triggered=True,
        )

    if device_obj.trust_status != "trusted" or device_obj.registration_status != "approved":
        if allow_pol.require_admin_approval_on_untrusted and device_obj.registration_status == "pending_approval":
            return _finalize(
                "REQUIRE_ADMIN_APPROVAL",
                f"Device '{device_obj.device_name}' is pending administrator approval.",
                user_dept=user_dept,
                user_role=user_role,
                device_obj=device_obj,
                policy_obj=allow_pol,
            )
        record_security_alert(
            db,
            alert_type="UNTRUSTED_DEVICE_ACCESS",
            severity="high",
            title=f"Untrusted device attempted to access {resource} resources.",
            description=f"Untrusted device '{device_obj.device_name}' ({device_obj.device_uid}) attempted access by '{username}'.",
            username=username,
            device_id=device_obj.id,
            resource=resource,
            is_simulated=effective_sim,
        )
        return _finalize(
            "DENY",
            f"Device '{device_obj.device_name}' is marked untrusted.",
            user_dept=user_dept,
            user_role=user_role,
            device_obj=device_obj,
            policy_obj=allow_pol,
            alert_triggered=True,
        )

    cred_ok, cred_reason = verify_device_credential(db, device_obj)
    if not cred_ok:
        return _finalize(
            "DENY",
            cred_reason,
            user_dept=user_dept,
            user_role=user_role,
            device_obj=device_obj,
            policy_obj=allow_pol,
        )
    checks["device_trusted"] = True
    checks["credential_valid"] = True

    # 4. Network Context Check (when source_vlan is specified)
    allowed_vlans = json.loads(allow_pol.allowed_vlans_json or "[]")
    if source_vlan is not None and allowed_vlans and source_vlan not in allowed_vlans:
        checks["network_context_ok"] = False
        record_security_alert(
            db,
            alert_type="NETWORK_SEGMENT_VIOLATION",
            severity="high",
            title=f"Unauthorized VLAN {source_vlan} access attempt to {resource}.",
            description=f"User '{username}' from VLAN {source_vlan} ({source_ip}) violated allowed VLAN scope {allowed_vlans}.",
            username=username,
            device_id=device_obj.id,
            resource=resource,
            is_simulated=effective_sim,
        )
        return _finalize(
            "DENY",
            f"Network context denied: VLAN {source_vlan} is outside permitted segments {allowed_vlans}.",
            user_dept=user_dept,
            user_role=user_role,
            device_obj=device_obj,
            policy_obj=allow_pol,
            alert_triggered=True,
        )

    # 5. MFA Verification Check
    mfa_ok = mfa_verified
    if allow_pol.require_mfa:
        if simulate_mfa_failure:
            db.add(
                AuthenticationEvent(
                    username=username,
                    auth_method="totp_mfa",
                    outcome="failure",
                    failure_reason="MFA verification failed during Zero Trust access check.",
                    source_ip=source_ip,
                    device_uid=device_obj.device_uid,
                    is_simulated=effective_sim,
                )
            )
            db.commit()
            record_security_alert(
                db,
                alert_type="MFA_VERIFICATION_FAILED",
                severity="high",
                title=f"MFA verification failed for '{username}' accessing {resource}.",
                description=f"Zero Trust access denied because '{username}' failed TOTP MFA challenge.",
                username=username,
                device_id=device_obj.id,
                resource=resource,
                is_simulated=effective_sim,
            )
            return _finalize(
                "DENY",
                "MFA verification failed. Access denied per Zero Trust policy.",
                user_dept=user_dept,
                user_role=user_role,
                device_obj=device_obj,
                policy_obj=allow_pol,
                mfa_ok=False,
                alert_triggered=True,
            )

        if mfa_code:
            res = verify_mfa(db, username, mfa_code, source_ip=source_ip, is_simulated=effective_sim)
            if not res["verified"]:
                return _finalize(
                    "DENY",
                    res.get("reason", "MFA verification failed."),
                    user_dept=user_dept,
                    user_role=user_role,
                    device_obj=device_obj,
                    policy_obj=allow_pol,
                    mfa_ok=False,
                    alert_triggered=True,
                )
            mfa_ok = True

        if not mfa_ok:
            return _finalize(
                "REQUIRE_MFA",
                f"Policy '{allow_pol.name}' requires TOTP MFA verification before granting access.",
                user_dept=user_dept,
                user_role=user_role,
                device_obj=device_obj,
                policy_obj=allow_pol,
                mfa_ok=False,
            )

    checks["mfa_verified"] = mfa_ok
    return _finalize(
        "ALLOW",
        f"All Zero Trust checks passed (Identity, Trusted Device '{device_obj.device_name}', MFA, Policy '{allow_pol.name}').",
        user_dept=user_dept,
        user_role=user_role,
        device_obj=device_obj,
        policy_obj=allow_pol,
        mfa_ok=mfa_ok,
    )
