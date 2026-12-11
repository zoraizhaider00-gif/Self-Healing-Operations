# Testing Procedures

Results (generated from actual runs only) are in [TEST_RESULTS.md](TEST_RESULTS.md).

## Levels

| Level | Command | Needs cluster | What it covers |
|---|---|---|---|
| Unit / API | `./tests/run_unit_tests.sh` | no | 18 backend tests (existing AD/auth/Zero Trust + new platform API: probes, token auth, validation, webhook, chaos gating, metrics, status logic); 15 controller tests (every rule, cooldown, budget + escalation, dry-run, failed actions, promotion/demotion, event buffering, metrics); frontend type-check + build; `bash -n` on all scripts; kustomize render of every overlay |
| Verification | `./scripts/verify.sh` | yes | health-check + T01–T04, T10 (read-only) |
| End-to-end | `./tests/e2e/run_all.sh` | yes | T01–T10 (includes pod kill, scale-down, health failure, crash, bad release) |
| Disruptive | `./tests/e2e/run_all.sh --disruptive` | yes | + T11 site outage/failover/fail-back, T12 WAN partition |
| Rebuild | `./tests/e2e/run_all.sh --rebuild --only T13` | yes | + T13 full destroy and rebuild |

## End-to-end test catalogue

| ID | Test | Procedure | Expected |
|---|---|---|---|
| T01 | Application deployment | compare ready/desired for 3 deployments × 2 sites; count NetworkPolicies, PDBs | all ready; ≥4 policies, ≥2 PDBs |
| T02 | Frontend availability | GET / via :8080, :8081, :8082 | 200 + SPA root |
| T03 | Backend availability | GET /api/health/ready via all entries | 200, DB ok |
| T04 | Platform health | GET /api/platform/overview | real cluster + controller data, peer reachable, overall healthy |
| T05 | Pod failure recovery | delete a backend pod | 2/2 Ready, verification event |
| T06 | Replica recovery | scale frontend to 0 | controller restores 2, action + verification events |
| T07 | Health-check failure | inject fail-health into one pod (port-forward) | liveness 503 → container restart → Ready; site keeps serving |
| T08 | Container crash | SIGTERM PID 1 in a container | restartCount +1, Ready |
| T09 | Monitoring + alerting | targets/rules; crashing release → alert → webhook; rollback | targets up, NexusPodsNotReady fires and is stored, site stays up |
| T10 | Site connectivity | CoreDNS names from both sites, peer status, GSLB header | WAN IPs, reachable, served by site-a |
| T11 | Site failover (disruptive) | stop site-a node; restore | GSLB → site-b, site-b promoted; fail-back and demotion |
| T12 | Partition (disruptive) | disconnect site-b from WAN; heal | peer unreachable, NexusSiteUnreachable, no user impact, recovery |
| T13 | Rebuild | `rebuild.sh --yes` | exit 0, verify passes |

Each record stores objective, procedure, expected and actual result with timings; see `tests/results/*.jsonl`.

The e2e suite needs an administrator per site. It uses `NEXUS_ADMIN_USER` / `NEXUS_ADMIN_PASSWORD` if set,
otherwise it initialises a fresh site with a generated `e2e-admin` account whose credentials are stored only in
`.secrets/e2e-admin.json`.

## Observations from the recorded runs

* **First T13 attempt failed** on network errors while downloading build dependencies (pip "Connection
  broken", Docker Hub "connection reset by peer"). This exposed a real bug: a failed `docker build` didn't
  stop `deploy.sh`. Builds are now retried 3 times with a timeout and abort on failure. The second attempt
  passed in 865 s. Both records are kept in `tests/results/`.
* **First T05 run failed**: Kubernetes replaced the pod faster than one 10 s controller loop, so the controller
  never saw the deployment degraded. The controller now records pod replacements and container restarts that
  happen between loops (`pod_replaced`, `container_restart`).
* **The first deployment caused an unnecessary rolling restart**, because the controller treated starting pods
  as a failing endpoint. Fixed with a cold-start warm-up (4× threshold until the endpoint has answered once).
* T07/T09 failed once on test timing (port-forward not yet open; a scrape target briefly down after T08's
  restart) and were fixed to wait for the condition.
* In the full run, T09 reports the alert firing after 1 s: `NexusPodsNotReady` was probably already active
  from the pod T08 had just restarted. The standalone runs measured 20–33 s.
* During T12 the partitioned standby (Site B) promoted itself, because it could no longer see Site A, and
  demoted after the link healed. This is the documented split-brain behaviour with independent databases.
* The standalone frontend build appears as SKIPPED in the latest unit run, because Node.js was removed from
  the VM to free disk. The frontend type-check and build ran inside Docker during the T13 rebuild, and in the
  first unit run.
