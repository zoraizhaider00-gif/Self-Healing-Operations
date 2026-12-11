#!/usr/bin/env bash
# deploy.sh - build container images and deploy every workload to both sites.
#
#   * docker build: nexus/backend, nexus/frontend, nexus/selfheal (tag IMAGE_TAG)
#   * k3d image import into each site cluster (no registry needed)
#   * per site: CoreDNS inter-site zone, Secrets, kustomize overlay
#   * Site A: monitoring stack (Prometheus + Alertmanager [+ Grafana])
#   * waits for every rollout and prints the access URLs
#
# Options:  --no-build        reuse existing images
#           --site <name>     deploy only one site
#           --tag <tag>       image tag (default IMAGE_TAG from sites.env)
#           ENABLE_GRAFANA=1  also deploy Grafana (~150 MB RAM)
# Re-running performs a rolling update (zero-downtime: maxUnavailable=0).
. "$(dirname "$0")/lib/common.sh"

BUILD=1
ONLY_SITE=""
TAG="$IMAGE_TAG"
while (($#)); do
  case "$1" in
    --no-build) BUILD=0 ;;
    --site) ONLY_SITE="$2"; shift ;;
    --tag) TAG="$2"; shift ;;
    -h|--help) sed -n 2,15p "$0"; exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
  shift
done

require_cmd k3d kubectl python3
require_docker
[[ -s "$SECRETS_DIR/site-token" ]] || die "Secrets missing - run ./scripts/setup.sh first." 2

if [[ -n "$ONLY_SITE" ]]; then
  SITES=("$ONLY_SITE")
elif [[ -s "$STATE_DIR/sites" ]]; then
  mapfile -t SITES < "$STATE_DIR/sites"
else
  SITES=(site-a site-b)
fi
for s in "${SITES[@]}"; do cluster_exists "$s" || die "Cluster $s not found - run ./scripts/setup.sh" 2; done

IMAGES=(backend frontend selfheal)
if [[ $BUILD == 1 ]]; then
  step "Building container images (tag $TAG)"
  build_image() { # name dir - retries because base-image/pip/npm downloads can drop on flaky links
    local name="$1" dir="$2" attempt
    for attempt in 1 2 3; do
      if timeout 1200 docker build -q -t "nexus/$name:$TAG" "$dir" >/dev/null; then
        ok "nexus/$name:$TAG"; return 0
      fi
      warn "build of nexus/$name failed (attempt $attempt/3) - retrying in 10s"
      sleep 10
    done
    die "Could not build nexus/$name:$TAG (check the Internet connection: docker build $dir)"
  }
  build_image backend "$REPO_ROOT/backend"
  build_image selfheal "$REPO_ROOT/selfheal"
  log "building frontend (npm ci + vite build inside Docker, ~1-2 min)..."
  build_image frontend "$REPO_ROOT/frontend"
fi
for i in "${IMAGES[@]}"; do
  docker image inspect "nexus/$i:$TAG" >/dev/null 2>&1 || die "Image nexus/$i:$TAG missing on the host (removed after import on low-disk systems) - run without --no-build"
done

step "Importing images into site clusters"
for s in "${SITES[@]}"; do
  k3d image import -c "$s" $(for i in "${IMAGES[@]}"; do echo "nexus/$i:$TAG"; done) >/dev/null \
    || die "image import into $s failed"
  ok "images imported into $s"
done

# Each cluster now holds its own copy of the images. On a small disk, drop the
# host copies and the build cache (they are rebuilt by the next deploy).
if [[ "${KEEP_HOST_IMAGES:-0}" != "1" ]] && (( $(disk_free_mb) < 8000 )); then
  docker rmi $(for i in "${IMAGES[@]}"; do echo "nexus/$i:$TAG"; done) >/dev/null 2>&1 || true
  docker builder prune -af >/dev/null 2>&1 || true
  docker image prune -af >/dev/null 2>&1 || true   # unused base images (node, python); in-use k3s/haproxy images are kept
  ok "low disk: removed host image copies and build cache ($(disk_free_mb) MB free)"
fi

coredns_custom() {
  # Inter-site DNS zone served by each site's CoreDNS (k3s imports
  # coredns-custom *.server blocks).
  cat <<EOF
apiVersion: v1
kind: ConfigMap
metadata:
  name: coredns-custom
  namespace: kube-system
data:
  nexus.server: |
    ${DNS_ZONE}:53 {
      errors
      hosts {
        ${SITE_A_WAN_IP} ${SITE_A_NAME}.${DNS_ZONE}
        ${SITE_B_WAN_IP} ${SITE_B_NAME}.${DNS_ZONE}
        ${GSLB_WAN_IP} gslb.${DNS_ZONE}
        ttl 30
      }
      cache 30
    }
EOF
}

