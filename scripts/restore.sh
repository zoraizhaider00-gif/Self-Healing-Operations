#!/usr/bin/env bash
# restore.sh - restore a SQLite snapshot (from backup.sh) into a site.
#
#   --site <site-a|site-b>   target site (required)
#   --file <path>            snapshot file (default: newest in backups/)
#   --yes                    skip confirmation
#
# Verifies the checksum, copies the file into a backend pod, replaces the live
# database through SQLite's backup API (atomic for readers), then performs a
# rolling restart of the backend Deployment.
. "$(dirname "$0")/lib/common.sh"

SITE=""; FILE=""
while (($#)); do
  case "$1" in
    --site) SITE="$2"; shift ;;
    --file) FILE="$2"; shift ;;
    -y|--yes) export ASSUME_YES=1 ;;
    -h|--help) sed -n 2,11p "$0"; exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
  shift
done
[[ -n "$SITE" ]] || die "--site is required"
require_cmd kubectl sha256sum
if [[ -z "$FILE" ]]; then
  FILE=$(ls -1t "$REPO_ROOT"/backups/*/*.db 2>/dev/null | head -1)
  [[ -n "$FILE" ]] || die "No backups found in backups/"
fi
[[ -f "$FILE" ]] || die "Snapshot not found: $FILE"
sums="$(dirname "$FILE")/SHA256SUMS"
if [[ -f "$sums" ]]; then
  (cd "$(dirname "$FILE")" && grep " $(basename "$FILE")\$" SHA256SUMS | sha256sum -c - >/dev/null) || die "Checksum mismatch for $FILE"
  ok "checksum verified"
else
  warn "No SHA256SUMS next to $FILE - skipping checksum verification"
fi

confirm "Replace the live database at $SITE with $(basename "$FILE")? Current data at $SITE will be overwritten." \
  || die "Aborted." 1

pod=$(kc "$SITE" -n nexus get pods -l app.kubernetes.io/name=nexus-backend \
      --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
[[ -n "$pod" ]] || die "No running backend pod at $SITE"
step "Restoring into $SITE via pod $pod"
kc "$SITE" -n nexus exec -i "$pod" -c api -- sh -c 'cat > /tmp/nexus-restore.db' < "$FILE"
kc "$SITE" -n nexus exec "$pod" -c api -- python -c '
import sqlite3, sys
src = sqlite3.connect("/tmp/nexus-restore.db")
if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
    sys.exit("snapshot failed integrity_check")
dst = sqlite3.connect("/data/nexus_ad.db", timeout=30)
src.backup(dst)
dst.close(); src.close()
'
kc "$SITE" -n nexus exec "$pod" -c api -- rm -f /tmp/nexus-restore.db
kc "$SITE" -n nexus rollout restart deploy/nexus-backend >/dev/null
kc "$SITE" -n nexus rollout status deploy/nexus-backend --timeout=180s >/dev/null
ok "Restore complete at $SITE"
