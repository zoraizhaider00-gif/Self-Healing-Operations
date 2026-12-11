#!/usr/bin/env bash
# kill-pod.sh <site> [deployment] - delete one pod (simulated pod failure).
# Recovery: ReplicaSet recreates it; the controller times the recovery.
. "$(dirname "$0")/../lib/common.sh"
SITE="${1:-site-a}"; DEP="${2:-nexus-backend}"
require_cmd kubectl
pod=$(kc "$SITE" -n nexus get pods -l "app.kubernetes.io/name=$DEP" -o jsonpath='{.items[0].metadata.name}')
[[ -n "$pod" ]] || die "No pod for $DEP at $SITE"
log "Deleting pod $pod at $SITE (simulated pod failure)"
kc "$SITE" -n nexus delete pod "$pod" --wait=false
log "Watch: kubectl --context $(ctx "$SITE") -n nexus get pods -w"
