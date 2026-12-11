# System Architecture

## 1. Overview

The platform runs entirely on **one Ubuntu VM** (VMware Workstation, 8 GB host). Two logically separate
"sites" are built as two independent Kubernetes clusters, each on its own Docker network, joined by a
simulated WAN and fronted by a global load balancer.

> **Simulated vs. genuine HA.** Both sites share one VM, one kernel, one disk and one Docker daemon. The design
> survives the loss of a *site* (cluster, node container, network link, workload), but **not** the loss of the
> VM or host laptop. Real geographic HA would place each site on separate hardware; the configuration
> (addresses, DNS, GSLB, controllers) is written so that only `infra/sites.env` and the GSLB targets change.

```mermaid
flowchart TB
    user([Browser on the VM<br/>http://localhost:8080])
    subgraph host["Ubuntu VM — Docker Engine"]
        gslb["nexus-gslb (HAProxy)<br/>172.30.0.100<br/>active: site-a / backup: site-b"]
        subgraph wan["nexus-wan 172.30.0.0/24 — inter-site backbone"]
        end
        subgraph A["SITE A — primary · nexus-site-a 172.30.10.0/24 · WAN 172.30.0.10"]
            direction TB
            ka["k3s control plane + kubelet<br/>pods 10.10.0.0/16 · svc 10.110.0.0/16"]
            fa["nexus-frontend ×2<br/>nginx :8080 · NodePort 30080"]
            ba["nexus-backend ×2<br/>FastAPI :8000"]
            sa["nexus-selfheal ×1"]
            da[("PVC nexus-data<br/>SQLite")]
            mon["Prometheus · Alertmanager<br/>(Grafana optional)"]
        end
        subgraph B["SITE B — standby · nexus-site-b 172.30.20.0/24 · WAN 172.30.0.20"]
            direction TB
            kb["k3s control plane + kubelet<br/>pods 10.20.0.0/16 · svc 10.120.0.0/16"]
            fb["nexus-frontend ×1 (→2)"]
            bb["nexus-backend ×1 (→2)"]
            sb["nexus-selfheal ×1"]
            db[("PVC nexus-data<br/>SQLite")]
        end
    end
    ad[["Samba AD DC VM<br/>(existing, optional)"]]

    user --> gslb
    gslb -- "health-checked :30080" --> fa
    gslb -. "backup :30080" .-> fb
    fa --> ba --> da
    fb --> bb --> db
    sa -- "K8s API: scale / restart / delete pod" --> ka
    sb -- "K8s API" --> kb
    sa <-- "peer health over WAN" --> sb
    mon -- "scrape (bearer token) over WAN" --> bb
    mon -- "alerts webhook" --> ba
    ba -. "LDAP/LDAPS" .-> ad
```

## 2. Multi-site design

| | Site A (primary) | Site B (standby / recovery) |
|---|---|---|
| Kubernetes | k3s v1.33 single server, own datastore | k3s v1.33 single server, own datastore |
| Site LAN (Docker bridge) | `nexus-site-a` 172.30.10.0/24 | `nexus-site-b` 172.30.20.0/24 |
| WAN address | 172.30.0.10 | 172.30.0.20 |
| Pod CIDR / Service CIDR | 10.10.0.0/16 / 10.110.0.0/16 | 10.20.0.0/16 / 10.120.0.0/16 |
| Cluster DNS | 10.110.0.10 | 10.120.0.10 |
| Kubernetes API (host) | 127.0.0.1:6551 | 127.0.0.1:6552 |
| Direct HTTP entry (host) | 127.0.0.1:8081 → NodePort 30080 | 127.0.0.1:8082 → NodePort 30080 |
| Replicas (frontend / backend) | 2 / 2 (floor 2) | 1 / 1 (floor 1, promoted 2) |
| Monitoring | Prometheus, Alertmanager, Grafana (optional) | scraped remotely by Site A |
| Data | own SQLite on own PVC | own SQLite; filled from Site A by `backup.sh --replicate` |

**Site separation.** Each site has its own control plane, etcd/sqlite datastore, CoreDNS, Service network and
Pod network; a failure or misconfiguration in one cluster cannot affect the other. They only share the WAN
bridge, over which traffic is limited to: GSLB health checks and user traffic (NodePort 30080), peer health
checks, and Prometheus scraping one bearer-token-protected URL.

**Routing.** Every site node has two interfaces: its LAN (default route, Internet via Docker NAT) and the WAN
(connected route 172.30.0.0/24). Pod traffic to the other site leaves through flannel, is masqueraded to the
node's address, and is routed over the WAN interface. Pod and service CIDRs never overlap, so the design would
also work with routed (non-NAT) inter-site links.

**DNS.** `deploy.sh` installs a `coredns-custom` ConfigMap in each cluster that serves the zone
`nexus.internal`:

| Name | Address |
|---|---|
| `site-a.nexus.internal` | 172.30.0.10 |
| `site-b.nexus.internal` | 172.30.0.20 |
| `gslb.nexus.internal` | 172.30.0.100 |

Workloads address the peer by name (`NEXUS_PEER_SITE_URL=http://site-b.nexus.internal:30080`), so
re-addressing only touches `infra/sites.env`.

**Global load balancing.** `nexus-gslb` (HAProxy 3.0) health-checks `GET /api/health` on both sites every 3 s.
Site A is the active server, Site B is `backup`: after 2 failed checks (~6 s) traffic moves to Site B; after 3
good checks Site A takes over again. Each response carries `X-Nexus-Served-By: site-a|site-b`.

## 3. Network topology

