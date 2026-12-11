#!/usr/bin/env bash
# kill-container.sh <site> - terminate the backend process inside one container
# (simulated application crash; SIGTERM because the kernel ignores SIGKILL
# sent to a namespace init from inside). Recovery: kubelet restarts it.
. "$(dirname "$0")/../lib/common.sh"
SITE="${1:-site-a}"
require_cmd kubectl
pod=$(kc "$SITE" -n nexus get pods -l app.kubernetes.io/name=nexus-backend -o jsonpath='{.items[0].metadata.name}')
before=$(kc "$SITE" -n nexus get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
log "Sending SIGTERM to the app process (PID 1) in $pod (restartCount=$before)"
kc "$SITE" -n nexus exec "$pod" -c api -- python -c "import os,signal; os.kill(1, signal.SIGTERM)" || true
log "Container will be restarted by kubelet; restartCount will become $((before + 1))."
