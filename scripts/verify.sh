#!/usr/bin/env bash
# verify.sh - non-destructive verification of a deployed environment.
#   1. health-check.sh (clusters, workloads, endpoints, monitoring, GSLB)
#   2. read-only end-to-end tests T01-T04 and T10 (deployment, frontend,
#      backend, platform health, inter-site connectivity)
# Exit code 0 only if everything passes.
. "$(dirname "$0")/lib/common.sh"
trap - ERR
step "Waiting for all endpoints to settle"
wait_for 180 "GSLB answers /api/health" curl -fsS -m 4 "http://localhost:${GSLB_HTTP_PORT}/api/health" || true
wait_for 180 "Prometheus ready" curl -fsS -m 4 "http://localhost:${PROMETHEUS_HOST_PORT}/-/ready" || true
"$REPO_ROOT/scripts/health-check.sh"; hc=$?
"$REPO_ROOT/tests/e2e/run_all.sh" --only T01,T02,T03,T04,T10; e2e=$?
if [[ $hc == 0 && $e2e == 0 ]]; then ok "Verification passed"; exit 0; fi
err "Verification failed (health-check=$hc, e2e=$e2e)"; exit 1
