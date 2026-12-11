#!/usr/bin/env bash
# Helpers for end-to-end tests. Sourced after scripts/lib/common.sh.

E2E_ADMIN_FILE="$SECRETS_DIR/e2e-admin.json"

# get_token <base_url> -> prints a bearer token.
# Credentials, in order: NEXUS_ADMIN_USER/NEXUS_ADMIN_PASSWORD env vars,
# .secrets/e2e-admin.json, or - only if the site has never been initialised -
# a generated test administrator that is saved to .secrets/e2e-admin.json.
get_token() {
  local base="$1" user pass token
  if [[ -n "${NEXUS_ADMIN_USER:-}" && -n "${NEXUS_ADMIN_PASSWORD:-}" ]]; then
    user="$NEXUS_ADMIN_USER"; pass="$NEXUS_ADMIN_PASSWORD"
  else
    if [[ ! -s "$E2E_ADMIN_FILE" ]]; then
      ( umask 077; python3 - "$E2E_ADMIN_FILE" <<'PY'
import json, secrets, sys
json.dump({"username": "e2e-admin", "password": "E2e!" + secrets.token_urlsafe(12) + "a9Z"}, open(sys.argv[1], "w"))
PY
      )
    fi
    user=$(python3 -c "import json;print(json.load(open('$E2E_ADMIN_FILE'))['username'])")
    pass=$(python3 -c "import json;print(json.load(open('$E2E_ADMIN_FILE'))['password'])")
  fi
  local body
  body=$(python3 -c "import json,sys;print(json.dumps({'username':sys.argv[1],'password':sys.argv[2]}))" "$user" "$pass")
  token=$(curl -fsS -m 10 -H 'Content-Type: application/json' -X POST "$base/api/auth/login" -d "$body" 2>/dev/null \
          | python3 -c "import json,sys;print(json.load(sys.stdin)['access_token'])" 2>/dev/null) || true
  if [[ -z "$token" ]]; then
    local initialized
    initialized=$(curl -fsS -m 5 "$base/api/auth/setup-status" | python3 -c "import json,sys;print(json.load(sys.stdin)['initialized'])")
    if [[ "$initialized" == "True" ]]; then
      echo "Login failed at $base and the site is already initialised: export NEXUS_ADMIN_USER / NEXUS_ADMIN_PASSWORD" >&2
      return 1
    fi
    body=$(python3 -c "import json,sys;print(json.dumps({'username':sys.argv[1],'full_name':'E2E Test Admin','email':'e2e@corp.example.test','password':sys.argv[2]}))" "$user" "$pass")
    token=$(curl -fsS -m 10 -H 'Content-Type: application/json' -X POST "$base/api/auth/setup" -d "$body" \
            | python3 -c "import json,sys;print(json.load(sys.stdin)['access_token'])")
    echo "Initialised $base with test administrator '$user' (credentials in .secrets/e2e-admin.json)" >&2
  fi
  echo "$token"
}

# api <base> <token> <path> -> JSON body
api() { curl -fsS -m 10 -H "Authorization: Bearer $2" "$1$3"; }

# jq-like extraction with python: pyq '<expr using d>'  (stdin JSON)
pyq() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

ready_replicas() { kc "$1" -n nexus get deploy "$2" -o jsonpath='{.status.readyReplicas}' 2>/dev/null | sed 's/^$/0/'; }
spec_replicas()  { kc "$1" -n nexus get deploy "$2" -o jsonpath='{.spec.replicas}'; }

# poll <timeout> <command...> -> returns 0 when the command succeeds
poll() {
  local timeout="$1"; shift
  local start; start=$(date +%s)
  until "$@" >/dev/null 2>&1; do
    (( $(date +%s) - start >= timeout )) && return 1
    sleep 2
  done
}

served_by() {
  curl -sS -m 4 -o /dev/null -D - "http://localhost:${GSLB_HTTP_PORT}/api/health" 2>/dev/null \
    | awk -F': ' 'tolower($1)=="x-nexus-served-by"{print $2}' | tr -d '\r'
}
