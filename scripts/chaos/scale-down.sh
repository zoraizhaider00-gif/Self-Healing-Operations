#!/usr/bin/env bash
# scale-down.sh <site> [deployment] [replicas] - reduce replicas below the
# self-healing floor (simulated operator error). Kubernetes treats this as the
# new desired state; the self-healing controller restores the floor.
. "$(dirname "$0")/../lib/common.sh"
SITE="${1:-site-a}"; DEP="${2:-nexus-frontend}"; N="${3:-0}"
require_cmd kubectl
log "Scaling $DEP at $SITE to $N replicas"
kc "$SITE" -n nexus scale deploy "$DEP" --replicas="$N"
log "Watch the controller restore it: kubectl --context $(ctx "$SITE") -n nexus get deploy $DEP -w"
