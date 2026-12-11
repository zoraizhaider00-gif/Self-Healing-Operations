#!/usr/bin/env bash
# setup.sh - create the complete two-site environment from code.
#
#   1. generate secrets (once, into .secrets/ - never committed)
#   2. create the Docker networks: WAN backbone + one LAN per site
#   3. create two independent k3s clusters with k3d (site-a, site-b)
#   4. attach each site node to the WAN with its fixed address
#   5. start the global load balancer (HAProxy) on the WAN
#   6. build images and deploy all workloads (scripts/deploy.sh)
#
# Idempotent: existing networks/clusters/containers are reused.
# Options:  --skip-deploy   infrastructure only
#           --site-a-only   create only Site A (low-memory fallback)
# Exit codes: 0 ok, 1 failure, 2 missing prerequisites.
. "$(dirname "$0")/lib/common.sh"

SKIP_DEPLOY=0
SITES=(site-a site-b)
for a in "$@"; do
  case "$a" in
    --skip-deploy) SKIP_DEPLOY=1 ;;
    --site-a-only) SITES=(site-a) ;;
    -y|--yes) export ASSUME_YES=1 ;;
    -h|--help) sed -n 2,16p "$0"; exit 0 ;;
    *) die "Unknown option: $a" ;;
  esac
done

step "Checking prerequisites"
require_cmd k3d kubectl python3 curl
require_docker
mem=$(mem_available_mb); disk=$(disk_free_mb)
log "Available memory: ${mem} MB, free disk: ${disk} MB"
(( disk > 3000 )) || die "At least 3 GB free disk is needed (have ${disk} MB)."
if (( mem < 1500 )) && (( ${#SITES[@]} == 2 )); then
  warn "Less than 1.5 GB RAM available. Two clusters may swap heavily."
  warn "Close other applications, or run with --site-a-only."
fi
ok "Prerequisites satisfied"

step "Generating secrets (kept in .secrets/, git-ignored)"
mkdir -p "$SECRETS_DIR" "$STATE_DIR"
chmod 700 "$SECRETS_DIR"
gen() {
  local f="$SECRETS_DIR/$1"
  if [[ ! -s "$f" ]]; then
    ( umask 077; python3 -c "$2" > "$f" )
    log "created $1"
  fi
}
gen jwt-secret       'import secrets;print(secrets.token_urlsafe(48))'
gen fernet-key       'import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())'
gen controller-token 'import secrets;print(secrets.token_urlsafe(32))'
gen site-token       'import secrets;print(secrets.token_urlsafe(32))'
gen grafana-admin-password 'import secrets;print(secrets.token_urlsafe(18))'
ok "Secrets ready"

step "Creating Docker networks"
ensure_network() {
  local name="$1" subnet="$2" gw="${3:-}"
  if docker network inspect "$name" >/dev/null 2>&1; then
    ok "network $name exists"
  else
    docker network create --driver bridge --subnet "$subnet" ${gw:+--gateway "$gw"} \
      --label nexus.platform=true "$name" >/dev/null
    ok "network $name created ($subnet)"
  fi
}
ensure_network "$WAN_NETWORK" "$WAN_SUBNET" "$WAN_GATEWAY"
for s in "${SITES[@]}"; do
  ensure_network "$(site_var "$s" LAN_NETWORK)" "$(site_var "$s" LAN_SUBNET)"
done

step "Creating Kubernetes clusters (k3d / k3s)"
for s in "${SITES[@]}"; do
  if cluster_exists "$s"; then
    ok "cluster $s exists"
    k3d cluster start "$s" >/dev/null 2>&1 || true
    continue
  fi
  extra=""
  if [[ "$s" == "site-a" ]]; then
    # Monitoring UIs are published from Site A only.
    extra=$(printf '  - port: 127.0.0.1:%s:%s\n    nodeFilters: [server:0:direct]\n  - port: 127.0.0.1:%s:%s\n    nodeFilters: [server:0:direct]\n  - port: 127.0.0.1:%s:%s\n    nodeFilters: [server:0:direct]' \
      "$PROMETHEUS_HOST_PORT" "$PROMETHEUS_NODEPORT" "$ALERTMANAGER_HOST_PORT" "$ALERTMANAGER_NODEPORT" "$GRAFANA_HOST_PORT" "$GRAFANA_NODEPORT")
  fi
  cfg="$STATE_DIR/k3d-$s.yaml"
  python3 "$REPO_ROOT/scripts/lib/render.py" "$REPO_ROOT/infra/k3d/cluster.yaml.tmpl" "$cfg" \
    NAME="$s" LAN_NETWORK="$(site_var "$s" LAN_NETWORK)" LAN_SUBNET="$(site_var "$s" LAN_SUBNET)" \
    WAN_IP="$(site_var "$s" WAN_IP)" API_PORT="$(site_var "$s" API_PORT)" HTTP_PORT="$(site_var "$s" HTTP_PORT)" \
    POD_CIDR="$(site_var "$s" POD_CIDR)" SERVICE_CIDR="$(site_var "$s" SERVICE_CIDR)" \
    CLUSTER_DNS="$(site_var "$s" CLUSTER_DNS)" EXTRA_PORTS="$extra"
  log "creating cluster $s (this takes 1-3 minutes)..."
  k3d cluster create --config "$cfg"
  ok "cluster $s created"
done

step "Attaching site nodes to the inter-site WAN"
for s in "${SITES[@]}"; do
  node="k3d-$s-server-0"
  ip="$(site_var "$s" WAN_IP)"
  current=$(docker inspect -f "{{with index .NetworkSettings.Networks \"$WAN_NETWORK\"}}{{.IPAddress}}{{end}}" "$node" 2>/dev/null || true)
  if [[ "$current" == "$ip" ]]; then
    ok "$node already on $WAN_NETWORK as $ip"
  else
    [[ -n "$current" ]] && docker network disconnect "$WAN_NETWORK" "$node" >/dev/null
    docker network connect --ip "$ip" "$WAN_NETWORK" "$node"
    ok "$node connected to $WAN_NETWORK as $ip"
  fi
done

step "Starting global load balancer (HAProxy GSLB)"
python3 "$REPO_ROOT/scripts/lib/render.py" "$REPO_ROOT/infra/gslb/haproxy.cfg.tmpl" "$STATE_DIR/haproxy.cfg"
chmod 644 "$STATE_DIR/haproxy.cfg"
if docker inspect nexus-gslb >/dev/null 2>&1; then
  docker start nexus-gslb >/dev/null
  docker kill -s HUP nexus-gslb >/dev/null || true
  ok "nexus-gslb running (config reloaded)"
else
  docker run -d --name nexus-gslb --restart unless-stopped \
    --network "$WAN_NETWORK" --ip "$GSLB_WAN_IP" \
    -p "127.0.0.1:${GSLB_HTTP_PORT}:8080" -p "127.0.0.1:${GSLB_STATS_PORT}:8404" \
    --memory 64m --label nexus.platform=true \
    -v "$STATE_DIR/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro" \
    "$HAPROXY_IMAGE" >/dev/null
  ok "nexus-gslb started on ${GSLB_WAN_IP} (host port ${GSLB_HTTP_PORT})"
fi

printf '%s\n' "${SITES[@]}" > "$STATE_DIR/sites"

if [[ $SKIP_DEPLOY == 1 ]]; then
  ok "Infrastructure ready (deployment skipped). Next: ./scripts/deploy.sh"
  exit 0
fi
"$REPO_ROOT/scripts/deploy.sh"
