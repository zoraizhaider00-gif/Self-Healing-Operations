"""Automated API and service tests for NEXUS AD MANAGER."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Point tests to an isolated temporary data directory before importing app modules
TEST_DATA_DIR = Path(__file__).resolve().parent / ".tmp_test_data"
os.environ["NEXUS_DATA_DIR"] = str(TEST_DATA_DIR)
os.environ["NEXUS_DB_PATH"] = str(TEST_DATA_DIR / "test_nexus.db")

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ad_client import (  # noqa: E402
    _days_to_filetime_interval,
    _filetime_interval_to_days,
    _filetime_interval_to_minutes,
    _minutes_to_filetime_interval,
)


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    engine.dispose()


def test_filetime_helpers():
    ft_days = _days_to_filetime_interval(90)
    assert _filetime_interval_to_days(ft_days) == 90
    ft_mins = _minutes_to_filetime_interval(30)
    assert _filetime_interval_to_minutes(ft_mins) == 30


def test_health_and_first_time_setup_flow(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    # Initially uninitialized
    status_res = client.get("/api/auth/setup-status")
    assert status_res.status_code == 200
    assert status_res.json()["initialized"] is False

    # Cannot access protected endpoints without auth
    assert client.get("/api/dashboard/summary").status_code == 401

    # Weak password rejected
    weak_res = client.post(
        "/api/auth/setup",
        json={
            "username": "nexusadmin",
            "full_name": "Root Administrator",
            "email": "admin@corp.example.test",
            "password": "weak",
        },
    )
    assert weak_res.status_code in (400, 422)

    # Strong password succeeds
    setup_res = client.post(
        "/api/auth/setup",
        json={
            "username": "nexusadmin",
            "full_name": "Root Administrator",
            "email": "admin@corp.example.test",
            "password": "Nexus@Admin2026!",
        },
    )
    assert setup_res.status_code == 201
    token = setup_res.json()["access_token"]
    assert token

    # Second setup attempt blocked
    dup_res = client.post(
        "/api/auth/setup",
        json={
            "username": "other",
            "full_name": "Other",
            "email": "other@corp.example.test",
            "password": "Nexus@Admin2026!",
        },
    )
    assert dup_res.status_code == 409

    # Logout revokes token
    headers = {"Authorization": f"Bearer {token}"}
    logout_res = client.post("/api/auth/logout", headers=headers)
    assert logout_res.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_live_mode_never_fabricates_stats_when_ad_offline(client: TestClient):
    login_res = client.post(
        "/api/auth/login",
        json={"username": "nexusadmin", "password": "Nexus@Admin2026!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Default mode is live; with no DC password/server reachable, dashboard must report connected=False and stats=None
    dash = client.get("/api/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    body = dash.json()
    assert body["directory_mode"] == "live"
    assert body["connected"] is False
    assert body["stats"] is None
    assert body["error"]


def test_sandbox_mode_full_crud_and_audit(client: TestClient):
    login_res = client.post(
        "/api/auth/login",
        json={"username": "nexusadmin", "password": "Nexus@Admin2026!"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Switch explicitly to sandbox mode
    upd = client.put(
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
    assert upd.status_code == 200

    dash = client.get("/api/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["connected"] is True
    assert dash.json()["directory_mode"] == "sandbox"
    assert dash.json()["stats"]["total_users"] >= 7

    # Create department & OU
    dept_res = client.post(
        "/api/departments",
        headers=headers,
        json={
            "name": "Engineering",
            "code": "ENG-05",
            "manager": "T. Hussain",
            "description": "Software Engineering",
            "vlan_id": 40,
            "subnet": "192.168.40.0/24",
            "create_ad_ou": True,
        },
    )
    assert dept_res.status_code == 201

    # Create user
    user_res = client.post(
        "/api/users",
        headers=headers,
        json={
            "first_name": "Omar",
            "last_name": "Farhan",
            "employee_id": "EMP-5001",
            "username": "ofarhan",
            "email": "ofarhan@corp.example.test",
            "department": "Engineering",
            "job_title": "Systems Engineer",
            "password": "User@Pass2026!",
            "enabled": True,
        },
    )
    assert user_res.status_code == 201
    assert user_res.json()["user"]["username"] == "ofarhan"

    # Disable, enable, reset password
    assert client.post("/api/users/ofarhan/disable", headers=headers).json()["user"]["enabled"] is False
    assert client.post("/api/users/ofarhan/enable", headers=headers).json()["user"]["enabled"] is True
    assert (
        client.post(
            "/api/users/ofarhan/reset-password",
            headers=headers,
            json={"new_password": "NewUser@2026!", "must_change_password": True},
        ).status_code
        == 200
    )

    # Create group & manage membership
    grp_res = client.post(
        "/api/groups",
        headers=headers,
        json={"name": "Eng-Devs", "description": "Engineering developers", "scope": "Global", "group_type": "Security"},
    )
    assert grp_res.status_code == 201
    add_m = client.post("/api/groups/Eng-Devs/members", headers=headers, json={"username": "ofarhan"})
    assert add_m.status_code == 200
    assert add_m.json()["group"]["member_count"] == 1
    rem_m = client.delete("/api/groups/Eng-Devs/members/ofarhan", headers=headers)
    assert rem_m.status_code == 200
    assert rem_m.json()["group"]["member_count"] == 0

    # Computers
    comp_res = client.post(
        "/api/computers",
        headers=headers,
        json={"name": "ENG-WS01", "os_name": "Windows 10 Pro", "os_version": "10.0", "department": "Engineering"},
    )
    assert comp_res.status_code == 201
    assert client.post("/api/computers/ENG-WS01/disable", headers=headers).status_code == 200
    assert client.post("/api/computers/ENG-WS01/enable", headers=headers).status_code == 200

    # Password policy & GPOs
    pol = client.get("/api/security/password-policy", headers=headers)
    assert pol.status_code == 200
    gpos = client.get("/api/security/gpos", headers=headers)
    assert gpos.status_code == 200
    assert len(gpos.json()["items"]) >= 1

    # Cisco lab blueprint
    cisco = client.get("/api/network/cisco-lab", headers=headers)
    assert cisco.status_code == 200
    assert len(cisco.json()["vlans"]) == 4

    # Activity logs & CSV export
    logs = client.get("/api/logs", headers=headers)
    assert logs.status_code == 200
    assert logs.json()["total"] >= 5
    csv_res = client.get("/api/logs/export", headers=headers)
    assert csv_res.status_code == 200
    assert "USER_CREATED" in csv_res.text