```mermaid
flowchart LR
    subgraph VM["Ubuntu VM (host network: 127.0.0.1 only)"]
      direction LR
      H8080["127.0.0.1:8080"] --> G
      H8404["127.0.0.1:8404 stats/metrics"] --> G
      H8081["127.0.0.1:8081"] --> NA
      H8082["127.0.0.1:8082"] --> NB
      H9090["127.0.0.1:9090 / 9093 / 3000"] --> NA
      subgraph WAN["nexus-wan 172.30.0.0/24 (gw .1)"]
        G["GSLB .100"]
        NAw["site-a node .10"]
        NBw["site-b node .20"]
      end
      subgraph LANA["nexus-site-a 172.30.10.0/24"]
        NA["k3d-site-a-server-0"]
      end
      subgraph LANB["nexus-site-b 172.30.20.0/24"]
        NB["k3d-site-b-server-0"]
      end
      NA --- NAw
      NB --- NBw
    end
```

All host ports are bound to `127.0.0.1`, so nothing is exposed to the VMware network.

**Segmentation inside each site** (Kubernetes NetworkPolicy, enforced by k3s' embedded kube-router):

| Policy | Effect |
|---|---|
| `default-deny-ingress` | every pod in `nexus` rejects inbound traffic unless allowed below |
| `frontend-public` | frontend accepts :8080 from anywhere (public entry); egress only to backend :8000 and DNS |
| `backend-from-trusted` | backend accepts :8000 only from frontend, controller and the `monitoring` namespace |
| `selfheal-from-trusted` | controller accepts :8080 only from backend and `monitoring` |

The Kubernetes `/metrics` endpoint of the backend is never routed by nginx (only `/api/*` is proxied).

**Relationship to the existing Cisco lab.** The Packet Tracer design in `cisco/` (VLAN 10/20/30 behind a
router-on-a-stick, server VLAN 99) is the *campus access network* inside a site and is kept unchanged. This
project adds the *data-centre/WAN* layer above it.

## 4. Technology stack

| Layer | Technology | Why |
|---|---|---|
| Virtualisation | VMware Workstation 17 → Ubuntu 24.04 | given |
| Containers | Docker Engine (`docker.io`) | standard, small |
| Kubernetes | **k3s 1.33 via k3d 5.9** | ~500 MB per cluster; two clusters fit a 4 GB guest. Traefik and ServiceLB disabled. Kubelet tuned for a small disk: absolute eviction thresholds (`nodefs/imagefs.available<300Mi`) instead of the default 10–15 %, and image GC only above 98 % so imported images are never deleted. |
| Global LB | HAProxy 3.0 (alpine) | health-checked active/backup failover, built-in Prometheus exporter, 64 MB |
| Frontend | React 18, TypeScript, Vite, Tailwind, Recharts, served by nginx-unprivileged 1.27 | existing app |
| Backend | Python 3.12, FastAPI, SQLAlchemy, SQLite (WAL), ldap3 | existing app |
| Self-healing | Python 3.12 + httpx, Kubernetes REST API | tiny (≈30 MB RAM), no SDK dependency |
| Monitoring | Prometheus 2.55, Alertmanager 0.27, Grafana 11 (optional) | standard, resource-capped |
| IaC / automation | k3d cluster config, Kustomize (base + per-site overlays), Bash, Python templates, optional Ansible playbook | declarative where it matters, no extra tooling |

## 5. Kubernetes configuration

`deploy/k8s/base` (shared) + `deploy/k8s/overlays/site-a|site-b` (site-specific patches), applied with
`kubectl apply -k`.

| Object | Purpose |
|---|---|
| `Namespace nexus` | PSA label `enforce: restricted` (no root, no privilege escalation, seccomp required) |
| `ConfigMap nexus-config` | site name/role/region, peer URL, Prometheus URL, controller tuning |
| `Secret nexus-secrets` | JWT secret, Fernet key, controller token, site token (created by `deploy.sh` from `.secrets/`) |
| `PVC nexus-data` | 512 Mi local-path volume for SQLite |
| `Deployment nexus-backend` | 2 replicas, RollingUpdate `maxUnavailable: 0, maxSurge: 1`, startup/liveness/readiness probes, 50m/96Mi requests, 500m/256Mi limits, read-only root FS, non-root UID 10001 |
| `Deployment nexus-frontend` | 2 replicas, same strategy, `/healthz` probes, 10m/16Mi → 200m/64Mi |
| `Deployment nexus-selfheal` | 1 replica, `Recreate` (never two controllers at once), liveness on loop freshness |
| `Service` | ClusterIP for backend/controller, NodePort 30080 for frontend |
| `PodDisruptionBudget` | `minAvailable: 1` (site A); `maxUnavailable: 1` (site B, single replica) |
| `NetworkPolicy` ×4 | see §3 |
| RBAC | see [SELF_HEALING.md](SELF_HEALING.md#rbac) |

Annotations used by the controller:

```yaml
metadata:
  labels:      {selfheal.nexus/managed: "true"}   # opt-in to self-healing
  annotations:
    selfheal.nexus/min-replicas: "2"              # replica floor
    selfheal.nexus/promoted-replicas: "2"         # capacity when a standby is promoted
```

## 6. Resource budget (measured values are in TEST_RESULTS / README)

| Component | Requests | Limits |
|---|---|---|
| k3s server (per site) | — | ~450–600 MB actual |
| backend ×2 (A) + ×1 (B) | 96 Mi each | 256 Mi each |
| frontend ×2 (A) + ×1 (B) | 16 Mi each | 64 Mi each |
| controller ×2 | 32 Mi each | 96 Mi each |
| Prometheus | 128 Mi | 384 Mi |
| Alertmanager | 32 Mi | 96 Mi |
| HAProxy | — | 64 MB (docker limit) |
| Grafana (optional) | 96 Mi | 192 Mi |
