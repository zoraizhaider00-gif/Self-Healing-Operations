#!/usr/bin/env bash
# run_all.sh - end-to-end tests against the running two-site platform.
#
# Every test records objective, procedure, expected result, the ACTUAL
# observed result and PASS/FAIL into tests/results/<timestamp>.jsonl, and
# docs/TEST_RESULTS.md is regenerated from those records. Nothing is
# reported as passed unless the assertion was executed and succeeded.
#
#   ./tests/e2e/run_all.sh                     non-disruptive + self-healing tests
#   ./tests/e2e/run_all.sh --disruptive        + site outage and WAN partition
#   ./tests/e2e/run_all.sh --rebuild           + full destroy/rebuild (slow)
#   ./tests/e2e/run_all.sh --only T05,T06      selected tests
. "$(dirname "$0")/../../scripts/lib/common.sh"
. "$REPO_ROOT/tests/e2e/lib.sh"
trap - ERR
set +e

DISRUPTIVE=0; REBUILD=0; ONLY=""
while (($#)); do
  case "$1" in
    --disruptive) DISRUPTIVE=1 ;;
    --rebuild) REBUILD=1 ;;
    --only) ONLY="$2"; shift ;;
    -h|--help) sed -n 2,13p "$0"; exit 0 ;;
  esac
  shift
done
require_cmd kubectl curl python3 docker

A="http://localhost:${SITE_A_HTTP_PORT}"
B="http://localhost:${SITE_B_HTTP_PORT}"
G="http://localhost:${GSLB_HTTP_PORT}"
P="http://localhost:${PROMETHEUS_HOST_PORT}"
mkdir -p "$REPO_ROOT/tests/results"
RUN_ID=$(date +%Y%m%d-%H%M%S)
RESULTS="$REPO_ROOT/tests/results/$RUN_ID.jsonl"
PASSED=0; FAILED=0; SKIPPED=0

