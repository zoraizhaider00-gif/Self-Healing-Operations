# Monitoring and Alerting

## Components

| Component | Where | Access | Notes |
|---|---|---|---|
| Prometheus 2.55 | Site A, namespace `monitoring` | http://localhost:9090 | 15 s scrape, 12 h / 300 MB retention, 384 Mi limit |
| Alertmanager 0.27 | Site A | http://localhost:9093 | webhook → Site A backend |
| Grafana 11 (optional) | Site A | http://localhost:3000 | `ENABLE_GRAFANA=1 ./scripts/deploy.sh`; user `admin`, password in `.secrets/grafana-admin-password`; dashboard "NEXUS Self-Healing Operations" is provisioned |
| metrics-server | each site (k3s built-in) | dashboard node CPU/memory | |
| HAProxy exporter | GSLB container | http://localhost:8404/metrics, `/stats` | |
| Dashboard | both sites | Self-Healing Operations → Platform Overview | |

Only one Prometheus runs, to stay inside the memory budget. It scrapes Site B over the WAN through a single
authenticated URL instead of exposing internal ports.

## Scrape jobs

| Job | Target | How |
|---|---|---|
| `site-a-pods` | backend pods (:8000/metrics), controller (:8080/metrics) at Site A | Kubernetes pod discovery + `prometheus.io/*` annotations |
| `site-b` | `http://site-b.nexus.internal:30080/api/platform/metrics` | bearer site token; returns that site's backend + controller metrics |
| `gslb` | `gslb.nexus.internal:8404/metrics` | HAProxy native exporter |
| `prometheus` | itself | |

## Alert rules (`deploy/monitoring/prometheus-rules.yaml`)

| Alert | Expression (simplified) | For | Severity |
|---|---|---|---|
| NexusSiteUnreachable | `up{job="site-b"} == 0` | 45 s | critical |
| NexusPeerSiteDown | `selfheal_peer_up == 0` | 30 s | critical |
| NexusBackendUnhealthy | `nexus_backend_up == 0` | 15 s | warning |
| NexusBackendScrapeFailing | `up{job="site-a-pods",app="nexus-backend"} == 0` | 30 s | warning |
| NexusEndpointDown | `selfheal_endpoint_up == 0` | 20 s | critical |
| NexusDeploymentDegraded | ready < desired | 30 s | warning |
| NexusPodsNotReady | `selfheal_pods_not_ready > 0` | 30 s | warning |
| NexusReplicaFloorViolated | desired < floor | 0 s | warning |
| NexusSelfHealEscalation | `increase(selfheal_escalations_total[15m]) > 0` | — | critical |
| NexusSelfHealActionFailed | failed actions in 10 m | — | warning |
| NexusSelfHealControllerStale | loop older than 60 s | 30 s | critical |
| NexusStandbyPromoted | `selfheal_promoted == 1` | — | info |
| NexusGSLBFailoverActive | active servers 0, backup > 0 | 10 s | critical |
| NexusGSLBNoBackends | no servers available | 10 s | critical |

## Alert flow

```mermaid
sequenceDiagram
    participant C as selfheal controller
    participant P as Prometheus (site A)
    participant AM as Alertmanager
    participant B as Backend (site A)
    participant UI as Dashboard
    C->>P: /metrics (selfheal_pods_not_ready=1)
    P->>P: rule NexusPodsNotReady pending → firing (30 s)
    P->>AM: alert
    AM->>B: POST /api/platform/alerts/webhook (Bearer site token)
    B->>B: store in platform_alerts
    UI->>B: GET /api/platform/overview
    B->>P: GET /api/v1/alerts (active) 
    B-->>UI: active alerts + notification history
```

## Dashboard data sources (no fabricated data)

| Panel | Source | When unavailable |
|---|---|---|
| Overall / site status | computed from the panels below | "unknown" |
| Nodes, workloads, pods | Kubernetes API (ServiceAccount, read-only) + metrics.k8s.io | "Cluster data unavailable: <reason>" |
| Peer site | peer `/api/platform/site-summary` over the WAN | card shows *Unreachable* and the error |
| Controller | controller `/status` | "Offline" + reason |
| Active alerts | Prometheus `/api/v1/alerts` | "Prometheus unreachable (…)" |
| Notifications | Alertmanager webhook table | empty list |
| Healing events | backend database | "No events recorded yet" |

When the backend runs outside Kubernetes (e.g. `uvicorn` on a laptop), every platform panel says so; the
existing Active Directory features continue to work as before.
