# NEXUS Self-Healing Operations

**Part 1: a multi-site, fully automated, highly available platform.**

A two-site Kubernetes platform. It is deployed, configured, monitored, tested, destroyed and rebuilt entirely
from this repository, and it detects and repairs its own failures. The workload is the existing **NEXUS AD
Manager** (React + FastAPI Active Directory / Zero Trust console), now containerised and running at both sites.

| | |
|---|---|
| Sites | 2 independent k3s clusters (k3d): **Site A** primary, **Site B** standby |
| Network | WAN 172.30.0.0/24 + site LANs 172.30.10.0/24 / 172.30.20.0/24, CoreDNS zone `nexus.internal`, HAProxy GSLB |
| Self-healing | Kubernetes probes/ReplicaSets/PDBs + Python controller (detect → record → act → verify → escalate) + automatic standby promotion + GSLB failover |
| Monitoring | Prometheus, Alertmanager (14 rules), optional Grafana, live dashboard |
| Automation | `setup / deploy / verify / health-check / backup / restore / cleanup / rebuild` + fault-injection scripts |
| Footprint | runs inside a 4 GB Ubuntu guest on an 8 GB laptop (VMware Workstation) |

---

## 1. Problem statement

The original project ran as two development servers on one Windows machine. A crashed process, a deleted
container, a mistaken `scale --replicas=0` or the loss of the machine meant downtime until someone noticed and
fixed it by hand. Nothing could be rebuilt reproducibly and nothing measured availability.

## 2. Objectives

1. Two logically separate sites with their own addressing, routing, DNS and Kubernetes control plane.
2. Run the existing frontend and backend on Kubernetes with production-style configuration.
3. Detect and **automatically recover** from container, pod, endpoint, replica and site failures, safely.
4. Monitor and alert on the platform, and show real state in the dashboard.
5. Make the whole environment reproducible from code, and prove it with automated tests.

## 3. Architecture

