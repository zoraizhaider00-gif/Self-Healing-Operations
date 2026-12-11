#!/usr/bin/env bash
# ==============================================================================
# NEXUS AD MANAGER — Safe Read-Only Ubuntu VM Pre-Flight Inspection Script
# Does NOT modify network settings, packages, or existing files.
# ==============================================================================
set -u

echo "=== 1. OS & Hostname ==="
lsb_release -a 2>/dev/null || cat /etc/os-release
echo "Hostname: $(hostname -f 2>/dev/null || hostname)"

echo ""
echo "=== 2. Network Interfaces & Routing (Read-Only) ==="
ip -brief addr show
ip route show
echo "--- /etc/resolv.conf ---"
cat /etc/resolv.conf 2>/dev/null || true
echo "--- /etc/hosts ---"
cat /etc/hosts 2>/dev/null || true

echo ""
echo "=== 3. Port & DNS Service Conflicts (53, 88, 389, 636) ==="
ss -tulnp 2>/dev/null | grep -E ':(53|88|135|139|389|445|464|636|3268|3269)\b' || echo "No AD/DNS ports currently listening."
systemctl is-active systemd-resolved 2>/dev/null || true

echo ""
echo "=== 4. Existing Samba Installation & Configuration ==="
dpkg -l | grep -E 'samba|winbind|krb5' || echo "Samba packages not installed."
if [ -f /etc/samba/smb.conf ]; then
  echo "Found existing /etc/samba/smb.conf (showing first 40 lines):"
  head -n 40 /etc/samba/smb.conf
else
  echo "No /etc/samba/smb.conf present."
fi

echo ""
echo "=== 5. Time Synchronization (Required for Kerberos) ==="
timedatectl status 2>/dev/null || date

echo ""
echo "Inspection complete. No system files or network settings were altered."
