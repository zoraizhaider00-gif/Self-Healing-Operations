"""Automated Zero Trust Policy Engine, MFA, Device Trust & Scenario Tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_DATA_DIR = Path(__file__).resolve().parent / ".tmp_zt_test_data"
os.environ["NEXUS_DATA_DIR"] = str(TEST_DATA_DIR)
os.environ["NEXUS_DB_PATH"] = str(TEST_DATA_DIR / "test_zt_nexus.db")

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.security import decrypt_secret  # noqa: E402
from app.db.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.access_policy import MFASetting  # noqa: E402
from app.services.mfa_service import generate_totp_code  # noqa: E402


@pytest.fixture(scope="module")
def zt_client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        # Setup root admin & switch explicitly to Sandbox AD mode for deterministic testing
        setup_res = c.post(
            "/api/auth/setup",
            json={
                "username": "ztadmin",
                "full_name": "Zero Trust Admin",
                "email": "ztadmin@corp.example.test",
                "password": "ZeroTrust@2026!",
            },
        )
        assert setup_res.status_code == 201
        token = setup_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        c.put(
            "/api/settings",
            headers=headers,
            json={
                "directory_mode": "sandbox",
                "dc_host": "dc1.corp.example.test",
                "ldap_port": 389,
                "ldaps_port": 636,
                "use_ldaps": True,
                "use_starttls": False,
                "verify_tls": False,
                "domain_name": "corp.example.test",
                "netbios_name": "CORP",
                "base_dn": "DC=corp,DC=example,DC=test",
                "bind_dn": "Administrator@corp.example.test",
                "timeout_seconds": 5,
            },
        )
        # Seed sandbox data
        assert c.get("/api/dashboard/summary", headers=headers).status_code == 200
        yield c, headers
    engine.dispose()


def test_identity_authentication_and_mfa_totp(zt_client):
    c, headers = zt_client

    # Verify AD employee authentication in sandbox mode (smalik = HR Manager, SandboxOnly!2026)
    ok_auth = c.post(
        "/api/zero-trust/identity/authenticate",
        headers=headers,
        json={"username": "smalik", "password": "SandboxOnly!2026"},
    )
    assert ok_auth.status_code == 200
    assert ok_auth.json()["authenticated"] is True

    # Setup TOTP MFA for smalik and verify raw secret is encrypted in SQLite
    mfa_setup = c.post("/api/zero-trust/mfa/setup", headers=headers, json={"username": "smalik"})
    assert mfa_setup.status_code == 200
    secret = mfa_setup.json()["secret_b32"]
    assert "otpauth://totp/" in mfa_setup.json()["otpauth_uri"]

    db = SessionLocal()
    try:
        rec = db.query(MFASetting).filter(MFASetting.username == "smalik").first()
        assert rec is not None
        assert rec.totp_secret_enc != secret
        assert decrypt_secret(rec.totp_secret_enc) == secret
    finally:
        db.close()

    code = generate_totp_code(secret)
    verify_res = c.post(
        "/api/zero-trust/mfa/verify",
        headers=headers,
        json={"username": "smalik", "code": code},
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["verified"] is True


def test_all_seven_zero_trust_scenarios(zt_client):
    c, headers = zt_client

    # Register & approve trusted HR device + IT device
    hr_dev_res = c.post(
        "/api/zero-trust/devices/register",
        headers=headers,
        json={
            "device_name": "HR-LAPTOP-01",
            "owner_username": "smalik",
            "department": "HR",
            "operating_system": "Windows 10 Pro",
            "auto_trust": False,
        },
    )
    assert hr_dev_res.status_code == 201
    hr_dev_id = hr_dev_res.json()["device"]["id"]
    hr_dev_uid = hr_dev_res.json()["device"]["device_uid"]
    assert hr_dev_res.json()["device"]["trust_status"] == "untrusted"

    # Scenario 3: Unregistered or pending-approval device requests access -> REQUIRE_ADMIN_APPROVAL or DENY
    s3_unreg = c.post(
        "/api/zero-trust/access/evaluate",
        headers=headers,
        json={"username": "smalik", "resource": "HR_PORTAL", "source_vlan": 20, "mfa_verified": True},
    )
    assert s3_unreg.status_code == 200
    assert s3_unreg.json()["decision"] in ("DENY", "REQUIRE_ADMIN_APPROVAL")

    # Approve HR device
    app_hr = c.post(f"/api/zero-trust/devices/{hr_dev_id}/approve", headers=headers)
    assert app_hr.status_code == 200
    assert app_hr.json()["device"]["trust_status"] == "trusted"

    # Scenario 1 (Pre-MFA -> REQUIRE_MFA, Post-MFA -> ALLOW): HR employee accesses HR resources
    s1_no_mfa = c.post(
        "/api/zero-trust/access/evaluate",
        headers=headers,
        json={"username": "smalik", "resource": "HR_PORTAL", "device_uid": hr_dev_uid, "source_vlan": 20, "mfa_verified": False},
    )
    assert s1_no_mfa.json()["decision"] == "REQUIRE_MFA"

    s1_ok = c.post(
        "/api/zero-trust/access/evaluate",
        headers=headers,
        json={"username": "smalik", "resource": "HR_PORTAL", "device_uid": hr_dev_uid, "source_vlan": 20, "mfa_verified": True},
    )
    assert s1_ok.json()["decision"] == "ALLOW"

    # Scenario 2: HR employee requests Finance resources -> DENY
    s2 = c.post(
        "/api/zero-trust/access/evaluate",
        headers=headers,
        json={"username": "smalik", "resource": "FINANCE_ERP", "device_uid": hr_dev_uid, "source_vlan": 20, "mfa_verified": True},
    )
    assert s2.json()["decision"] == "DENY"

    # Scenario 4: IT administrator accesses approved IT management resources from a trusted device -> ALLOW
    it_dev_res = c.post(
        "/api/zero-trust/devices/register",
        headers=headers,
        json={
            "device_name": "IT-ADMIN-WS01",
            "owner_username": "arahman",
            "department": "IT",
            "operating_system": "Windows 10 Pro",
            "auto_trust": True,
        },
    )
    it_dev_uid = it_dev_res.json()["device"]["device_uid"]
    s4 = c.post(
        "/api/zero-trust/access/evaluate",
        headers=headers,
        json={"username": "arahman", "resource": "IT_MGMT_CONSOLE", "device_uid": it_dev_uid, "source_vlan": 10, "mfa_verified": True},
    )
    assert s4.json()["decision"] == "ALLOW"

    # Scenario 5: User fails MFA verification -> DENY
    s5 = c.post(
        "/api/zero-trust/access/evaluate",
        headers=headers,
        json={
            "username": "arahman",
            "resource": "IT_MGMT_CONSOLE",
            "device_uid": it_dev_uid,
            "source_vlan": 10,
            "mfa_code": "000000",
            "simulate_mfa_failure": True,
        },
    )
    assert s5.json()["decision"] == "DENY"

    # Scenario 6: Administrator revokes device trust -> future protected requests denied
    rev = c.post(f"/api/zero-trust/devices/{hr_dev_id}/revoke", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["device"]["trust_status"] == "revoked"
    s6 = c.post(
        "/api/zero-trust/access/evaluate",
        headers=headers,
        json={"username": "smalik", "resource": "HR_PORTAL", "device_uid": hr_dev_uid, "source_vlan": 20, "mfa_verified": True},
    )
    assert s6.json()["decision"] == "DENY"

    # Scenario 7: Repeated unauthorized requests -> Security alert & audit log
    for _ in range(3):
        c.post(
            "/api/zero-trust/access/evaluate",
            headers=headers,
            json={"username": "smalik", "resource": "FINANCE_ERP", "device_uid": hr_dev_uid, "source_vlan": 20, "mfa_verified": True},
        )
    alerts = c.get("/api/zero-trust/security-alerts", headers=headers).json()["items"]
    assert any(a["alert_type"] == "REPEATED_UNAUTHORIZED_ACCESS" for a in alerts)

    logs = c.get("/api/zero-trust/access-logs", headers=headers).json()["items"]
    assert len(logs) >= 7


def test_policy_crud_and_dashboard_endpoints(zt_client):
    c, headers = zt_client
    pol_create = c.post(
        "/api/zero-trust/policies",
        headers=headers,
        json={
            "name": "Lab-Audit-View",
            "description": "Allow IT read access to audit views",
            "resource": "AUDIT_CONSOLE",
            "department_scope": "IT",
            "allowed_roles": ["IT"],
            "allowed_groups": ["IT-Admins"],
            "allowed_vlans": [10],
            "require_trusted_device": True,
            "require_mfa": True,
            "effect": "ALLOW",
            "priority": 60,
        },
    )
    assert pol_create.status_code == 201
    pol_id = pol_create.json()["policy"]["id"]

    pol_upd = c.put(
        f"/api/zero-trust/policies/{pol_id}",
        headers=headers,
        json={"priority": 55, "is_active": False},
    )
    assert pol_upd.status_code == 200
    assert pol_upd.json()["policy"]["priority"] == 55
    assert pol_upd.json()["policy"]["is_active"] is False

    dash = c.get("/api/zero-trust/dashboard", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["metrics"]["total_access_requests"] >= 7

    net = c.get("/api/zero-trust/network-security", headers=headers)
    assert net.status_code == 200
    assert len(net.json()["vlans"]) == 4
