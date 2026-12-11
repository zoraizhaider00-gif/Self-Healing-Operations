#!/usr/bin/env bash
# rebuild.sh - destroy and rebuild the whole environment from the repository,
# then verify it. Demonstrates that the platform is fully reproducible.
#
#   1. optional backup of Site A data (--backup)
#   2. cleanup.sh   (clusters, GSLB, networks; secrets and images kept)
#   3. setup.sh     (networks, clusters, GSLB, build, deploy)
#   4. optional restore of that backup into both sites (--backup)
#   5. verify.sh
# Total time is printed at the end (the "time to rebuild" metric).
. "$(dirname "$0")/lib/common.sh"

BACKUP=0; ARGS=()
for a in "$@"; do
  case "$a" in
    --backup) BACKUP=1 ;;
    -y|--yes) export ASSUME_YES=1 ;;
    --site-a-only) ARGS+=("$a") ;;
    -h|--help) sed -n 2,11p "$0"; exit 0 ;;
    *) die "Unknown option: $a" ;;
  esac
done
start=$(date +%s)
confirm "Rebuild destroys both clusters and recreates them from code. Continue?" || die "Aborted." 1
export ASSUME_YES=1

snapshot=""
if [[ $BACKUP == 1 ]] && cluster_exists site-a; then
  step "Backing up Site A data before rebuild"
  snapshot=$("$REPO_ROOT/scripts/backup.sh" --site site-a --print-path | tail -1)
fi
"$REPO_ROOT/scripts/cleanup.sh" --yes
"$REPO_ROOT/scripts/setup.sh" "${ARGS[@]}"
if [[ -n "$snapshot" ]]; then
  step "Restoring data snapshot $snapshot"
  "$REPO_ROOT/scripts/restore.sh" --site site-a --file "$snapshot" --yes
  [[ " ${ARGS[*]} " == *" --site-a-only "* ]] || "$REPO_ROOT/scripts/restore.sh" --site site-b --file "$snapshot" --yes
fi
"$REPO_ROOT/scripts/verify.sh"
ok "Rebuild finished in $(( $(date +%s) - start )) seconds"
