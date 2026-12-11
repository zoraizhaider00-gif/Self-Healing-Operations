"""Core configuration and key management for NEXUS AD MANAGER."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from cryptography.fernet import Fernet


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("NEXUS_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.getenv("NEXUS_DB_PATH", str(DATA_DIR / "nexus_ad.db")))
DATABASE_URL = f"sqlite:///{DB_PATH.as_posix()}"

SESSION_EXPIRE_MINUTES = int(os.getenv("NEXUS_SESSION_EXPIRE_MINUTES", "120"))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "NEXUS_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]


def _load_or_create_secret(filename: str, generator) -> str:
    path = DATA_DIR / filename
    if path.exists():
        content = path.read_text(encoding="utf-8").strip()
        if content:
            return content
    value = generator()
    path.write_text(value, encoding="utf-8")
    return value


def get_jwt_secret() -> str:
    env_val = os.getenv("NEXUS_JWT_SECRET", "").strip()
    if env_val:
        return env_val
    return _load_or_create_secret(".jwt.key", lambda: secrets.token_urlsafe(48))


def get_fernet() -> Fernet:
    env_val = os.getenv("NEXUS_FERNET_KEY", "").strip()
    key = env_val or _load_or_create_secret(".fernet.key", lambda: Fernet.generate_key().decode("ascii"))
    return Fernet(key.encode("ascii"))


# ---------------------------------------------------------------------------
# Self-Healing Operations / multi-site platform settings
# All values come from environment variables (Kubernetes ConfigMap/Secret).
# Nothing here is a credential default: tokens are empty unless provided,
# and endpoints that need them refuse requests while they are empty.
# ---------------------------------------------------------------------------
SITE_NAME = os.getenv("NEXUS_SITE_NAME", "local")
SITE_ROLE = os.getenv("NEXUS_SITE_ROLE", "standalone")  # primary | standby | standalone
SITE_REGION = os.getenv("NEXUS_SITE_REGION", "dev-workstation")
PEER_SITE_NAME = os.getenv("NEXUS_PEER_SITE_NAME", "")
PEER_SITE_URL = os.getenv("NEXUS_PEER_SITE_URL", "").rstrip("/")
K8S_NAMESPACE = os.getenv("NEXUS_K8S_NAMESPACE", os.getenv("POD_NAMESPACE", "nexus"))
POD_NAME = os.getenv("POD_NAME", os.getenv("HOSTNAME", "local"))
PROMETHEUS_URL = os.getenv("NEXUS_PROMETHEUS_URL", "").rstrip("/")
GRAFANA_URL = os.getenv("NEXUS_GRAFANA_URL", "")
CONTROLLER_URL = os.getenv("NEXUS_CONTROLLER_URL", "").rstrip("/")
CONTROLLER_TOKEN = os.getenv("NEXUS_CONTROLLER_TOKEN", "").strip()
SITE_TOKEN = os.getenv("NEXUS_SITE_TOKEN", "").strip()
CHAOS_ENABLED = os.getenv("NEXUS_CHAOS_ENABLED", "false").lower() in {"1", "true", "yes"}
PLATFORM_HTTP_TIMEOUT = float(os.getenv("NEXUS_PLATFORM_HTTP_TIMEOUT", "2.5"))
