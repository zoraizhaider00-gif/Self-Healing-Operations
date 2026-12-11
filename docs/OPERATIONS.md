# Operations Guide: Setup, Demonstration, Rebuild, Troubleshooting

All commands run from the project root on the Ubuntu VM.

## 1. Requirements

| Item | Minimum | Notes |
|---|---|---|
| Ubuntu | 22.04 / 24.04 x86_64 | tested on 24.04.3 |
| Guest RAM | 4 GB (≈2 GB free) | both sites + monitoring use ≈1.6–2 GB; use `--site-a-only` below that |
| Disk free | 4 GB | images ≈1.5 GB + copies inside each cluster |
| CPU | 2 vCPU | |
| Internet | first run only | apt, Docker Hub, GitHub releases, npm registry |

## 2. Install and deploy

```bash
./scripts/install_dependencies.sh      # Docker (sudo), k3d, kubectl; then log out/in or: newgrp docker
./scripts/setup.sh                     # networks, 2 clusters, GSLB, build, deploy (~5-10 min first time)
./scripts/verify.sh                    # health check + read-only end-to-end tests
```

Then open **http://localhost:8080**, create the first administrator (first-run setup screen), and go to
**Self-Healing Operations → Platform Overview**.

| URL | What |
|---|---|
| http://localhost:8080 | global entry (GSLB, fails over A → B) |
| http://localhost:8081 / :8082 | Site A / Site B directly |
| http://localhost:9090 / :9093 | Prometheus / Alertmanager |
| http://localhost:8404/stats | GSLB statistics |
| http://localhost:3000 | Grafana (only with `ENABLE_GRAFANA=1 ./scripts/deploy.sh`) |

Each site has its own database, so Site B asks for its own first-run setup unless you replicate Site A's data:
`./scripts/backup.sh --replicate`.

`kubectl` contexts: `k3d-site-a`, `k3d-site-b` (e.g. `kubectl --context k3d-site-b -n nexus get pods`).

## 3. Script reference

| Script | Purpose | Destructive? |
|---|---|---|
| `install_dependencies.sh` | install Docker, k3d, kubectl (checksum-verified) | no |
| `setup.sh [--site-a-only] [--skip-deploy]` | create everything, idempotent | no |
| `deploy.sh [--no-build] [--site X] [--tag T]` | build + rolling deploy | no |
| `verify.sh` | health + read-only tests | no |
| `health-check.sh [--json]` | one-screen status, exit 1 if degraded | no |
| `backup.sh [--site X] [--replicate]` | online SQLite snapshot to `backups/` | `--replicate` overwrites the other site (asks) |
| `restore.sh --site X [--file F]` | checksum-verified restore + rolling restart | yes (asks) |
| `cleanup.sh [--purge-images] [--purge-secrets]` | delete clusters, GSLB, networks | yes (asks) |
| `rebuild.sh [--backup]` | cleanup + setup + verify, timed | yes (asks) |
| `chaos/*.sh` | fault injection (see §4) | lab only; outage/partition ask |
| `tests/run_unit_tests.sh` | unit/API/build tests | no |
| `tests/e2e/run_all.sh [--disruptive] [--rebuild]` | end-to-end tests, writes `docs/TEST_RESULTS.md` | see flags |

All scripts stop on the first error (`set -Eeuo pipefail` + error trap with the failing line), print progress,
and return non-zero on failure. Destructive scripts ask for confirmation unless `--yes` is passed and refuse to
proceed in a non-interactive shell without it.

## 4. Demonstrating self-healing (suggested 10-minute demo)

Keep the dashboard open on **Healing Events** (auto-refresh every 5 s), and a terminal with
`kubectl --context k3d-site-a -n nexus get pods -w`.

| # | Do | Observe |
|---|---|---|
| 1 | `./scripts/chaos/kill-pod.sh site-a` | pod replaced in seconds; event `replicas_degraded` → verification "by Kubernetes-native recovery in Ns" |
| 2 | `./scripts/chaos/scale-down.sh site-a nexus-frontend 0` | controller: detection `replica_reduction` → action `scale 0->2` → verification |
| 3 | Dashboard → Fault injection → *Fail health checks* | pod NotReady, then restarted by liveness; restart count +1 |
| 4 | `./scripts/chaos/kill-container.sh site-a` | container restart, restart count +1 |
| 5 | `./scripts/chaos/bad-release.sh site-a` | new pod crash-loops, old pods keep serving; alert *NexusPodsNotReady*; controller deletes the pod a limited number of times then **escalates**. Undo: `./scripts/chaos/bad-release.sh site-a --undo` |
| 6 | `./scripts/chaos/site-outage.sh site-a` | `curl -sI localhost:8080/api/health \| grep X-Nexus` shows `site-b` within ~10 s; Site B promoted to 2 replicas; alerts. Restore: `--restore` |
| 7 | `./scripts/chaos/partition.sh site-b` | Site A shows peer unreachable, *NexusSiteUnreachable* fires, users unaffected. Heal: `--heal` |

## 5. Rebuild

```bash
./scripts/rebuild.sh            # destroy + recreate + verify, prints total time
./scripts/rebuild.sh --backup   # also snapshot Site A data first and restore it afterwards
```

Secrets in `.secrets/` and built images are kept, so existing sessions and encrypted settings stay valid.
`./scripts/cleanup.sh --purge-images --purge-secrets` removes everything (backups are never deleted).

**Cannot be automated safely:** installing Docker (needs your sudo password and a re-login for the `docker`
group); first administrator creation (credentials must be chosen by a person); the external Samba AD DC VM
(documented in `SAMBA_AD_DC_SETUP.md`).

## 6. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `permission denied ... docker.sock` | log out and in (or `newgrp docker`) after installing |
| `k3d cluster create` times out | low memory; close apps, `./scripts/cleanup.sh`, then `./scripts/setup.sh --site-a-only` |
| Pods `Pending` | `kubectl --context k3d-site-a describe pod …`: usually memory; reduce replicas or skip Grafana |
| Pods `ImagePullBackOff` for `nexus/*` | images not imported: `./scripts/deploy.sh` (or `--no-build` to re-import) |
| Frontend 502 on `/api` | backend not Ready: `kubectl … logs deploy/nexus-backend` |
| Peer shows *Unreachable* | `docker network inspect nexus-wan` must list both nodes at .10/.20; re-run `./scripts/setup.sh` (idempotent) |
| `site-b.nexus.internal` does not resolve | `kubectl --context k3d-site-a -n kube-system get cm coredns-custom`; re-run deploy (restarts CoreDNS) |
| No alerts / targets down | http://localhost:9090/targets; Site B scrape needs the site token secret (`monitoring-secrets`) |
| GSLB stuck on one site | http://localhost:8404/stats; `docker logs nexus-gslb` |
| Controller does nothing | `kubectl … logs deploy/nexus-selfheal`; check `SELFHEAL_DRY_RUN`, cooldown and budget in `/status` (Healing Events page) |
| Disk full | `docker system df`; `docker image prune`; remove old `backups/` |
| Site node lost its WAN IP after a VM reboot | `./scripts/setup.sh` re-attaches nodes with their fixed addresses |
