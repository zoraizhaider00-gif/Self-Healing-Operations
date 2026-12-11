#!/usr/bin/env bash
# break-health.sh <site> - make one backend pod report unhealthy through the
# authenticated fault-injection API. Readiness removes it from the Service,
# liveness restarts the container (in-memory fault cleared).
. "$(dirname "$0")/../lib/common.sh"
. "$REPO_ROOT/tests/e2e/lib.sh"
SITE="${1:-site-a}"
url="http://localhost:$(site_var "$SITE" HTTP_PORT)"
token=$(get_token "$url")
curl -fsS -X POST -H "Authorization: Bearer $token" "$url/api/platform/chaos/fail-health"; echo
