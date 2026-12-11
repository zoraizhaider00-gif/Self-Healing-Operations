#!/usr/bin/env bash
# site-outage.sh <site> [--restore] - stop (or start) the site's node
# container: a complete simulated site failure. The GSLB fails traffic over
# and, if the primary fails, the standby controller promotes Site B.
. "$(dirname "$0")/../lib/common.sh"
SITE="${1:-site-a}"; node="k3d-$SITE-server-0"
require_docker
if [[ "${2:-}" == "--restore" ]]; then
  docker start "$node" >/dev/null && ok "$node started; k3s and workloads recover automatically (~30-90 s)"
  # Docker may not keep the static WAN IP across restarts on every version
  ip=$(site_var "$SITE" WAN_IP)
  cur=$(docker inspect -f "{{with index .NetworkSettings.Networks \"$WAN_NETWORK\"}}{{.IPAddress}}{{end}}" "$node")
  if [[ "$cur" != "$ip" ]]; then
    [[ -n "$cur" ]] && docker network disconnect "$WAN_NETWORK" "$node"
    docker network connect --ip "$ip" "$WAN_NETWORK" "$node" && ok "WAN address $ip restored"
  fi
else
  confirm "Stop $node (simulated outage of $SITE)?" || die "Aborted." 1
  docker stop "$node" >/dev/null && ok "$node stopped. Restore with: $0 $SITE --restore"
fi