```mermaid
flowchart LR
    U([User :8080]) --> G[HAProxy GSLB<br/>172.30.0.100]
    G -->|active| A
    G -.->|backup| B
    subgraph A["Site A (primary) k3s · 172.30.0.10"]
      AF[frontend ×2] --> AB[backend ×2] --> AD[(SQLite PVC)]
      AS[selfheal controller]
      AM[Prometheus + Alertmanager]
    end
    subgraph B["Site B (standby) k3s · 172.30.0.20"]
      BF[frontend ×1→2] --> BB[backend ×1→2] --> BD[(SQLite PVC)]
      BS[selfheal controller]
    end
    AS <-->|peer health over WAN| BS
    AM -->|scrape, bearer token| BB
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (multi-site design, network topology, addressing,
routing, DNS, segmentation, Kubernetes objects).

> **Honest scope.** Both sites run on one VM. The design tolerates the loss of a site's cluster, node,
> network link or workloads. It does not survive the loss of the VM or laptop itself. That would require
> separate hardware, which this lab does not have.

## 4. Repository structure

```
backend/            FastAPI app (existing AD/Zero Trust + new platform API), Dockerfile, pytest suite
frontend/           React app (existing pages + Self-Healing Operations pages), Dockerfile, nginx.conf
selfheal/           self-healing controller (Python), Dockerfile, unit tests
deploy/k8s/         Kustomize base + overlays/site-a, overlays/site-b
deploy/monitoring/  Prometheus, Alertmanager, alert rules, optional Grafana
infra/              sites.env (addressing plan), k3d cluster template, HAProxy GSLB template, optional Ansible
scripts/            setup, deploy, verify, health-check, backup, restore, cleanup, rebuild, chaos/*
tests/              run_unit_tests.sh, e2e/run_all.sh, results/ (recorded runs)
docs/               audit, architecture, self-healing, monitoring, operations, security, testing, results
cisco/              existing Packet Tracer campus configs (unchanged)
```

## 5. Quick start (Ubuntu VM)

```bash
./scripts/install_dependencies.sh   # Docker (sudo), k3d, kubectl  -> then: newgrp docker
./scripts/setup.sh                  # builds and deploys both sites (5-10 min the first time)
./scripts/verify.sh                 # health check + read-only end-to-end tests
```

Open **http://localhost:8080**, create the first administrator, then go to **Self-Healing Operations**.

| URL | |
|---|---|
| http://localhost:8080 | global entry (GSLB) |
| http://localhost:8081 · :8082 | Site A · Site B directly |
| http://localhost:9090 · :9093 | Prometheus · Alertmanager |
| http://localhost:8404/stats | GSLB status |

Low on memory? `./scripts/setup.sh --site-a-only` runs one site with monitoring.

Full guide with requirements, every script and troubleshooting: [docs/OPERATIONS.md](docs/OPERATIONS.md).

## 6. Demonstrating self-healing

| Failure | Command | Recovery you will see |
|---|---|---|
| Pod deleted | `scripts/chaos/kill-pod.sh site-a` | ReplicaSet replaces it; controller records recovery time |
| Replicas reduced | `scripts/chaos/scale-down.sh site-a nexus-frontend 0` | controller scales back to 2 |
| Unhealthy endpoint | dashboard → *Fail health checks* | readiness removes pod, liveness restarts it |
| App crash | `scripts/chaos/kill-container.sh site-a` | kubelet restarts container |
| Bad release | `scripts/chaos/bad-release.sh site-a` | old pods keep serving, alert fires, controller retries within budget then escalates |
| Site down | `scripts/chaos/site-outage.sh site-a` | GSLB → Site B in seconds, Site B promoted; `--restore` fails back |
| WAN cut | `scripts/chaos/partition.sh site-b` | peer unreachable + alert, users unaffected; `--heal` |

How it works and why it is safe (cooldown, hourly budget, escalation, dry-run, least-privilege RBAC):
[docs/SELF_HEALING.md](docs/SELF_HEALING.md).

## 7. Rebuild

```bash
./scripts/rebuild.sh          # destroy everything, recreate from the repo, verify; prints total time
./scripts/rebuild.sh --backup # keep Site A data across the rebuild
```

## 8. Testing

```bash
./tests/run_unit_tests.sh                 # no cluster needed
./tests/e2e/run_all.sh                    # T01-T10 against the running platform
./tests/e2e/run_all.sh --disruptive       # + site failover and WAN partition
```

Procedures: [docs/TESTING.md](docs/TESTING.md). Actual results: [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md).
That file is generated only from executed runs.

### Measured on the target VM (Ubuntu 24.04, 2 vCPU, 3.7 GB RAM, 20 GB disk)

| Result | Value |
|---|---|
| End-to-end tests | **T01–T12 passed (12/12)** in one run; **T13 rebuild passed** |
| Unit / API tests | 18 backend + 20 controller passed |
| Deleted pod replaced | 7–19 s |
| Scale-to-zero reversed by the controller | 11–13 s (spec restored), 13–16 s (all Ready) |
| Failing health check → container restarted | 33–34 s |
| Site A outage → users served by Site B (GSLB) | ≈1 s after detection, no failed request |
| Standby promoted to full capacity | 20 s |
| Fail-back to Site A after restore | 51 s |
| WAN partition shown on dashboard / alert fired | 8 s / 74 s |
| Full destroy + rebuild + verify | 865 s (≈14.5 min) |
| Memory: Site A / Site B / GSLB | 815 MiB / 638 MiB / 3 MiB |

## 9. Existing features (preserved)

All modules of NEXUS AD Manager still work: first-run admin setup and secure sessions, AD user/OU/group/computer
management against a Samba AD DC (or offline sandbox), password and lockout policy, GPOs, Cisco lab, activity
log, and the Zero Trust module (identity verification, TOTP MFA, trusted devices, access policies, alerts). See
the original guides in `docs/` (`SAMBA_AD_DC_SETUP.md`, `ZERO_TRUST_ARCHITECTURE.md`, `CISCO_PACKET_TRACER_LAB.md`, …).
To connect the AD DC, set its address in **System Settings** as before.

Local development without Kubernetes still works (`uvicorn app.main:app` + `npm run dev`). The platform pages
then report that no cluster is available.

## 10. Technology stack

k3s 1.33 / k3d 5.9 · Docker · HAProxy 3.0 · Kustomize · Python 3.12 / FastAPI / SQLAlchemy / SQLite (WAL) ·
httpx · React 18 / TypeScript / Vite / Tailwind · nginx-unprivileged · Prometheus 2.55 · Alertmanager 0.27 ·
Grafana 11 (optional) · Bash · Ansible (optional).

## 11. Known limitations

* **Simulated multi-site:** one VM, one Docker daemon, so there is no protection against host failure.
* **Single-node clusters:** each site's control plane is one k3s server. Node-level HA *inside* a site is not
  demonstrated (agents could be added in `infra/k3d/cluster.yaml.tmpl` with more RAM).
* **Data replication is asynchronous and manual/scheduled** (`backup.sh --replicate`). Writes made at Site B
  during a failover are not copied back automatically. A partition of Site A can produce split-brain writes
  because each site has its own database.
* **SQLite** is shared by backend replicas on one node via WAL. A multi-node site would need PostgreSQL or a
  replicated store.
* One Prometheus (at Site A). When Site A is down, alerting is down too, although Site B's dashboard and
  controller keep working.
* The Samba AD DC remains an external single VM, outside the self-healing scope.
* Inter-site traffic is HTTP on an isolated bridge (no mTLS).
* **Tight on this VM:** with both sites running, about 1 GB RAM and 0.8 GB disk stay free. Image builds
  briefly push free disk below 200 MB, so `deploy.sh` removes host image copies after importing them, and the
  kubelet is tuned with absolute eviction thresholds. Free a few GB before demos if possible.
* The peer-site panel on the dashboard can take 2–6 s to load on this VM (the peer gathers its full
  cluster summary on request).

## 12. Future improvements

PostgreSQL with streaming replication across sites, or CockroachDB · multi-node sites (k3s HA with embedded
etcd) · a second Prometheus with Thanos/federation · Argo CD GitOps · cert-manager + mTLS between sites ·
running the sites on two physical hosts or a cloud region pair · Kubernetes Events emitted by the controller ·
chaos experiments scheduled with a CronJob · AD DC replication across sites.

## 13. Documentation index

[Audit report](docs/AUDIT_REPORT.md) · [Architecture](docs/ARCHITECTURE.md) ·
[Self-healing](docs/SELF_HEALING.md) · [Monitoring](docs/MONITORING.md) · [Operations](docs/OPERATIONS.md) ·
[Security](docs/SECURITY.md) · [Testing](docs/TESTING.md) · [Test results](docs/TEST_RESULTS.md)

## Presentation

`presentation/` holds the project slides (`Self_Healing_Operations_Presentation.pptx` and a PDF copy) and the
screenshots used in them. Code images show genuine excerpts from the original upload and the final repository;
terminal images come from recorded test runs. Dashboard screenshots on slide 7 were captured from the running
platform with headless Firefox right after a redeploy.
