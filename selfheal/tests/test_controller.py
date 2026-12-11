"""Unit tests for the self-healing controller decision logic.

A fake Kubernetes client and a manual clock make every rule deterministic,
so detection -> action -> verification -> escalation can be asserted without
a cluster.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from selfheal.controller import Config, Controller  # noqa: E402
from selfheal.k8s import K8sError, KubeClient  # noqa: E402


class Clock:
    def __init__(self) -> None:
        self.t = 1_000_000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, s: float) -> None:
        self.t += s


class FakeKube(KubeClient):
    def __init__(self) -> None:
        self.deployments: dict[str, dict] = {}
        self.pods: list[dict] = []
        self.calls: list[tuple] = []
        self.fail = False

    def add_deployment(self, name: str, replicas: int, ready: int, min_r: int = 2, promoted: int = 0) -> None:
        ann = {"selfheal.nexus/min-replicas": str(min_r)}
        if promoted:
            ann["selfheal.nexus/promoted-replicas"] = str(promoted)
        self.deployments[name] = {
            "metadata": {"name": name, "annotations": ann},
            "spec": {"replicas": replicas},
            "status": {"readyReplicas": ready},
        }

    def list_deployments(self, namespace, label_selector):
        return list(self.deployments.values())

    def list_pods(self, namespace, label_selector):
        return self.pods

    def scale_deployment(self, namespace, name, replicas):
        if self.fail:
            raise K8sError("boom")
        self.calls.append(("scale", name, replicas))
        self.deployments[name]["spec"]["replicas"] = replicas

    def restart_deployment(self, namespace, name):
        if self.fail:
            raise K8sError("boom")
        self.calls.append(("restart", name))

    def delete_pod(self, namespace, name):
        if self.fail:
            raise K8sError("boom")
        self.calls.append(("delete", name))
        self.pods = [p for p in self.pods if p["metadata"]["name"] != name]


class FakeProber:
    def __init__(self) -> None:
        self.results: dict[str, bool] = {}

    def check(self, url):
        ok = self.results.get(url, True)
        return ok, "HTTP 200" if ok else "ConnectError", 5.0


def pod(name: str, owner_rs: str, ready: bool = True, waiting: str = "", restarts: int = 0) -> dict:
    state = {"waiting": {"reason": waiting}} if waiting else {"running": {}}
    return {
        "metadata": {"name": name, "ownerReferences": [{"kind": "ReplicaSet", "name": owner_rs}]},
        "status": {"phase": "Running", "containerStatuses": [
            {"name": "app", "ready": ready, "restartCount": restarts, "state": state}]},
    }


@pytest.fixture
def env():
    clock = Clock()
    kube = FakeKube()
    prober = FakeProber()
    reported: list = []
    cfg = Config(cooldown_seconds=60, max_actions_per_hour=3, verify_timeout_seconds=30,
                 endpoint_fail_threshold=3, notready_grace_seconds=60, degraded_grace_seconds=120)
    ctrl = Controller(cfg, kube, prober=prober, clock=clock, reporter=lambda b: reported.extend(b) or True)
    return ctrl, kube, prober, clock, reported


def kinds(reported, condition=None):
    return [(e["kind"], e["status"]) for e in reported if condition is None or e["condition"] == condition]


def test_healthy_cluster_produces_no_events(env):
    ctrl, kube, _, _, reported = env
    kube.add_deployment("nexus-backend", 2, 2)
    ctrl.run_once()
    assert reported == []
    assert kube.calls == []


def test_replica_reduction_is_scaled_back_and_verified(env):
    ctrl, kube, _, clock, reported = env
    kube.add_deployment("nexus-backend", 0, 0, min_r=2)
    ctrl.run_once()
    assert ("scale", "nexus-backend", 2) in kube.calls
    assert kinds(reported, "replica_reduction") == [("detection", "detected"), ("action", "succeeded")]
    kube.deployments["nexus-backend"]["status"]["readyReplicas"] = 2
    clock.advance(10)
    ctrl.run_once()
    assert kinds(reported, "replica_reduction")[-1] == ("verification", "succeeded")
    assert not ctrl.incidents


def test_pod_deletion_is_observed_as_native_recovery(env):
    ctrl, kube, _, clock, reported = env
    kube.add_deployment("nexus-backend", 2, 1)
    ctrl.run_once()
    assert kube.calls == []  # Kubernetes handles it; controller only observes
    assert kinds(reported, "replicas_degraded") == [("detection", "detected")]
    kube.deployments["nexus-backend"]["status"]["readyReplicas"] = 2
    clock.advance(15)
    ctrl.run_once()
    last = [e for e in reported if e["condition"] == "replicas_degraded"][-1]
    assert last["kind"] == "verification" and "Kubernetes-native" in last["message"]


def test_degraded_too_long_triggers_rollout_restart(env):
    ctrl, kube, _, clock, _ = env
    kube.add_deployment("nexus-backend", 2, 1)
    ctrl.run_once()
    clock.advance(130)
    ctrl.run_once()
    assert ("restart", "nexus-backend") in kube.calls


def test_crashloop_pod_deleted(env):
    ctrl, kube, _, _, reported = env
    kube.add_deployment("nexus-backend", 2, 2)
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc", ready=False, waiting="CrashLoopBackOff", restarts=6)]
    ctrl.run_once()
    assert ("delete", "nexus-backend-abc-1") in kube.calls
    assert ("action", "succeeded") in kinds(reported, "crashloop")


def test_not_ready_pod_deleted_only_after_grace(env):
    ctrl, kube, _, clock, _ = env
    kube.add_deployment("nexus-backend", 2, 2)
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc", ready=False)]
    ctrl.run_once()
    assert kube.calls == []
    clock.advance(61)
    ctrl.run_once()
    assert ("delete", "nexus-backend-abc-1") in kube.calls


def test_endpoint_failure_threshold_then_restart(env):
    ctrl, kube, prober, clock, reported = env
    ctrl.cfg.endpoints = {"nexus-backend": "http://backend/ready"}
    kube.add_deployment("nexus-backend", 2, 2)
    ctrl.run_once()  # endpoint healthy once (warm)
    prober.results["http://backend/ready"] = False
    for _ in range(2):
        ctrl.run_once()
        clock.advance(10)
    assert kube.calls == []
    ctrl.run_once()
    assert ("restart", "nexus-backend") in kube.calls
    prober.results["http://backend/ready"] = True
    clock.advance(10)
    ctrl.run_once()
    assert kinds(reported, "endpoint_unhealthy")[-1] == ("verification", "succeeded")


def test_budget_exhaustion_escalates_and_stops_acting(env):
    ctrl, kube, prober, clock, reported = env
    ctrl.cfg.endpoints = {"nexus-backend": "http://backend/ready"}
    kube.add_deployment("nexus-backend", 2, 2)
    ctrl.run_once()  # endpoint healthy once (warm)
    prober.results["http://backend/ready"] = False
    for _ in range(40):
        ctrl.run_once()
        clock.advance(31)
    restarts = [c for c in kube.calls if c[0] == "restart"]
    assert len(restarts) == 3  # max_actions_per_hour
    assert ("escalation", "skipped") in kinds(reported, "endpoint_unhealthy")
    assert ("verification", "failed") in kinds(reported, "endpoint_unhealthy")


def test_cooldown_prevents_back_to_back_actions(env):
    ctrl, kube, _, clock, _ = env
    ctrl.cfg.verify_timeout_seconds = 0
    kube.add_deployment("nexus-backend", 0, 0)
    ctrl.run_once()
    kube.deployments["nexus-backend"]["spec"]["replicas"] = 0  # someone scales down again
    clock.advance(5)
    ctrl.run_once()
    assert len([c for c in kube.calls if c[0] == "scale"]) == 1


def test_failed_action_is_recorded(env):
    ctrl, kube, _, _, reported = env
    kube.add_deployment("nexus-backend", 0, 0)
    kube.fail = True
    ctrl.run_once()
    assert ("action", "failed") in kinds(reported, "replica_reduction")


def test_dry_run_never_calls_api(env):
    ctrl, kube, _, _, reported = env
    ctrl.cfg.dry_run = True
    kube.add_deployment("nexus-backend", 0, 0)
    ctrl.run_once()
    assert kube.calls == []
    assert ("action", "skipped") in kinds(reported, "replica_reduction")


def test_standby_promotes_when_primary_down_and_demotes_on_recovery(env):
    ctrl, kube, prober, clock, reported = env
    ctrl.cfg.role = "standby"
    ctrl.cfg.peer_url = "http://site-a"
    ctrl.cfg.peer_name = "site-a"
    ctrl.cfg.cooldown_seconds = 0
    ctrl.guard.cooldown = 0
    kube.add_deployment("nexus-backend", 1, 1, min_r=1, promoted=2)
    prober.results["http://site-a/api/health"] = False
    for _ in range(3):
        ctrl.run_once()
        clock.advance(10)
    assert ctrl.promoted is True
    assert ("scale", "nexus-backend", 2) in kube.calls
    kube.deployments["nexus-backend"]["status"]["readyReplicas"] = 2
    prober.results["http://site-a/api/health"] = True
    for _ in range(3):
        ctrl.run_once()
        clock.advance(10)
    assert ctrl.promoted is False
    assert ("scale", "nexus-backend", 1) in kube.calls
    assert ("verification", "succeeded") in kinds(reported, "peer_site_unreachable")


def test_primary_records_peer_loss_without_acting(env):
    ctrl, kube, prober, clock, reported = env
    ctrl.cfg.peer_url = "http://site-b"
    kube.add_deployment("nexus-backend", 2, 2)
    prober.results["http://site-b/api/health"] = False
    for _ in range(3):
        ctrl.run_once()
        clock.advance(10)
    assert kube.calls == []
    assert kinds(reported, "peer_site_unreachable") == [("detection", "detected")]


def test_events_buffered_when_backend_unreachable():
    clock = Clock()
    kube = FakeKube()
    kube.add_deployment("nexus-backend", 0, 0)
    state = {"up": False, "got": []}

    def reporter(batch):
        if state["up"]:
            state["got"].extend(batch)
        return state["up"]

    ctrl = Controller(Config(), kube, prober=FakeProber(), clock=clock, reporter=reporter)
    ctrl.run_once()
    assert len(ctrl.outbox) == 2
    state["up"] = True
    ctrl.run_once()
    assert len(ctrl.outbox) == 0 and len(state["got"]) >= 2


def test_metrics_render(env):
    ctrl, kube, _, _, _ = env
    kube.add_deployment("nexus-backend", 0, 0)
    ctrl.run_once()
    text = ctrl.metrics.render("site-a")
    assert 'selfheal_detections_total{site="site-a",condition="replica_reduction"} 1' in text
    assert "selfheal_deployment_ready_replicas" in text


def test_fast_pod_replacement_between_loops_is_recorded(env):
    ctrl, kube, _, clock, reported = env
    kube.add_deployment("nexus-backend", 2, 2)
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc"), pod("nexus-backend-abc-2", "nexus-backend-abc")]
    ctrl.run_once()
    # pod deleted and replaced (and Ready) before the next loop
    kube.pods = [pod("nexus-backend-abc-2", "nexus-backend-abc"), pod("nexus-backend-abc-3", "nexus-backend-abc")]
    clock.advance(10)
    ctrl.run_once()
    assert kinds(reported, "pod_replaced") == [("detection", "detected"), ("verification", "succeeded")]
    assert kube.calls == []


def test_rollout_and_scale_down_are_not_pod_failures(env):
    ctrl, kube, _, clock, reported = env
    kube.add_deployment("nexus-backend", 2, 2)
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc"), pod("nexus-backend-abc-2", "nexus-backend-abc")]
    ctrl.run_once()
    kube.pods = [pod("nexus-backend-def-1", "nexus-backend-def"), pod("nexus-backend-def-2", "nexus-backend-def")]
    clock.advance(10)
    ctrl.run_once()
    kube.pods = [pod("nexus-backend-def-1", "nexus-backend-def")]
    clock.advance(10)
    ctrl.run_once()
    assert kinds(reported, "pod_replaced") == []


def test_container_restart_recorded_and_verified_when_ready(env):
    ctrl, kube, _, clock, reported = env
    kube.add_deployment("nexus-backend", 2, 2)
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc", restarts=0)]
    ctrl.run_once()
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc", ready=False, restarts=1)]
    clock.advance(10)
    ctrl.run_once()
    assert kinds(reported, "container_restart") == [("detection", "detected")]
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc", ready=True, restarts=1)]
    clock.advance(10)
    ctrl.run_once()
    assert kinds(reported, "container_restart")[-1] == ("verification", "succeeded")


def test_controller_deleted_pod_not_reported_as_failure(env):
    ctrl, kube, _, clock, reported = env
    kube.add_deployment("nexus-backend", 2, 2)
    kube.pods = [pod("nexus-backend-abc-1", "nexus-backend-abc", ready=False, waiting="CrashLoopBackOff", restarts=6)]
    ctrl.run_once()
    assert ("delete", "nexus-backend-abc-1") in kube.calls
    kube.pods = [pod("nexus-backend-abc-2", "nexus-backend-abc")]
    clock.advance(10)
    ctrl.run_once()
    assert kinds(reported, "pod_replaced") == []


def test_cold_start_endpoint_failures_do_not_restart(env):
    ctrl, kube, prober, clock, _ = env
    ctrl.cfg.endpoints = {"nexus-backend": "http://backend/ready"}
    kube.add_deployment("nexus-backend", 2, 2)
    prober.results["http://backend/ready"] = False
    for _ in range(5):  # threshold 3, but never healthy yet -> 12 needed
        ctrl.run_once()
        clock.advance(10)
    assert kube.calls == []
