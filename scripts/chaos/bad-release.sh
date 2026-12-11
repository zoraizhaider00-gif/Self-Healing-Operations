#!/usr/bin/env bash
# bad-release.sh <site> [--undo] - roll out a backend revision that crashes on
# start (NEXUS_SIMULATE_STARTUP_FAILURE). Shows: rolling update keeps the old
# pods serving (maxUnavailable=0), the crash-looping pod is detected, the
# controller's action budget prevents an endless delete loop and escalates.
# --undo rolls back to the previous revision.
. "$(dirname "$0")/../lib/common.sh"
SITE="${1:-site-a}"
require_cmd kubectl
if [[ "${2:-}" == "--undo" ]]; then
  log "Rolling back nexus-backend at $SITE"
  kc "$SITE" -n nexus set env deploy/nexus-backend NEXUS_SIMULATE_STARTUP_FAILURE- >/dev/null
  kc "$SITE" -n nexus rollout status deploy/nexus-backend --timeout=180s
  ok "Rolled back"
else
  log "Rolling out a broken backend revision at $SITE"
  kc "$SITE" -n nexus set env deploy/nexus-backend NEXUS_SIMULATE_STARTUP_FAILURE=true >/dev/null
  log "Old pods keep serving. Undo with: $0 $SITE --undo"
fi
