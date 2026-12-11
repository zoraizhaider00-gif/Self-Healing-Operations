# Self-Healing Mechanism

Self-healing is layered. Kubernetes handles what it is designed for; a small controller handles what Kubernetes
does not, and **records everything** so that recovery is visible and measurable.

```mermaid
flowchart LR
    F[Failure] --> L1{"Layer 1<br/>kubelet"}
    L1 -- "liveness fails / process exits" --> R1[restart container]
    F --> L2{"Layer 2<br/>ReplicaSet"}
    L2 -- "pod deleted / node lost" --> R2[create replacement pod]
    F --> L3{"Layer 3<br/>Service + readiness"}
    L3 -- "readiness fails" --> R3[remove pod from endpoints]
    F --> L4{"Layer 4<br/>nexus-selfheal"}
    L4 -- "replicas below floor" --> R4[scale back up]
    L4 -- "crash loop / stuck NotReady" --> R5[delete pod]
    L4 -- "service endpoint failing" --> R6[rolling restart]
    L4 -- "peer site lost (standby)" --> R7[promote standby site]
    F --> L5{"Layer 5<br/>GSLB"}
    L5 -- "site health check fails" --> R8[route users to other site]
```

## 1. Kubernetes-native mechanisms (configured in the manifests)

| Failure | Mechanism | Configuration |
|---|---|---|
| Application process exits | kubelet restarts the container (`restartPolicy: Always`) | — |
| Process alive but wedged | liveness probe `GET /api/health/live` | period 10 s, 3 failures → restart |
| Pod cannot serve (e.g. DB unreachable) | readiness probe `GET /api/health/ready` removes it from the Service | period 5 s, 2 failures |
| Slow start | startup probe gives up to 60 s before liveness applies | 20 × 3 s |
| Pod deleted / evicted | ReplicaSet recreates it | `replicas: 2` |
| Bad rollout | `maxUnavailable: 0, maxSurge: 1` keeps old pods serving until new ones are Ready | RollingUpdate |
| Voluntary disruption (drain) | PodDisruptionBudget keeps ≥ 1 pod | `minAvailable: 1` |

## 2. The `nexus-selfheal` controller

Source: `selfheal/selfheal/controller.py` (≈ 600 lines, one dependency: `httpx`). One instance per site,
reconciling every 10 s.

### 2.1 Incident lifecycle

1. **Detect.** A rule reports a condition (after its threshold).
2. **Record.** A `detection` event is emitted and an incident with a unique id is opened.
3. **Act.** If the **ActionGuard** allows it, a safe action is executed and an `action` event is emitted with
   its result (`succeeded` / `failed`).
4. **Verify.** The rule is re-evaluated every loop. When the condition clears, a `verification` event with the
   measured recovery time is emitted and the incident closes. If the condition persists past the
   verification timeout, a failed `verification` is recorded and another action may follow.
5. **Escalate.** When the action budget for a target is exhausted, a single `escalation` event is emitted and
   **no further action is taken** for that incident: a human must intervene.

Events go to the site backend (`POST /api/platform/events`, controller token), to the controller log (JSON),
to `/status`, and to Prometheus counters. If the backend is down they are buffered (up to 500) and sent later.

### 2.2 Rules

| Condition | Detected when | Action | Why Kubernetes alone is not enough |
|---|---|---|---|
| `replicas_degraded` | `readyReplicas < spec.replicas` | **observe only** (Kubernetes is recovering); after 240 s → rolling restart | Gives a measured MTTR for native recovery; escalates if native recovery stalls |
| `pod_replaced` | a pod disappeared from a ReplicaSet and the same ReplicaSet created a replacement between two loops (rollouts and scale-downs are excluded) | **observe only**; verification when the replacement is Ready | makes sub-interval Kubernetes recoveries visible (Kubernetes often replaces a pod faster than one 10 s loop) |
| `container_restart` | a container's `restartCount` increased (crash or liveness failure) | **observe only**; verification when the pod is Ready again | records kubelet restarts in the recovery history |
| `replica_reduction` | `spec.replicas < selfheal.nexus/min-replicas` | scale to the floor | Kubernetes treats a scale-to-0 as the desired state |
| `crashloop` | container `CrashLoopBackOff` with ≥ 4 restarts | delete the pod (fresh pod, reset back-off) | back-off grows to 5 min; a bad image would loop forever |
| `pod_not_ready` | pod Running but NotReady for > 90 s | delete the pod | readiness failure never triggers a restart |
| `endpoint_unhealthy` | the Service URL fails 3 consecutive checks (12 while it has never been healthy since the controller started: cold-start warm-up) | rolling restart of the Deployment | catches failures every pod shares (e.g. bad config) and verifies the *Service*, not just pods |
| `peer_site_unreachable` | peer `GET /api/health` fails 3 times (≈30 s) | **standby:** promote (scale to `promoted-replicas`); **primary:** record only | cross-cluster state is invisible to each Kubernetes cluster |
| `peer_site_recovered` | peer healthy 3 times while promoted | demote (back to the standby floor) | — |

