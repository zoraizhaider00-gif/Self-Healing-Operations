#!/usr/bin/env bash
# run_unit_tests.sh - run every test that does not need a cluster:
#   backend pytest (API, Zero Trust, platform API), controller pytest,
#   frontend TypeScript type-check + production build, shell syntax checks.
# Results are recorded in tests/results/unit-<ts>.json and docs/TEST_RESULTS.md.
. "$(dirname "$0")/../scripts/lib/common.sh"
trap - ERR
set +e
VENV="$REPO_ROOT/.venv"
if [[ ! -x "$VENV/bin/python" ]]; then
  step "Creating Python virtualenv (.venv)"
  python3 -m venv "$VENV" || die "python3-venv missing: sudo apt install python3-venv" 2
  "$VENV/bin/pip" install -q -r "$REPO_ROOT/backend/requirements.txt" || die "pip install failed"
fi
mkdir -p "$REPO_ROOT/tests/results"
ts=$(date +%Y%m%d-%H%M%S)
suites=()
run_suite() { # name command...
  local name="$1"; shift
  step "$name"
  local out rc
  out=$("$@" 2>&1); rc=$?
  echo "$out" | tail -5
  local summary
  summary=$(echo "$out" | grep -E "passed|failed|error|built in|OK" | tail -1 | sed 's/=//g; s/^ *//; s/|/\//g')
  suites+=("$(python3 -c 'import json,sys;print(json.dumps({"name":sys.argv[1],"command":sys.argv[2],"status":"PASS" if sys.argv[3]=="0" else "FAIL","summary":sys.argv[4]}))' "$name" "$*" "$rc" "${summary:-exit $rc}")")
  return $rc
}
fail=0
run_suite "Backend API tests (pytest)" bash -c "cd '$REPO_ROOT/backend' && '$VENV/bin/python' -m pytest -q -p no:warnings tests" || fail=1
run_suite "Self-healing controller tests (pytest)" "$VENV/bin/python" -m pytest -q -p no:warnings "$REPO_ROOT/selfheal/tests" || fail=1
if command -v npm >/dev/null 2>&1; then
  run_suite "Frontend type-check + build" bash -c "cd '$REPO_ROOT/frontend' && { [[ -d node_modules ]] || npm ci --no-audit --no-fund >/dev/null; } && npm run build" || fail=1
else
  suites+=('{"name":"Frontend type-check + build","command":"npm run build","status":"SKIPPED","summary":"npm not installed on this host (the frontend is built inside Docker by deploy.sh)"}')
fi
run_suite "Shell script syntax (bash -n)" bash -c "for f in '$REPO_ROOT'/scripts/*.sh '$REPO_ROOT'/scripts/chaos/*.sh '$REPO_ROOT'/tests/e2e/*.sh '$REPO_ROOT'/tests/*.sh; do bash -n \"\$f\" || exit 1; done && echo OK all scripts parse" || fail=1
if command -v kubectl >/dev/null 2>&1; then
  run_suite "Kustomize render (kubectl kustomize)" bash -c "for d in deploy/k8s/overlays/site-a deploy/k8s/overlays/site-b deploy/monitoring deploy/monitoring/grafana; do kubectl kustomize '$REPO_ROOT'/\$d >/dev/null || exit 1; done && echo OK all overlays render" || fail=1
fi
printf '%s\n' "${suites[@]}" | python3 -c "
import json,sys,socket,datetime
s=[json.loads(l) for l in sys.stdin if l.strip()]
json.dump({'timestamp':datetime.datetime.now().isoformat(timespec='seconds'),'host':socket.gethostname(),'suites':s},open('$REPO_ROOT/tests/results/unit-$ts.json','w'),indent=1)"
python3 "$REPO_ROOT/tests/e2e/report.py" "$REPO_ROOT/tests/results" "$REPO_ROOT/docs/TEST_RESULTS.md"
exit $fail
