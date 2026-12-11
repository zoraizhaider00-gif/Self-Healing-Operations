"""Tests for the Self-Healing Operations platform API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.db.database import Base, engine
from app.main import app
from app.services import platform_service as ps

ADMIN = {"username": "platformadmin", "password": "Platform@Test2026!"}


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    engine.dispose()


@pytest.fixture(scope="module")
def auth(client: TestClient):
    r = client.post(
        "/api/auth/setup",
        json={**ADMIN, "full_name": "Platform Admin", "email": "platform@corp.example.test"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(autouse=True)
def tokens(monkeypatch):
    monkeypatch.setattr(config, "CONTROLLER_TOKEN", "ctrl-test-token")
    monkeypatch.setattr(config, "SITE_TOKEN", "site-test-token")
    monkeypatch.setattr(config, "SITE_NAME", "site-a")
    yield
    with ps.RUNTIME.lock:
        ps.RUNTIME.forced_unhealthy = False


def test_probes_healthy(client):
    assert client.get("/api/health/live").status_code == 200
    r = client.get("/api/health/ready")
    assert r.status_code == 200
    assert r.json()["database"] == "ok"


def test_overview_requires_auth_and_reports_unavailable_outside_cluster(client, auth):
    assert client.get("/api/platform/overview").status_code == 401
    r = client.get("/api/platform/overview", headers=auth)
    assert r.status_code == 200
    body = r.json()
    # No fabricated cluster data when not running in Kubernetes
    assert body["local_site"]["cluster"]["available"] is False
    assert body["local_site"]["cluster"]["reason"]
    assert body["peer_site"]["reachable"] is False
    assert body["alerts"]["available"] is False


def test_event_ingestion_requires_controller_token(client, auth):
    event = {
        "site": "site-a", "kind": "detection", "condition": "replica_reduction",
        "target": "deployment/nexus-backend", "status": "detected", "message": "test",
    }
    assert client.post("/api/platform/events", json={"events": [event]}).status_code == 401
    assert client.post("/api/platform/events", json={"events": [event]},
                       headers={"X-Nexus-Controller-Token": "wrong"}).status_code == 401
    r = client.post("/api/platform/events", json={"events": [event]},
                    headers={"X-Nexus-Controller-Token": "ctrl-test-token"})
    assert r.status_code == 201
    items = client.get("/api/platform/events", headers=auth).json()["items"]
    assert items[0]["condition"] == "replica_reduction"


def test_event_validation_rejects_bad_input(client):
    bad = {"site": "site a; drop", "kind": "nonsense", "condition": "", "target": "x", "status": "detected"}
    r = client.post("/api/platform/events", json={"events": [bad]},
                    headers={"X-Nexus-Controller-Token": "ctrl-test-token"})
    assert r.status_code == 422


def test_controller_token_unset_refuses(client, monkeypatch):
    monkeypatch.setattr(config, "CONTROLLER_TOKEN", "")
    r = client.post("/api/platform/events", json={"events": []}, headers={"X-Nexus-Controller-Token": ""})
    assert r.status_code == 503


def test_site_summary_requires_site_token(client):
    assert client.get("/api/platform/site-summary").status_code == 401
    r = client.get("/api/platform/site-summary", headers={"X-Nexus-Site-Token": "site-test-token"})
    assert r.status_code == 200
    assert r.json()["name"] == "site-a"


def test_alertmanager_webhook(client, auth):
    payload = {"alerts": [{"status": "firing", "labels": {"alertname": "NexusPeerSiteDown", "severity": "critical",
                                                          "site": "site-b"},
                           "annotations": {"summary": "peer down"}, "startsAt": "2026-12-10T00:00:00Z",
                           "fingerprint": "abc"}]}
    assert client.post("/api/platform/alerts/webhook", json=payload).status_code == 401
    r = client.post("/api/platform/alerts/webhook", json=payload, headers={"Authorization": "Bearer site-test-token"})
    assert r.status_code == 200 and r.json()["stored"] == 1
    overview = client.get("/api/platform/overview", headers=auth).json()
    assert overview["alert_history"][0]["alertname"] == "NexusPeerSiteDown"


def test_chaos_disabled_by_default(client, auth, monkeypatch):
    monkeypatch.setattr(config, "CHAOS_ENABLED", False)
    assert client.post("/api/platform/chaos/fail-health", headers=auth).status_code == 403


def test_chaos_fail_health_breaks_probes_and_recover_restores(client, auth, monkeypatch):
    monkeypatch.setattr(config, "CHAOS_ENABLED", True)
    assert client.post("/api/platform/chaos/fail-health").status_code == 401
    assert client.post("/api/platform/chaos/fail-health", headers=auth).status_code == 200
    assert client.get("/api/health/live").status_code == 503
    assert client.get("/api/health/ready").status_code == 503
    assert "nexus_backend_up{" in client.get("/metrics").text
    assert client.post("/api/platform/chaos/recover", headers=auth).status_code == 200
    assert client.get("/api/health/live").status_code == 200
    assert client.post("/api/platform/chaos/unknown", headers=auth).status_code == 422


def test_metrics_endpoints(client):
    text = client.get("/metrics").text
    assert "nexus_backend_up" in text and "nexus_healing_events_recorded" in text
    assert client.get("/api/platform/metrics").status_code == 401
    assert client.get("/api/platform/metrics", headers={"Authorization": "Bearer site-test-token"}).status_code == 200


def test_site_status_evaluation():
    healthy_cluster = {
        "available": True,
        "totals": {"nodes": 1, "nodes_ready": 1},
        "deployments": [{"managed": True, "ready": 2, "desired": 2, "healthy": True}],
    }
    app_ok = {"status": "healthy"}
    assert ps.evaluate_site_status(healthy_cluster, {"available": True}, app_ok) == "healthy"
    degraded = {**healthy_cluster, "deployments": [{"managed": True, "ready": 1, "desired": 2, "healthy": False}]}
    assert ps.evaluate_site_status(degraded, {"available": True}, app_ok) == "degraded"
    down = {**healthy_cluster, "deployments": [{"managed": True, "ready": 0, "desired": 2, "healthy": False}]}
    assert ps.evaluate_site_status(down, {"available": True}, app_ok) == "critical"
    assert ps.evaluate_site_status({"available": False}, {}, app_ok) == "unknown"
    assert ps.overall_status("healthy", {"configured": True, "reachable": False}, 0) == "degraded"
    assert ps.overall_status("healthy", {"configured": True, "reachable": True, "status": "healthy"}, 0) == "healthy"
