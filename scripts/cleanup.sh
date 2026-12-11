#!/usr/bin/env bash
# cleanup.sh - destroy the environment created by setup.sh.
#
# Removes: both k3d clusters, the GSLB container, the nexus Docker networks.
# Keeps (unless asked): built images (--purge-images), secrets (--purge-secrets),
# backups/ (never deleted by this script).
# Asks for confirmation unless --yes is given.
. "$(dirname "$0")/lib/common.sh"

PURGE_IMAGES=0; PURGE_SECRETS=0
for a in "$@"; do
  case "$a" in
    --purge-images) PURGE_IMAGES=1 ;;
    --purge-secrets) PURGE_SECRETS=1 ;;
    -y|--yes) export ASSUME_YES=1 ;;
    -h|--help) sed -n 2,8p "$0"; exit 0 ;;
    *) die "Unknown option: $a" ;;
  esac
done
require_cmd k3d
require_docker

step "The following will be DELETED"
for s in site-a site-b; do cluster_exists "$s" && echo "  - k3d cluster $s (all workloads and site data volumes)"; done
docker inspect nexus-gslb >/dev/null 2>&1 && echo "  - container nexus-gslb"
for n in "$WAN_NETWORK" "$SITE_A_LAN_NETWORK" "$SITE_B_LAN_NETWORK"; do
  docker network inspect "$n" >/dev/null 2>&1 && echo "  - docker network $n"
done
[[ $PURGE_IMAGES == 1 ]] && echo "  - images nexus/backend nexus/frontend nexus/selfheal"
[[ $PURGE_SECRETS == 1 ]] && echo "  - generated secrets in .secrets/ (sessions and encrypted settings become unreadable)"
echo "  (backups/ is kept)"
confirm "Proceed?" || die "Aborted by user." 1

for s in site-a site-b; do
  if cluster_exists "$s"; then k3d cluster delete "$s" >/dev/null && ok "cluster $s deleted"; fi
done
if docker inspect nexus-gslb >/dev/null 2>&1; then docker rm -f nexus-gslb >/dev/null && ok "nexus-gslb removed"; fi
for n in "$WAN_NETWORK" "$SITE_A_LAN_NETWORK" "$SITE_B_LAN_NETWORK"; do
  if docker network inspect "$n" >/dev/null 2>&1; then docker network rm "$n" >/dev/null && ok "network $n removed"; fi
done
if [[ $PURGE_IMAGES == 1 ]]; then
  docker images --format '{{.Repository}}:{{.Tag}}' | grep '^nexus/' | xargs -r docker rmi >/dev/null && ok "images removed"
fi
if [[ $PURGE_SECRETS == 1 ]]; then rm -rf "$SECRETS_DIR" && ok "secrets removed"; fi
rm -f "$STATE_DIR"/k3d-*.yaml "$STATE_DIR/sites"
ok "Cleanup complete"