### 2.3 Safety: no uncontrolled restart loops

| Safeguard | Default | Setting |
|---|---|---|
| Opt-in: only Deployments labelled `selfheal.nexus/managed=true` in its own namespace | — | `SELFHEAL_SELECTOR` |
| Cooldown between actions on the same target | 90 s | `SELFHEAL_COOLDOWN_SECONDS` |
| Action budget per target per hour | 6 | `SELFHEAL_MAX_ACTIONS_PER_HOUR` |
| Wait for an action to take effect before judging it | 120 s | `SELFHEAL_VERIFY_TIMEOUT_SECONDS` |
| Escalation instead of retrying once the budget is used | — | — |
| Only reversible actions: scale up, rolling restart, delete one pod | — | — |
| Dry-run mode (detect and record, never act) | off | `SELFHEAL_DRY_RUN=true` |
| Cold-start warm-up: an endpoint that has never answered gets a 4× longer failure threshold, so a fresh deployment is not restarted while its pods start | — | — |
| Pods the controller deleted itself are never reported as failures | — | — |
| One controller per site (`replicas: 1`, `strategy: Recreate`) | — | — |
| Controller liveness probe fails if the loop stops | 60 s | — |

The standby site is promoted by its *own* controller, which can only scale its *own* Deployments; neither
site can change the other.

### 2.4 RBAC

```yaml
# nexus-selfheal (Role, namespace nexus only)
- apiGroups: [apps]  resources: [deployments]        verbs: [get, list, watch, patch]
- apiGroups: [apps]  resources: [deployments/scale]  verbs: [get, patch, update]
- apiGroups: [""]    resources: [pods]               verbs: [get, list, watch, delete]
# nexus-backend (read-only, for the dashboard)
Role:        deployments, replicasets, pods, services, events  -> get, list
ClusterRole: nodes, metrics.k8s.io nodes/pods                  -> get, list
# prometheus (Role in nexus): pods, services, endpoints        -> get, list, watch
```

No component can read Secrets through the API, exec into pods, or write anything cluster-wide.

### 2.5 Endpoints

| Path | Use |
|---|---|
| `/healthz` | liveness/readiness of the controller itself |
| `/status` | JSON: role, promotion state, peer state, open incidents, budget usage, recent events |
| `/metrics` | `selfheal_detections_total`, `selfheal_actions_total{action,result}`, `selfheal_recoveries_total`, `selfheal_last_recovery_seconds`, `selfheal_escalations_total`, `selfheal_incidents_open`, `selfheal_peer_up`, `selfheal_promoted`, `selfheal_deployment_{desired,ready,min}_replicas`, `selfheal_pods_not_ready`, `selfheal_endpoint_up`, `selfheal_last_loop_timestamp`, … |

## 3. Site-level recovery

| Scenario | What happens | Typical timing |
|---|---|---|
| Site A down (node stopped) | GSLB marks site-a DOWN after 2 checks and serves site-b; site-b controller promotes to 2+2 replicas | failover ≈ 6–10 s, promotion ≈ 30–45 s |
| Site A back | k3s restarts, pods start, GSLB returns to site-a after 3 good checks; site-b demotes | 60–120 s |
| WAN partition of site B | site-a dashboard shows peer unreachable, `NexusSiteUnreachable` fires; users unaffected | detection ≈ 30–45 s |
| WAN partition of site A | GSLB fails over to B and B promotes (split-brain is possible because both sites have independent databases; see Limitations) | as site-down |

Measured values are recorded by the end-to-end tests in [TEST_RESULTS.md](TEST_RESULTS.md).

## 4. Data recovery

SQLite lives on each site's PVC. `scripts/backup.sh` takes an online, integrity-checked snapshot with SQLite's
backup API; `scripts/backup.sh --replicate` restores it into the other site (asynchronous DR replication;
RPO = time since the last run). `scripts/restore.sh` verifies the SHA-256 checksum before replacing data.
