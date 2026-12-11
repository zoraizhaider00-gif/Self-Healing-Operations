#!/usr/bin/env bash
# health-check.sh - one-screen health summary of the whole platform.
# Read-only. Exit code: 0 healthy, 1 degraded, 2 prerequisites missing.
# Use --json for machine-readable output (e.g. from cron).
. "$(dirname "$0")/lib/common.sh"
trap - ERR
set +e

JSON=0; [[ "${1:-}" == "--json" ]] && JSON=1
require_cmd kubectl curl
mapfile -t SITES < <(cat "$STATE_DIR/sites" 2>/dev/null || printf 'site-a\nsite-b\n')
declare -A R
bad=0
check() { # name, command...
  local name="$1"; shift
  if "$@" >/dev/null 2>&1; then R[$name]=ok; else R[$name]=FAIL; bad=1; fi
}
http_ok() { curl -fsS -m 4 "$1" >/dev/null; }
deploy_ready() { # site deploy
  local r d
  r=$(kc "$1" -n nexus get deploy "$2" -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
  d=$(kc "$1" -n nexus get deploy "$2" -o jsonpath='{.spec.replicas}' 2>/dev/null)
  [[ -n "$d" && "${r:-0}" -ge "$d" && "$d" -gt 0 ]]
}

check "gslb.http"  http_ok "http://localhost:${GSLB_HTTP_PORT}/api/health"
for s in "${SITES[@]}"; do
  check "$s.node"      bash -c "kubectl --context $(ctx "$s") get nodes --no-headers | grep -qw Ready"
  for d in nexus-backend nexus-frontend nexus-selfheal; do check "$s.$d" deploy_ready "$s" "$d"; done
  check "$s.http"      http_ok "http://localhost:$(site_var "$s" HTTP_PORT)/api/health/ready"
done
check "monitoring.prometheus"   http_ok "http://localhost:${PROMETHEUS_HOST_PORT}/-/ready"
check "monitoring.alertmanager" http_ok "http://localhost:${ALERTMANAGER_HOST_PORT}/-/ready"
served=$(curl -fsS -m 4 -o /dev/null -D - "http://localhost:${GSLB_HTTP_PORT}/api/health" 2>/dev/null | awk -F': ' 'tolower($1)=="x-nexus-served-by"{print $2}' | tr -d '\r')
firing=$(curl -fsS -m 4 "http://localhost:${PROMETHEUS_HOST_PORT}/api/v1/alerts" 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);print(sum(1 for a in d['data']['alerts'] if a['state']=='firing'))" 2>/dev/null || echo "n/a")

if [[ $JSON == 1 ]]; then
  { printf '{"healthy":%s,"served_by":"%s","firing_alerts":"%s","checks":{' "$([[ $bad == 0 ]] && echo true || echo false)" "$served" "$firing"
    first=1; for k in "${!R[@]}"; do [[ $first == 1 ]] || printf ','; first=0; printf '"%s":"%s"' "$k" "${R[$k]}"; done
    printf '}}\n'; }
else
  printf '\n%-32s %s\n' "CHECK" "RESULT"
  for k in $(printf '%s\n' "${!R[@]}" | sort); do
    if [[ ${R[$k]} == ok ]]; then c=$C_GREEN; else c=$C_RED; fi
    printf '%-32s %s%s%s\n' "$k" "$c" "${R[$k]}" "$C_RESET"
  done
  printf '\nGSLB currently serving from: %s\nFiring alerts: %s\n' "${served:-unknown}" "$firing"
  [[ $bad == 0 ]] && ok "Platform healthy" || warn "Platform degraded"
fi
exit $bad
