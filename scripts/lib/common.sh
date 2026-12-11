#!/usr/bin/env bash
# Shared helpers for NEXUS Self-Healing Operations scripts.
# Source it: . "$(dirname "$0")/lib/common.sh"

set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export REPO_ROOT
# shellcheck source=../../infra/sites.env
. "$REPO_ROOT/infra/sites.env"

SECRETS_DIR="${NEXUS_SECRETS_DIR:-$REPO_ROOT/.secrets}"
STATE_DIR="${NEXUS_STATE_DIR:-$REPO_ROOT/.state}"
export PATH="$HOME/.local/bin:$HOME/.local/opt/node/bin:$PATH"

if [[ -t 1 ]]; then
  C_RESET=$'\e[0m'; C_BLUE=$'\e[34m'; C_GREEN=$'\e[32m'; C_YELLOW=$'\e[33m'; C_RED=$'\e[31m'; C_BOLD=$'\e[1m'
else
  C_RESET=""; C_BLUE=""; C_GREEN=""; C_YELLOW=""; C_RED=""; C_BOLD=""
fi

log()   { printf '%s[%s]%s %s\n' "$C_BLUE" "$(date +%H:%M:%S)" "$C_RESET" "$*"; }
ok()    { printf '%s[ ok ]%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn()  { printf '%s[warn]%s %s\n' "$C_YELLOW" "$C_RESET" "$*" >&2; }
err()   { printf '%s[fail]%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; }
die()   { err "$*"; exit "${2:-1}"; }
step()  { printf '\n%s==> %s%s\n' "$C_BOLD" "$*" "$C_RESET"; }

trap 'rc=$?; err "Command failed (exit $rc) at ${BASH_SOURCE[0]##*/}:${LINENO}: ${BASH_COMMAND}"; exit $rc' ERR

require_cmd() {
  local missing=()
  for c in "$@"; do command -v "$c" >/dev/null 2>&1 || missing+=("$c"); done
  if ((${#missing[@]})); then
    die "Missing required command(s): ${missing[*]}. Run: ./scripts/install_dependencies.sh" 2
  fi
}

require_docker() {
  require_cmd docker
  docker info >/dev/null 2>&1 || die "Docker daemon not reachable. Start it (sudo systemctl start docker) and make sure your user is in the 'docker' group (log out/in after install)." 2
}

confirm() {
  # confirm "question" -> returns 0 on yes. Honors ASSUME_YES=1 / --yes.
  local q="$1"
  if [[ "${ASSUME_YES:-0}" == "1" ]]; then return 0; fi
  if [[ ! -t 0 ]]; then
    warn "Non-interactive shell and ASSUME_YES not set: refusing '$q'"
    return 1
  fi
  read -r -p "$q [y/N] " ans
  [[ "$ans" =~ ^[Yy]$ ]]
}

ctx() { echo "k3d-$1"; }               # kube context name for a site
kc()  { local site="$1"; shift; kubectl --context "$(ctx "$site")" "$@"; }

cluster_exists() { k3d cluster list -o json 2>/dev/null | grep -q "\"name\": *\"$1\""; }

site_var() {
  # site_var site-a WAN_IP -> value of SITE_A_WAN_IP
  local site="$1" key="$2" prefix
  prefix="$(echo "$site" | tr '[:lower:]-' '[:upper:]_')"
  local name="${prefix}_${key}"
  echo "${!name}"
}

wait_for() {
  # wait_for <timeout-seconds> <description> <command...>
  local timeout="$1" desc="$2"; shift 2
  local start; start=$(date +%s)
  until "$@" >/dev/null 2>&1; do
    if (( $(date +%s) - start > timeout )); then
      err "Timed out after ${timeout}s waiting for: $desc"
      return 1
    fi
    sleep 3
  done
  ok "$desc"
}

mem_available_mb() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
disk_free_mb() { df -Pm "$REPO_ROOT" | awk 'NR==2 {print $4}'; }
