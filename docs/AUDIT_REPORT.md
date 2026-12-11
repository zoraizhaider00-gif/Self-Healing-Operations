# Repository Audit Report — Nexus-AD-Manager → Self-Healing Operations

Audit of the uploaded `Nexus-AD-Manager-main.zip`, done before any change was made. An untouched copy of the
original extract is kept outside the project as a backup (see the final report).

## 1. Existing implementation

| Area | What was there | Assessment |
|---|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind; 19 pages (AD users/groups/OUs/computers, password policy, GPOs, Cisco lab, Zero Trust module with MFA/devices/policies/alerts, logs, settings); JWT auth context | Good quality, type-checks and builds. Kept unchanged apart from the new navigation section. |
| Backend | FastAPI, SQLAlchemy 2, SQLite, `ldap3` Samba AD client with an offline "sandbox" mode, PBKDF2 password hashing, revocable JWT sessions, Fernet-encrypted AD bind password, audit log, Zero Trust engine, TOTP MFA | Good quality, 7 passing pytest tests. Kept. |
| Database | SQLite file in `backend/data/` | Works for one process. Not ready for several replicas (no WAL, startup seeding could race). |
| Authentication | First-run admin setup, strong password rules, session revocation, no hard-coded credentials | Sound. Kept. |
| Active Directory | Real Samba AD DC integration (LDAP/LDAPS/StartTLS) + sandbox fallback that never fabricates live data | Kept unchanged (the AD DC remains an external VM, as before). |
| Network configs | Cisco Packet Tracer router-on-a-stick (`cisco/*.ios`), VLAN 10/20/30 + ACLs, documentation | Campus-LAN simulation only; kept as-is. |
| Monitoring | "Security monitoring" service for Zero Trust events only | No infrastructure monitoring, metrics or alerting. |
| Deployment | `scripts/start-dev.ps1` (Windows dev servers), `inspect-ubuntu-ad.sh` | No containers, no Kubernetes, no automation, nothing reproducible. |
| Documentation | README + 9 docs on AD, Zero Trust, Cisco lab, MFA | Windows paths; nothing on containers, sites, HA or recovery. |

## 2. Missing functionality (against the assignment)

1. No Dockerfiles or container images.
2. No Kubernetes cluster, manifests, probes, resource limits, PDBs, NetworkPolicies, RBAC.
3. No multi-site design: one process on one machine, no second site, no inter-site link, no failover.
4. No self-healing of any kind: nothing detects or recovers failures.
5. No platform monitoring (Prometheus/Alertmanager/Grafana), no metrics endpoints.
6. No dashboard view of infrastructure health, workloads, alerts or recovery history.
7. No automation scripts (setup, deploy, verify, backup, restore, rebuild, cleanup).
8. No end-to-end or failure-recovery tests.

## 3. Problems discovered

| # | Problem | Impact | Resolution |
|---|---|---|---|
| P1 | Legacy re-export shims duplicate the package (`backend/models`, `backend/routes`, `backend/services`, each 2-line `import *` files) | Confusing layout | Left in place (harmless, referenced by existing docs) and excluded from the container build via `.dockerignore`. |
| P2 | `frontend/tsconfig.tsbuildinfo` committed although git-ignored | Stale build artefact | Excluded from images and the final archive. |
| P3 | SQLite opened without WAL/busy timeout | "database is locked" with several replicas | `PRAGMA journal_mode=WAL`, `busy_timeout=5000` on every connection. |
| P4 | Schema creation + default seeding at startup could run concurrently in two replicas | Duplicate seed rows / startup crash | Exclusive `fcntl` file lock on the shared data volume around initialisation. |
| P5 | Only `/api/health` (always 200) | Probes cannot detect a broken process or DB | Separate `/api/health/live` and `/api/health/ready` (DB check). |
| P6 | JWT/Fernet keys generated into the data dir per process | Replicas/sites would sign with different keys | Keys come from a Kubernetes Secret shared by all replicas and both sites (`.secrets/`, generated once, never committed). |
| P7 | Instructions are Windows-only (`c:\Users\...`) | Not runnable on the Ubuntu VM | New Linux scripts and README; Windows notes kept in the old docs. |
| P8 | Google Fonts loaded from the CDN | Needs a CSP exception | CSP allows only `fonts.googleapis.com` / `fonts.gstatic.com`; everything else `'self'`. |

No secrets, passwords or keys were found hard-coded in the source.

## 4. Required improvements (implemented)

* Containerise frontend (nginx-unprivileged), backend (python slim, non-root) and a new controller.
* Two independent lightweight Kubernetes clusters (k3s via k3d) = Site A (primary) and Site B (standby),
  on separate Docker networks plus a simulated WAN, with static addressing, CoreDNS inter-site zone and an
  HAProxy global load balancer.
* Kubernetes manifests with namespaces, ConfigMaps, Secrets, PVC, probes, requests/limits, rolling updates,
  PDBs, NetworkPolicies, least-privilege RBAC, Pod Security Admission `restricted`.
* A Python self-healing controller (detect → record → act → verify → escalate) with safety limits.
* Backend platform API + two new dashboard pages fed only by real sources.
* Prometheus + Alertmanager (+ optional Grafana) with 14 alert rules; Alertmanager notifies the dashboard.
* Automation scripts and an end-to-end test suite that records actual results.

## 5. Proposed (and implemented) architecture

See [ARCHITECTURE.md](ARCHITECTURE.md). In one paragraph: the Ubuntu VM runs Docker. `setup.sh` creates three
bridge networks (`nexus-wan` 172.30.0.0/24, `nexus-site-a` 172.30.10.0/24, `nexus-site-b` 172.30.20.0/24) and two
single-node k3s clusters, each with its own control plane, datastore, DNS and pod/service CIDRs. Each site node
joins the WAN with a fixed address. An HAProxy container on the WAN is the single public entry point and fails
traffic over from Site A to Site B. Each site runs frontend, backend and a self-healing controller; Site A also
hosts the monitoring stack. The standby controller promotes Site B to full capacity when Site A disappears and
demotes it when Site A returns.
