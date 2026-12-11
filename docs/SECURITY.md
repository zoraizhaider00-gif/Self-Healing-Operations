# Security Review

## Controls added by this project

| Area | Control |
|---|---|
| Secret management | JWT secret, Fernet key, controller token, site token and Grafana password are generated once by `setup.sh` (Python `secrets`) into `.secrets/` (mode 700/600, git-ignored, excluded from the archive) and delivered as Kubernetes Secrets. Nothing secret is in the repository or in ConfigMaps. |
| Service-to-service auth | Controller → backend: `X-Nexus-Controller-Token`; site ↔ site, Prometheus → Site B, Alertmanager → backend: site token (bearer). Constant-time comparison (`hmac.compare_digest`). Endpoints refuse (503) when the token is not configured instead of running open. |
| User auth | unchanged and preserved: PBKDF2-SHA256 (310 000 iterations), strong-password policy, revocable JWT sessions, MFA/Zero Trust modules. All new dashboard endpoints require an admin session. |
| Input validation | event ingestion uses strict Pydantic models (enums, lengths, site-name pattern, max 100 per batch); chaos action is an enum; Alertmanager payload is size-capped per field. |
| Fault injection | off unless `NEXUS_CHAOS_ENABLED=true`, admin-only, audit-logged with actor and pod. Set it to `false` in `deploy/k8s/base/configmap.yaml` for anything but a lab. |
| Kubernetes RBAC | least privilege, namespace-scoped (see SELF_HEALING.md §2.4). No Secrets read, no exec, no cluster-wide writes. The frontend has no ServiceAccount token mounted. |
| Pod security | namespace enforces Pod Security Standard **restricted**; all containers run as non-root UIDs, `allowPrivilegeEscalation: false`, all capabilities dropped, seccomp `RuntimeDefault`, read-only root filesystem (writable `emptyDir` only for /tmp and caches). |
| Network segmentation | default-deny ingress + 3 allow policies; frontend egress limited to backend + DNS; backend `/metrics` not exposed by nginx; all host ports bound to 127.0.0.1. |
| HTTP hardening | nginx: CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `server_tokens off`, 2 MB body limit; uvicorn `--no-server-header`. |
| Supply chain | pinned image tags; k3d, kubectl and Node.js downloads verified against published SHA-256 sums; `npm ci` with the lockfile. |
| Resource abuse | CPU/memory limits on every container; Prometheus retention capped; HAProxy memory-limited. |
| Safety of automation | controller cooldown, hourly budget, escalation, dry-run; destructive scripts confirm. |

## Residual risks (accepted for a lab)

* Prometheus and Alertmanager UIs have no authentication; they are bound to 127.0.0.1 and reachable on the
  internal WAN only.
* Inter-site traffic is plain HTTP on an isolated Docker bridge. Production would use mTLS (e.g. a service
  mesh or WireGuard between sites).
* Secrets are base64 in each cluster's datastore (k3s default, no encryption-at-rest configured).
* Grafana runs with a writable root filesystem (required by the image); it is optional and off by default.
* CORS origins include the localhost entry points used in the lab.
