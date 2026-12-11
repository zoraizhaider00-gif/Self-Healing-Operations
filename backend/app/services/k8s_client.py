"""Minimal read-only Kubernetes API client for the dashboard backend.

Uses the in-cluster ServiceAccount token (mounted by Kubernetes) and the
API server address from the standard KUBERNETES_SERVICE_* variables. The
backend's ServiceAccount is bound to a read-only Role/ClusterRole, so this
client only issues GET requests.

When the backend is not running inside Kubernetes (local development,
unit tests) ``available`` is False and callers must report the platform
data as unavailable instead of inventing values.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import httpx

SA_DIR = Path(os.getenv("NEXUS_K8S_SA_DIR", "/var/run/secrets/kubernetes.io/serviceaccount"))


class KubernetesUnavailable(RuntimeError):
    pass


class K8sReadClient:
    def __init__(self, timeout: float = 3.0) -> None:
        host = os.getenv("KUBERNETES_SERVICE_HOST", "")
        port = os.getenv("KUBERNETES_SERVICE_PORT", "443")
        token_file = SA_DIR / "token"
        ca_file = SA_DIR / "ca.crt"
        self.available = bool(host) and token_file.exists()
        self.reason = "" if self.available else "Not running inside a Kubernetes cluster (no ServiceAccount token)."
        self._base = f"https://{host}:{port}" if host else ""
        self._token_file = token_file
        self._verify: Any = str(ca_file) if ca_file.exists() else True
        self._timeout = timeout

    def get(self, path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        if not self.available:
            raise KubernetesUnavailable(self.reason)
        token = self._token_file.read_text(encoding="utf-8").strip()
        try:
            r = httpx.get(
                self._base + path,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
                verify=self._verify,
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise KubernetesUnavailable(f"Kubernetes API unreachable: {exc}") from exc
        if r.status_code == 403:
            raise KubernetesUnavailable(f"RBAC denied GET {path}")
        r.raise_for_status()
        return r.json()
