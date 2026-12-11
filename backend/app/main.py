"""FastAPI Entrypoint for NEXUS AD MANAGER."""

from __future__ import annotations

try:
    import fcntl  # POSIX (containers / Linux)
except ImportError:  # pragma: no cover - Windows development host
    fcntl = None  # type: ignore[assignment]
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import CHAOS_ENABLED, CORS_ORIGINS, DATA_DIR, SITE_NAME, SITE_ROLE
from app.db.database import Base, SessionLocal, engine
from app import models as _zt_models  # noqa: F401 - register Zero Trust SQLAlchemy tables
from app.routers import (
    auth,
    computers,
    dashboard,
    departments,
    devices,
    groups,
    logs,
    mfa,
    network,
    platform,
    security,
    security_alerts,
    settings,
    users,
    zero_trust,
)
from app.services.directory_service import get_or_create_ad_config
from app.services.platform_service import RUNTIME
from app.services.policy_service import ensure_default_policies


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if CHAOS_ENABLED and os.getenv("NEXUS_SIMULATE_STARTUP_FAILURE", "").lower() == "true":
        # Demo of a bad release (scripts/chaos/bad-release.sh): the container
        # exits on start, Kubernetes reports CrashLoopBackOff and the
        # self-healing controller's action budget/escalation logic is exercised.
        raise RuntimeError("Simulated startup failure (NEXUS_SIMULATE_STARTUP_FAILURE=true)")
    # Replicas share the same data volume: serialize schema creation and
    # default seeding with an exclusive file lock so they cannot race.
    with open(DATA_DIR / ".init.lock", "w") as lock_file:
        if fcntl:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            Base.metadata.create_all(bind=engine)
            db = SessionLocal()
            try:
                get_or_create_ad_config(db)
                ensure_default_policies(db)
            finally:
                db.close()
        finally:
            if fcntl:
                fcntl.flock(lock_file, fcntl.LOCK_UN)
    yield


app = FastAPI(
    title="NEXUS AD MANAGER API",
    description="Enterprise Active Directory & Centralized Network Management Backend",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(users.router)
app.include_router(departments.router)
app.include_router(groups.router)
app.include_router(computers.router)
app.include_router(security.router)
app.include_router(network.router)
app.include_router(logs.router)
app.include_router(settings.router)
app.include_router(zero_trust.router)
app.include_router(devices.router)
app.include_router(mfa.router)
app.include_router(security_alerts.router)
app.include_router(platform.router)


@app.middleware("http")
async def count_requests(request, call_next):
    with RUNTIME.lock:
        RUNTIME.request_count += 1
    return await call_next(request)


@app.get("/api/health")
def api_health():
    return {"status": "ok", "service": "NEXUS AD MANAGER", "site": SITE_NAME, "role": SITE_ROLE}
