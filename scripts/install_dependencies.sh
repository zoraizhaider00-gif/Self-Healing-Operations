#!/usr/bin/env bash
# install_dependencies.sh - install the minimum tooling for the platform on Ubuntu.
#
#   Docker Engine   apt package docker.io (needs sudo; you are prompted once)
#   k3d             official GitHub release binary, SHA-256 verified -> ~/.local/bin
#   kubectl         official dl.k8s.io binary, SHA-256 verified     -> ~/.local/bin
#   python3-venv    apt (for backend/controller tests)
#
# Optional: --with-node installs Node.js LTS into ~/.local/opt/node (only needed
# to build the frontend outside Docker).
#
# Idempotent: already-installed tools are skipped. Nothing is removed.
# Exit codes: 0 ok, 1 failure, 2 unsupported OS.
. "$(dirname "$0")/lib/common.sh"

WITH_NODE=0
K3D_VERSION="${K3D_VERSION:-v5.9.0}"
for a in "$@"; do
  case "$a" in
    --with-node) WITH_NODE=1 ;;
    -y|--yes) export ASSUME_YES=1 ;;
    -h|--help) sed -n 2,14p "$0"; exit 0 ;;
    *) die "Unknown option $a" ;;
  esac
done

step "Checking operating system"
. /etc/os-release
[[ "${ID:-}" == "ubuntu" || "${ID_LIKE:-}" == *debian* ]] || die "Ubuntu/Debian required (found ${PRETTY_NAME:-unknown})" 2
[[ "$(uname -m)" == "x86_64" ]] || die "x86_64 required (found $(uname -m))" 2
ok "$PRETTY_NAME on $(uname -m)"
log "Memory available: $(mem_available_mb) MB, disk free: $(disk_free_mb) MB"
(( $(disk_free_mb) > 4000 )) || warn "Less than 4 GB disk free - images for two clusters need ~3 GB."

mkdir -p "$HOME/.local/bin"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) warn "Add ~/.local/bin to PATH (e.g. in ~/.bashrc): export PATH=\"\$HOME/.local/bin:\$PATH\"";; esac

step "Docker Engine"
APT_PKGS=()
command -v docker >/dev/null 2>&1 || APT_PKGS+=(docker.io)
python3 -c "import ensurepip" 2>/dev/null || APT_PKGS+=(python3-venv)
command -v curl >/dev/null 2>&1 || APT_PKGS+=(curl)
command -v jq >/dev/null 2>&1 || APT_PKGS+=(jq)
if ((${#APT_PKGS[@]})); then
  log "Installing apt packages: ${APT_PKGS[*]} (sudo required)"
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${APT_PKGS[@]}"
else
  ok "apt packages already present"
fi
if ! systemctl is-active --quiet docker; then
  sudo systemctl enable --now docker
fi
if ! id -nG "$USER" | grep -qw docker; then
  sudo usermod -aG docker "$USER"
  warn "Added $USER to the 'docker' group. Log out and back in (or run 'newgrp docker') before setup.sh."
fi
ok "Docker $(docker --version 2>/dev/null | awk '{print $3}' | tr -d ,)"

step "k3d $K3D_VERSION"
if command -v k3d >/dev/null 2>&1; then
  ok "k3d already installed: $(k3d version | head -1)"
else
  tmp=$(mktemp -d)
  base="https://github.com/k3d-io/k3d/releases/download/${K3D_VERSION}"
  curl -fsSL "$base/k3d-linux-amd64" -o "$tmp/k3d-linux-amd64"
  curl -fsSL "$base/checksums.txt" -o "$tmp/checksums.txt"
  (cd "$tmp" && grep ' k3d-linux-amd64$' checksums.txt | sha256sum -c -) || die "k3d checksum mismatch"
  install -m 0755 "$tmp/k3d-linux-amd64" "$HOME/.local/bin/k3d"
  rm -rf "$tmp"
  ok "k3d installed to ~/.local/bin/k3d"
fi

step "kubectl"
if command -v kubectl >/dev/null 2>&1; then
  ok "kubectl already installed: $(kubectl version --client 2>/dev/null | head -1)"
else
  ver=$(curl -fsSL https://dl.k8s.io/release/stable.txt)
  tmp=$(mktemp -d)
  curl -fsSL "https://dl.k8s.io/release/${ver}/bin/linux/amd64/kubectl" -o "$tmp/kubectl"
  curl -fsSL "https://dl.k8s.io/release/${ver}/bin/linux/amd64/kubectl.sha256" -o "$tmp/kubectl.sha256"
  echo "$(cat "$tmp/kubectl.sha256")  $tmp/kubectl" | sha256sum -c - || die "kubectl checksum mismatch"
  install -m 0755 "$tmp/kubectl" "$HOME/.local/bin/kubectl"
  rm -rf "$tmp"
  ok "kubectl $ver installed to ~/.local/bin/kubectl"
fi

if [[ $WITH_NODE == 1 ]]; then
  step "Node.js LTS (optional)"
  if [[ -x "$HOME/.local/opt/node/bin/node" ]]; then
    ok "Node $("$HOME/.local/opt/node/bin/node" --version) already present"
  else
    v=$(curl -fsSL https://nodejs.org/dist/index.json | python3 -c "import json,sys;print(next(r['version'] for r in json.load(sys.stdin) if r['lts']))")
    mkdir -p "$HOME/.local/opt" && cd "$HOME/.local/opt"
    curl -fsSL "https://nodejs.org/dist/$v/node-$v-linux-x64.tar.xz" -o node.tar.xz
    curl -fsSL "https://nodejs.org/dist/$v/SHASUMS256.txt" | grep "node-$v-linux-x64.tar.xz" | sed "s/node-$v-linux-x64.tar.xz/node.tar.xz/" | sha256sum -c -
    tar xf node.tar.xz && rm node.tar.xz && ln -sfn "$HOME/.local/opt/node-$v-linux-x64" "$HOME/.local/opt/node"
    ok "Node $v installed"
  fi
fi

step "Summary"
for c in docker k3d kubectl python3 curl jq; do
  printf '  %-8s %s\n' "$c" "$(command -v $c || echo MISSING)"
done
ok "Dependencies ready. Next: ./scripts/setup.sh"