record() { # id status title objective procedure expected actual duration
  python3 - "$RESULTS" "$@" <<'PY'
import json, sys, datetime
f, tid, status, title, obj, proc, exp, act, dur = sys.argv[1:10]
with open(f, "a") as fh:
    fh.write(json.dumps({"id": tid, "status": status, "title": title, "objective": obj, "procedure": proc,
                         "expected": exp, "actual": act, "duration_s": int(dur),
                         "timestamp": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
PY
}

run_test() { # id title objective procedure expected function
  local id="$1" title="$2" obj="$3" proc="$4" exp="$5" fn="$6"
  if [[ -n "$ONLY" && ",$ONLY," != *",$id,"* ]]; then return; fi
  step "$id $title"
  ACTUAL=""
  local t0; t0=$(date +%s)
  if "$fn"; then st=PASS; PASSED=$((PASSED+1)); ok "$id PASS - $ACTUAL"
  elif [[ $? == 77 ]]; then st=SKIPPED; SKIPPED=$((SKIPPED+1)); warn "$id SKIPPED - $ACTUAL"
  else st=FAIL; FAILED=$((FAILED+1)); err "$id FAIL - $ACTUAL"; fi
  record "$id" "$st" "$title" "$obj" "$proc" "$exp" "$ACTUAL" "$(( $(date +%s) - t0 ))"
}

events_since() { # site-base token since_iso condition -> count of matching events
  api "$1" "$2" "/api/platform/events?limit=200" | python3 -c "
import json,sys
items=json.load(sys.stdin)['items']
print(sum(1 for e in items if e['timestamp']>='$3' and e['condition']=='$4' and e['kind']=='$5' and e['status']=='$6'))"
}
utc_now() { date -u +%Y-%m-%dT%H:%M:%S; }

export -f api pyq served_by events_since kc ctx
export SECRETS_DIR GSLB_HTTP_PORT
TOKEN_A=$(get_token "$A" 2>/dev/null) || TOKEN_A=""
export TOKEN_A

# ----------------------------------------------------------------- tests
t01() {
  local out bad=0 s d
  for s in site-a site-b; do
    for d in nexus-backend nexus-frontend nexus-selfheal; do
      r=$(ready_replicas "$s" "$d"); w=$(spec_replicas "$s" "$d")
      out+="$s/$d $r/$w; "
      [[ -n "$w" && "$r" -ge "$w" && "$w" -gt 0 ]] || bad=1
    done
  done
  np=$(kc site-a -n nexus get networkpolicy --no-headers 2>/dev/null | wc -l)
  pdb=$(kc site-a -n nexus get pdb --no-headers 2>/dev/null | wc -l)
  ACTUAL="${out}networkpolicies=$np pdbs=$pdb"
  [[ $bad == 0 && $np -ge 4 && $pdb -ge 2 ]]
}
t02() {
  local codes="" bad=0
  for u in "$G" "$A" "$B"; do
    c=$(curl -s -m 5 -o /tmp/nexus-e2e-index.html -w '%{http_code}' "$u/")
    grep -q 'id="root"' /tmp/nexus-e2e-index.html 2>/dev/null || bad=1
    codes+="$u/ -> $c; "
    [[ "$c" == 200 ]] || bad=1
  done
  ACTUAL="$codes"
  [[ $bad == 0 ]]
}
t03() {
  local res="" bad=0
  for u in "$G" "$A" "$B"; do
    body=$(curl -fsS -m 5 "$u/api/health/ready") || bad=1
    site=$(echo "$body" | pyq "d.get('pod','?')" 2>/dev/null)
    res+="$u ready (pod $site); "
  done
  ACTUAL="$res"
  [[ $bad == 0 ]]
}
t04() {
  [[ -n "$TOKEN_A" ]] || TOKEN_A=$(get_token "$A") || { ACTUAL="cannot authenticate at site-a"; return 1; }
  ov=$(api "$A" "$TOKEN_A" /api/platform/overview) || { ACTUAL="overview request failed"; return 1; }
  ACTUAL=$(echo "$ov" | pyq "f\"overall={d['overall_status']} local={d['local_site']['status']} cluster_api={d['local_site']['cluster']['available']} controller={d['local_site']['controller'].get('available')} peer_reachable={d['peer_site']['reachable']} pods_ready={d['local_site']['cluster'].get('totals',{}).get('pods_ready')}/{d['local_site']['cluster'].get('totals',{}).get('pods')}\"")
  echo "$ov" | pyq "d['local_site']['cluster']['available'] and d['local_site']['controller'].get('available') and d['peer_site']['reachable'] and d['overall_status']=='healthy'" | grep -q True
}
t05() {
  local since; since=$(utc_now)
  old=$(kc site-a -n nexus get pods -l app.kubernetes.io/name=nexus-backend -o jsonpath='{.items[0].metadata.name}')
  t0=$(date +%s)
  kc site-a -n nexus delete pod "$old" --wait=false >/dev/null
  sleep 3
  poll 120 bash -c "[[ \$(kubectl --context k3d-site-a -n nexus get deploy nexus-backend -o jsonpath='{.status.readyReplicas}') -ge 2 ]] && ! kubectl --context k3d-site-a -n nexus get pod $old >/dev/null 2>&1"
  rc=$?; rec=$(( $(date +%s) - t0 ))
  # Either rule may record it: pod_replaced (replacement seen between loops)
  # or replicas_degraded (deployment observed below desired).
  poll 40 bash -c "[[ \$(( \$(events_since '$A' '$TOKEN_A' '$since' pod_replaced verification succeeded) + \$(events_since '$A' '$TOKEN_A' '$since' replicas_degraded verification succeeded) )) -ge 1 ]]"
  ev=$(( $(events_since "$A" "$TOKEN_A" "$since" pod_replaced verification succeeded) + $(events_since "$A" "$TOKEN_A" "$since" replicas_degraded verification succeeded) ))
  ACTUAL="deleted $old; 2/2 ready again after ${rec}s; controller recorded native-recovery verification events: $ev"
  [[ $rc == 0 && $ev -ge 1 ]]
}
t06() {
  local since; since=$(utc_now)
  kc site-a -n nexus scale deploy nexus-frontend --replicas=0 >/dev/null
  t0=$(date +%s)
  poll 90 bash -c "[[ \$(kubectl --context k3d-site-a -n nexus get deploy nexus-frontend -o jsonpath='{.spec.replicas}') -ge 2 ]]"
  rc1=$?; t_scale=$(( $(date +%s) - t0 ))
  poll 120 bash -c "[[ \$(kubectl --context k3d-site-a -n nexus get deploy nexus-frontend -o jsonpath='{.status.readyReplicas}') -ge 2 ]]"
  rc2=$?; t_ready=$(( $(date +%s) - t0 ))
  poll 40 bash -c "[[ \$(events_since '$A' '$TOKEN_A' '$since' replica_reduction verification succeeded) -ge 1 ]]"
  act=$(events_since "$A" "$TOKEN_A" "$since" replica_reduction action succeeded)
  ver=$(events_since "$A" "$TOKEN_A" "$since" replica_reduction verification succeeded)
  ACTUAL="scaled to 0; controller restored spec.replicas=2 after ${t_scale}s, 2/2 ready after ${t_ready}s; action events=$act verification events=$ver"
  [[ $rc1 == 0 && $rc2 == 0 && $act -ge 1 && $ver -ge 1 ]]
}
t07() {
  # Inject the fault directly into one pod (port-forward avoids the Service
  # picking a different pod) and watch liveness restart it.
  pod=$(kc site-a -n nexus get pods -l app.kubernetes.io/name=nexus-backend -o jsonpath='{.items[0].metadata.name}')
  before=$(kc site-a -n nexus get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
  kc site-a -n nexus port-forward "pod/$pod" 18000:8000 >/dev/null 2>&1 &
  pf=$!
  poll 30 curl -s -m 2 -o /dev/null http://127.0.0.1:18000/api/health/live   # wait until the tunnel is up
  code=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $TOKEN_A" http://127.0.0.1:18000/api/platform/chaos/fail-health)
  live=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:18000/api/health/live)
  kill $pf 2>/dev/null; wait $pf 2>/dev/null
  t0=$(date +%s)
  poll 120 bash -c "[[ \$(kubectl --context k3d-site-a -n nexus get pod $pod -o jsonpath='{.status.containerStatuses[0].restartCount}') -gt $before ]]"
  rc1=$?; t_restart=$(( $(date +%s) - t0 ))
  poll 90 bash -c "[[ \$(kubectl --context k3d-site-a -n nexus get pod $pod -o jsonpath='{.status.containerStatuses[0].ready}') == true ]]"
  rc2=$?
  after=$(kc site-a -n nexus get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
  svc=$(curl -s -m 5 -o /dev/null -w '%{http_code}' "$A/api/health/ready")
  ACTUAL="fault injected into $pod (HTTP $code, liveness then $live); restartCount $before->$after after ${t_restart}s; pod Ready again; site endpoint HTTP $svc during/after"
  [[ "$code" == 200 && "$live" == 503 && $rc1 == 0 && $rc2 == 0 && "$svc" == 200 ]]
}
t08() {
  pod=$(kc site-a -n nexus get pods -l app.kubernetes.io/name=nexus-backend -o jsonpath='{.items[1].metadata.name}')
  before=$(kc site-a -n nexus get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
  kc site-a -n nexus exec "$pod" -c api -- python -c "import os,signal; os.kill(1, signal.SIGTERM)" >/dev/null 2>&1
  t0=$(date +%s)
  poll 90 bash -c "[[ \$(kubectl --context k3d-site-a -n nexus get pod $pod -o jsonpath='{.status.containerStatuses[0].restartCount}') -gt $before && \$(kubectl --context k3d-site-a -n nexus get pod $pod -o jsonpath='{.status.containerStatuses[0].ready}') == true ]]"
  rc=$?
  after=$(kc site-a -n nexus get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}')
  ACTUAL="terminated app process in $pod; restartCount $before->$after; Ready again after $(( $(date +%s) - t0 ))s"
  [[ $rc == 0 ]]
}
t09() {
  local since; since=$(utc_now)
  # targets can be briefly down right after earlier tests restarted pods
  poll 90 bash -c "curl -fsS -m 5 '$P/api/v1/targets?state=active' | python3 -c \"import json,sys; t=json.load(sys.stdin)['data']['activeTargets']; sys.exit(0 if t and all(x['health']=='up' for x in t) else 1)\""
  targets=$(curl -fsS -m 5 "$P/api/v1/targets?state=active" | pyq "' '.join(sorted(set(f\"{t['labels']['job']}:{t['health']}\" for t in d['data']['activeTargets'])))")
  rules=$(curl -fsS -m 5 "$P/api/v1/rules" | pyq "sum(len(g['rules']) for g in d['data']['groups'])")
  "$REPO_ROOT/scripts/chaos/bad-release.sh" site-a >/dev/null
  t0=$(date +%s)
  poll 180 bash -c "curl -fsS -m 5 '$P/api/v1/alerts' | python3 -c \"import json,sys; d=json.load(sys.stdin); sys.exit(0 if any(a['labels']['alertname']=='NexusPodsNotReady' and a['state']=='firing' for a in d['data']['alerts']) else 1)\""
  rc1=$?; t_fire=$(( $(date +%s) - t0 ))
  poll 90 bash -c "api '$A' '$TOKEN_A' /api/platform/overview | python3 -c \"import json,sys; d=json.load(sys.stdin); sys.exit(0 if any(a['alertname']=='NexusPodsNotReady' for a in d['alert_history']) else 1)\""
  rc2=$?
  served=$(curl -s -m 5 -o /dev/null -w '%{http_code}' "$A/api/health/ready")
  crash=$(events_since "$A" "$TOKEN_A" "$since" crashloop detection detected)
  "$REPO_ROOT/scripts/chaos/bad-release.sh" site-a --undo >/dev/null
  ACTUAL="targets: $targets; $rules alert rules loaded; bad release -> NexusPodsNotReady firing after ${t_fire}s; Alertmanager webhook stored=$([[ $rc2 == 0 ]] && echo yes || echo no); site stayed available (HTTP $served); crashloop detections=$crash; rolled back"
  [[ $rc1 == 0 && $rc2 == 0 && "$served" == 200 && "$targets" != *":down"* ]]
}
t10() {
  ip=$(kc site-a -n nexus exec deploy/nexus-backend -c api -- python -c "import socket;print(socket.gethostbyname('site-b.${DNS_ZONE}'))" 2>/dev/null)
  ipb=$(kc site-b -n nexus exec deploy/nexus-backend -c api -- python -c "import socket;print(socket.gethostbyname('site-a.${DNS_ZONE}'))" 2>/dev/null)
  peer=$(api "$A" "$TOKEN_A" /api/platform/overview | pyq "f\"{d['peer_site'].get('name')} reachable={d['peer_site']['reachable']} latency={d['peer_site'].get('latency_ms')}ms status={d['peer_site'].get('status')}\"")
  sb=$(served_by)
  ACTUAL="DNS site-a->site-b.${DNS_ZONE}=$ip, site-b->site-a.${DNS_ZONE}=$ipb; peer: $peer; GSLB serving from $sb"
  [[ "$ip" == "$SITE_B_WAN_IP" && "$ipb" == "$SITE_A_WAN_IP" && "$peer" == *"reachable=True"* && "$sb" == "site-a" ]]
}
t11() {
  [[ $DISRUPTIVE == 1 ]] || { ACTUAL="not run (requires --disruptive)"; return 77; }
  local since; since=$(utc_now)
  TOKEN_B=$(get_token "$B") || { ACTUAL="cannot authenticate at site-b"; return 1; }
  ASSUME_YES=1 "$REPO_ROOT/scripts/chaos/site-outage.sh" site-a >/dev/null
  t0=$(date +%s)
  poll 60 bash -c "[[ \$(served_by) == site-b ]]"; rc1=$?; t_fail=$(( $(date +%s) - t0 ))
  code=$(curl -s -m 5 -o /dev/null -w '%{http_code}' "$G/api/health")
  poll 120 bash -c "[[ \$(kubectl --context k3d-site-b -n nexus get deploy nexus-backend -o jsonpath='{.spec.replicas}') -ge 2 ]]"; rc2=$?; t_promo=$(( $(date +%s) - t0 ))
  "$REPO_ROOT/scripts/chaos/site-outage.sh" site-a --restore >/dev/null
  t1=$(date +%s)
  poll 240 bash -c "[[ \$(served_by) == site-a ]]"; rc3=$?; t_back=$(( $(date +%s) - t1 ))
  poll 120 bash -c "[[ \$(kubectl --context k3d-site-b -n nexus get deploy nexus-backend -o jsonpath='{.spec.replicas}') -eq 1 ]]"; rc4=$?
  ACTUAL="site-a stopped; GSLB failed over to site-b in ${t_fail}s (HTTP $code); site-b promoted to 2 replicas after ${t_promo}s; site-a restored, GSLB back on site-a after ${t_back}s; site-b demoted=$([[ $rc4 == 0 ]] && echo yes || echo no)"
  [[ $rc1 == 0 && "$code" == 200 && $rc2 == 0 && $rc3 == 0 && $rc4 == 0 ]]
}
t12() {
  [[ $DISRUPTIVE == 1 ]] || { ACTUAL="not run (requires --disruptive)"; return 77; }
  ASSUME_YES=1 "$REPO_ROOT/scripts/chaos/partition.sh" site-b >/dev/null
  t0=$(date +%s)
  poll 90 bash -c "api '$A' '$TOKEN_A' /api/platform/overview | python3 -c \"import json,sys; sys.exit(0 if not json.load(sys.stdin)['peer_site']['reachable'] else 1)\""; rc1=$?
  t_det=$(( $(date +%s) - t0 ))
  poll 120 bash -c "curl -fsS -m 5 '$P/api/v1/alerts' | python3 -c \"import json,sys; d=json.load(sys.stdin); sys.exit(0 if any(a['labels']['alertname']=='NexusSiteUnreachable' and a['state']=='firing' for a in d['data']['alerts']) else 1)\""; rc2=$?
  t_alert=$(( $(date +%s) - t0 ))
  code=$(curl -s -m 5 -o /dev/null -w '%{http_code}' "$G/api/health")
  "$REPO_ROOT/scripts/chaos/partition.sh" site-b --heal >/dev/null
  poll 120 bash -c "api '$A' '$TOKEN_A' /api/platform/overview | python3 -c \"import json,sys; sys.exit(0 if json.load(sys.stdin)['peer_site']['reachable'] else 1)\""; rc3=$?
  ACTUAL="site-b cut from WAN; site-a dashboard showed peer unreachable after ${t_det}s; NexusSiteUnreachable firing after ${t_alert}s; users unaffected via GSLB (HTTP $code); link healed and peer reachable again=$([[ $rc3 == 0 ]] && echo yes || echo no)"
  [[ $rc1 == 0 && $rc2 == 0 && "$code" == 200 && $rc3 == 0 ]]
}
t13() {
  [[ $REBUILD == 1 ]] || { ACTUAL="not run (requires --rebuild)"; return 77; }
  t0=$(date +%s)
  ASSUME_YES=1 "$REPO_ROOT/scripts/rebuild.sh" --yes > "$REPO_ROOT/tests/results/$RUN_ID-rebuild.log" 2>&1; rc=$?
  ACTUAL="rebuild.sh exit $rc in $(( $(date +%s) - t0 ))s (log tests/results/$RUN_ID-rebuild.log)"
  [[ $rc == 0 ]]
}

run_test T01 "Application deployment" "Both sites run every workload with HA objects in place" \
  "kubectl: compare ready vs desired replicas for backend, frontend, controller at both sites; count NetworkPolicies and PDBs" \
  "All deployments fully ready; >=4 NetworkPolicies and >=2 PDBs" t01
run_test T02 "Frontend availability" "React dashboard is served through the GSLB and both site entry points" \
  "HTTP GET / on :8080 (GSLB), :8081 (site A), :8082 (site B)" "HTTP 200 and the SPA root element" t02
run_test T03 "Backend availability" "FastAPI readiness endpoint answers through every entry point" \
  "HTTP GET /api/health/ready via GSLB, site A, site B" "HTTP 200 with database ok" t03
run_test T04 "Kubernetes workload and platform health" "Dashboard API reports real cluster, controller and peer data" \
  "Login, GET /api/platform/overview at site A" "cluster API available, controller available, peer reachable, overall healthy" t04
run_test T05 "Pod failure recovery" "A deleted pod is replaced and the recovery is recorded" \
  "Delete one backend pod at site A; wait for 2/2 ready; query healing events" \
  "New pod Ready, old pod gone; controller records a pod_replaced / replicas_degraded verification (Kubernetes-native recovery)" t05
run_test T06 "Replica recovery" "Replica reduction below the floor is reversed by the controller" \
  "kubectl scale nexus-frontend --replicas=0 at site A; observe spec and events" \
  "Controller scales back to 2; action + verification events recorded" t06
run_test T07 "Application health-check failure" "A pod whose health endpoint fails is detected and restarted" \
  "Inject fail-health into one backend pod via port-forward; watch restartCount and readiness" \
  "Liveness returns 503, container restarted, pod Ready again, site keeps serving" t07
run_test T08 "Container crash recovery" "A terminated application process is restarted by kubelet" \
  "Terminate PID 1 inside a backend container" "restartCount increments and the container becomes Ready" t08
run_test T09 "Monitoring and alert generation" "Prometheus scrapes all targets, evaluates rules and Alertmanager notifies the dashboard" \
  "Check targets and rules; roll out a crashing backend release; wait for alert and webhook; roll back" \
  "All targets up; NexusPodsNotReady fires; alert stored via webhook; old pods keep serving" t09
run_test T10 "Site connectivity" "Sites resolve and reach each other over the inter-site link" \
  "Resolve peer names via CoreDNS from both sites; read peer status; check GSLB serving site" \
  "Names resolve to WAN IPs; peer reachable; GSLB serves from site-a" t10
run_test T11 "Site failover and recovery (disruptive)" "Complete loss of site A fails over to site B and recovers" \
  "docker stop site-a node; observe GSLB header and site-b replicas; restart site-a; observe fail-back and demotion" \
  "GSLB serves site-b; site-b promoted to 2 replicas; after restore GSLB returns to site-a and site-b demotes" t11
run_test T12 "Inter-site partition (disruptive)" "Loss of the WAN link is detected and alerted without user impact" \
  "docker network disconnect site-b from nexus-wan; observe dashboard and alerts; reconnect" \
  "Peer unreachable shown; NexusSiteUnreachable fires; GSLB still 200; recovery after heal" t12
run_test T13 "Environment rebuild" "The entire environment can be destroyed and rebuilt from the repository" \
  "scripts/rebuild.sh --yes (cleanup + setup + deploy + verify)" "Exit code 0 and verify passes" t13

python3 "$REPO_ROOT/tests/e2e/report.py" "$REPO_ROOT/tests/results" "$REPO_ROOT/docs/TEST_RESULTS.md"
step "Summary: $PASSED passed, $FAILED failed, $SKIPPED skipped (results: tests/results/$RUN_ID.jsonl)"
(( FAILED == 0 ))