secret_yaml() {
  # $1 namespace $2 name, then key=file pairs
  local ns="$1" name="$2"; shift 2
  local args=()
  for kv in "$@"; do args+=(--from-file="${kv%%=*}=$SECRETS_DIR/${kv#*=}"); done
  kubectl create secret generic "$name" -n "$ns" "${args[@]}" --dry-run=client -o yaml
}

for s in "${SITES[@]}"; do
  step "Deploying to $s"
  ctxname="$(ctx "$s")"
  wait_for 120 "$s API server reachable" kubectl --context "$ctxname" get nodes

  before=$(kc "$s" -n kube-system get cm coredns-custom -o jsonpath='{.data}' 2>/dev/null || true)
  coredns_custom | kc "$s" apply -f - >/dev/null
  after=$(kc "$s" -n kube-system get cm coredns-custom -o jsonpath='{.data}')
  if [[ "$before" != "$after" ]]; then
    kc "$s" -n kube-system rollout restart deploy/coredns >/dev/null
    log "CoreDNS restarted to load the ${DNS_ZONE} zone"
  fi
  ok "inter-site DNS zone ${DNS_ZONE} configured"

  kc "$s" apply -f "$REPO_ROOT/deploy/k8s/base/namespace.yaml" >/dev/null
  secret_yaml nexus nexus-secrets jwt-secret=jwt-secret fernet-key=fernet-key \
    controller-token=controller-token site-token=site-token | kc "$s" apply -f - >/dev/null
  ok "secrets applied"

  kc "$s" apply -k "$REPO_ROOT/deploy/k8s/overlays/$s" >/dev/null
  if [[ "$TAG" != "$IMAGE_TAG" ]]; then
    for i in "${IMAGES[@]}"; do
      container=$(kc "$s" -n nexus get deploy "nexus-$i" -o jsonpath='{.spec.template.spec.containers[0].name}')
      kc "$s" -n nexus set image "deploy/nexus-$i" "$container=nexus/$i:$TAG" >/dev/null
    done
    log "image tag overridden to $TAG (rolling update)"
  fi
  ok "workloads applied (overlay $s)"

  if [[ "$s" == "site-a" ]]; then
    kc "$s" apply -f "$REPO_ROOT/deploy/monitoring/namespace.yaml" >/dev/null
    secret_yaml monitoring monitoring-secrets site-token=site-token \
      grafana-admin-password=grafana-admin-password | kc "$s" apply -f - >/dev/null
    kc "$s" apply -k "$REPO_ROOT/deploy/monitoring" >/dev/null
    hash=$(cat "$REPO_ROOT"/deploy/monitoring/prometheus-*.yaml | sha256sum | cut -c1-12)
    kc "$s" -n monitoring patch deploy prometheus --type merge \
      -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"nexus/config-hash\":\"$hash\"}}}}}" >/dev/null
    if [[ "${ENABLE_GRAFANA:-0}" == "1" ]]; then
      kc "$s" apply -k "$REPO_ROOT/deploy/monitoring/grafana" >/dev/null
      ok "Grafana deployed (admin password in .secrets/grafana-admin-password)"
    fi
    ok "monitoring stack applied"
  fi
done

for s in "${SITES[@]}"; do
  step "Waiting for rollouts on $s"
  for d in nexus-backend nexus-frontend nexus-selfheal; do
    kc "$s" -n nexus rollout status "deploy/$d" --timeout=300s >/dev/null
    ok "$s/$d ready"
  done
  if [[ "$s" == "site-a" ]]; then
    for d in prometheus alertmanager; do
      kc "$s" -n monitoring rollout status "deploy/$d" --timeout=300s >/dev/null
      ok "$s/monitoring/$d ready"
    done
  fi
done

step "Deployment complete"
cat <<EOF
  Global entry (GSLB, fails over A -> B):  http://localhost:${GSLB_HTTP_PORT}
  Site A direct:                           http://localhost:${SITE_A_HTTP_PORT}
  Site B direct:                           http://localhost:${SITE_B_HTTP_PORT}
  Prometheus:                              http://localhost:${PROMETHEUS_HOST_PORT}
  Alertmanager:                            http://localhost:${ALERTMANAGER_HOST_PORT}
  GSLB statistics:                         http://localhost:${GSLB_STATS_PORT}/stats
  Kubernetes contexts:                     k3d-site-a, k3d-site-b

  Next: ./scripts/verify.sh   (then open the dashboard -> Self-Healing Operations)
EOF
