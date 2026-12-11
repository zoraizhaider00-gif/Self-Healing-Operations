#!/usr/bin/env bash
# partition.sh [site] [--heal] - cut a site off the inter-site WAN (Docker
# network disconnect) while it keeps running: a network partition. Only the
# lab's Docker networks are touched, never the host's network settings.
. "$(dirname "$0")/../lib/common.sh"
SITE="${1:-site-a}"; node="k3d-$SITE-server-0"; ip=$(site_var "$SITE" WAN_IP)
require_docker
if [[ "${2:-}" == "--heal" ]]; then
  docker network connect --ip "$ip" "$WAN_NETWORK" "$node" && ok "$SITE reconnected to $WAN_NETWORK ($ip)"
else
  confirm "Disconnect $SITE from $WAN_NETWORK (simulated WAN partition)?" || die "Aborted." 1
  docker network disconnect "$WAN_NETWORK" "$node" && ok "$SITE partitioned. Heal with: $0 $SITE --heal"
fi
