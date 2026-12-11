"""Tiny Kubernetes REST client used by the self-healing controller.

Only the verbs granted by deploy/k8s/base/controller-rbac.yaml are used:
get/list deployments & pods, patch deployments (scale + restart annotation),
delete pods. No cluster-wide write permissions are required.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx

SA_DIR = Path(os.getenv("SELFHEAL_SA_DIR", "/var/run/secrets/kubernetes.io/serviceaccount"))


class K8sError(RuntimeError):
    pass


class KubeClient:
    """Interface the controller depends on (also implemented by test fakes)."""

    def list_deployments(self, namespace: str, label_selector: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def list_pods(self, namespace: str, label_selector: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def scale_deployment(self, namespace: str, name: str, replicas: int) -> None:
        raise NotImplementedError

    def restart_deployment(self, namespace: str, name: str) -> None:
        raise NotImplementedError

    def delete_pod(self, namespace: str, name: str) -> None:
        raise NotImplementedError


class InClusterKubeClient(KubeClient):
    def __init__(self, timeout: float = 5.0) -> None:
        host = os.getenv("KUBERNETES_SERVICE_HOST")
        port = os.getenv("KUBERNETES_SERVICE_PORT", "443")
        if not host or not (SA_DIR / "token").exists():
            raise K8sError("Not running in-cluster: ServiceAccount token or KUBERNETES_SERVICE_HOST missing")
        self.base = f"https://{host}:{port}"
        ca = SA_DIR / "ca.crt"
        self.client = httpx.Client(verify=str(ca) if ca.exists() else True, timeout=timeout)

    def _headers(self, content_type: Optional[str] = None) -> dict[str, str]:
        token = (SA_DIR / "token").read_text(encoding="utf-8").strip()
        h = {"Authorization": f"Bearer {token}"}
        if content_type:
            h["Content-Type"] = content_type
        return h

    def _request(self, method: str, path: str, **kw: Any) -> dict[str, Any]:
        try:
            r = self.client.request(method, self.base + path, **kw)
        except httpx.HTTPError as exc:
            raise K8sError(f"{method} {path}: {exc}") from exc
        if r.status_code >= 400:
            raise K8sError(f"{method} {path}: HTTP {r.status_code} {r.text[:200]}")
        return r.json() if r.content else {}

    def list_deployments(self, namespace: str, label_selector: str) -> list[dict[str, Any]]:
        return self._request(
            "GET", f"/apis/apps/v1/namespaces/{namespace}/deployments",
            params={"labelSelector": label_selector}, headers=self._headers(),
        ).get("items", [])

    def list_pods(self, namespace: str, label_selector: str) -> list[dict[str, Any]]:
        return self._request(
            "GET", f"/api/v1/namespaces/{namespace}/pods",
            params={"labelSelector": label_selector}, headers=self._headers(),
        ).get("items", [])

    def scale_deployment(self, namespace: str, name: str, replicas: int) -> None:
        self._request(
            "PATCH", f"/apis/apps/v1/namespaces/{namespace}/deployments/{name}/scale",
            json={"spec": {"replicas": int(replicas)}},
            headers=self._headers("application/merge-patch+json"),
        )

    def restart_deployment(self, namespace: str, name: str) -> None:
        # Same mechanism as `kubectl rollout restart`: bump a pod-template
        # annotation so the Deployment performs a rolling replacement.
        now = datetime.now(timezone.utc).isoformat()
        patch = {"spec": {"template": {"metadata": {"annotations": {"selfheal.nexus/restartedAt": now}}}}}
        self._request(
            "PATCH", f"/apis/apps/v1/namespaces/{namespace}/deployments/{name}",
            json=patch, headers=self._headers("application/strategic-merge-patch+json"),
        )

    def delete_pod(self, namespace: str, name: str) -> None:
        self._request("DELETE", f"/api/v1/namespaces/{namespace}/pods/{name}", headers=self._headers())
