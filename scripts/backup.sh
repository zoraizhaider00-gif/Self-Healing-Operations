#!/usr/bin/env bash
# backup.sh - consistent online backup of a site's SQLite database.
#
# Uses SQLite's online backup API inside a running backend pod (safe while
# the application is serving), streams the snapshot to backups/<timestamp>/
# and writes a SHA-256 checksum. Read-only for the cluster.
#
#   --site <site-a|site-b>   (default site-a)
#   --replicate              also restore the snapshot into the other site
#                            (asynchronous DR sync; asks for confirmation)
#   --print-path             print the snapshot path as the last line
. "$(dirname "$0")/lib/common.sh"

SITE=site-a; REPLICATE=0; PRINT=0
while (($#)); do
  case "$1" in
    --site) SITE="$2"; shift ;;
    --replicate) REPLICATE=1 ;;
    --print-path) PRINT=1 ;;
    -y|--yes) export ASSUME_YES=1 ;;
    -h|--help) sed -n 2,12p "$0"; exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
  shift
done
require_cmd kubectl sha256sum

pod=$(kc "$SITE" -n nexus get pods -l app.kubernetes.io/name=nexus-backend \
      --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
[[ -n "$pod" ]] || die "No running backend pod at $SITE"

ts=$(date +%Y%m%d-%H%M%S)
dir="$REPO_ROOT/backups/$ts"
mkdir -p "$dir"
out="$dir/$SITE-nexus_ad.db"
step "Backing up $SITE database from pod $pod"
kc "$SITE" -n nexus exec "$pod" -c api -- python -c '
import sqlite3, sys
src = sqlite3.connect("/data/nexus_ad.db")
dst = sqlite3.connect("/tmp/nexus-backup.db")
src.backup(dst)
dst.close(); src.close()
ok = sqlite3.connect("/tmp/nexus-backup.db").execute("PRAGMA integrity_check").fetchone()[0]
sys.exit(0 if ok == "ok" else 3)
'
kc "$SITE" -n nexus exec "$pod" -c api -- cat /tmp/nexus-backup.db > "$out"
kc "$SITE" -n nexus exec "$pod" -c api -- rm -f /tmp/nexus-backup.db
(cd "$dir" && sha256sum "$(basename "$out")" > SHA256SUMS)
size=$(du -h "$out" | cut -f1)
ok "Snapshot written: backups/$ts/$(basename "$out") ($size, integrity_check ok)"

if [[ $REPLICATE == 1 ]]; then
  other=site-b; [[ "$SITE" == site-b ]] && other=site-a
  "$REPO_ROOT/scripts/restore.sh" --site "$other" --file "$out"
fi
[[ $PRINT == 1 ]] && echo "$out"
exit 0
