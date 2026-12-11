# Samba Active Directory Domain Controller Setup Guide (Ubuntu VM)

Technical reference: [Ubuntu Server — Provision a Samba AD Controller](https://ubuntu.com/server/docs/how-to/samba/provision-samba-ad-controller/)

> [!IMPORTANT]
> **Safety & Non-Destructive Guidelines**
> - Do **not** reinstall Ubuntu or delete existing personal files.
> - Run the read-only inspection script (`scripts/inspect-ubuntu-ad.sh`) first to inspect your current network interfaces, hostname, and existing packages.
> - Take a **VMware Workstation Snapshot** of your Ubuntu VM before provisioning Samba AD.
> - Replace `<UBUNTU_DC_IP>` and `<GATEWAY_IP>` with your actual VMware Bridged or Host-Only/NAT static IP values.

---

## Step 1 — Inspect the Existing Ubuntu VM (Read-Only)

Copy `scripts/inspect-ubuntu-ad.sh` to your Ubuntu VM and run it:

```bash
chmod +x inspect-ubuntu-ad.sh
./inspect-ubuntu-ad.sh
```

Verify:
1. Your current IP address and subnet (`ip -brief addr show`).
2. Whether `systemd-resolved` is bound to `127.0.0.53:53` (it conflicts with Samba's internal DNS).
3. Whether `/etc/samba/smb.conf` already exists (back it up before proceeding).

---

## Step 2 — Configure Hostname & Static IP (With Approval)

Samba AD DC requires a static IP address and an FQDN matching the AD domain:

- Suggested Realm: `CORP.EXAMPLE.TEST`
- Suggested DNS Domain: `corp.example.test`
- Suggested DC Hostname: `dc1.corp.example.test`
- Suggested NetBIOS Domain: `CORP`

Set the hostname:

```bash
sudo hostnamectl set-hostname dc1.corp.example.test
```

Update `/etc/hosts` so `dc1.corp.example.test` resolves to `<UBUNTU_DC_IP>` (not `127.0.1.1`):

```text
127.0.0.1 localhost
<UBUNTU_DC_IP> dc1.corp.example.test dc1
```

If using Netplan on Ubuntu, verify your static IP YAML in `/etc/netplan/` points `nameservers.addresses` to `<UBUNTU_DC_IP>` (after Samba starts) and your upstream gateway. **Do not apply Netplan changes over SSH without console access in VMware.**

---

## Step 3 — Install Samba AD DC Packages

```bash
sudo apt update
sudo apt install -y samba smbclient krb5-user winbind libnss-winbind libpam-winbind dnsutils ldap-utils
```

When prompted for the Kerberos realm during `krb5-user` installation, enter:
`CORP.EXAMPLE.TEST`

---

## Step 4 — Disable `systemd-resolved` & Standard `smbd`/`nmbd`

Samba AD DC runs its own integrated `samba-ad-dc` service (which includes LDAP, Kerberos KDC, and internal DNS on port 53):

```bash
sudo systemctl stop smbd nmbd winbind
sudo systemctl disable smbd nmbd winbind

sudo systemctl stop systemd-resolved
sudo systemctl disable systemd-resolved
sudo rm -f /etc/resolv.conf
```

Create a static `/etc/resolv.conf` pointing to the DC itself:

```text
nameserver <UBUNTU_DC_IP>
search corp.example.test
```

---

## Step 5 — Back Up Existing `smb.conf` and Provision the Domain

```bash
sudo mv /etc/samba/smb.conf /etc/samba/smb.conf.bak.$(date +%F) 2>/dev/null || true

sudo samba-tool domain provision \
  --use-rfc2307 \
  --realm=CORP.EXAMPLE.TEST \
  --domain=CORP \
  --server-role=dc \
  --dns-backend=SAMBA_INTERNAL \
  --adminpass='<STRONG_ADMIN_PASSWORD>'
```

Copy the generated Kerberos configuration and enable `samba-ad-dc`:

```bash
sudo cp /var/lib/samba/private/krb5.conf /etc/krb5.conf
sudo systemctl unmask samba-ad-dc
sudo systemctl enable --now samba-ad-dc
```

---

## Step 6 — Verify AD, DNS, Kerberos, and LDAPS

```bash
# Check Samba AD service
sudo systemctl status samba-ad-dc

# Verify DNS SRV records
host -t SRV _ldap._tcp.corp.example.test
host -t SRV _kerberos._udp.corp.example.test

# Verify Kerberos ticket acquisition
kinit Administrator@CORP.EXAMPLE.TEST
klist

# Verify LDAPS port 636 is listening
ss -tulnp | grep -E ':(389|636)\b'
```

---

## Step 7 — Create Base Organizational Units (Optional Pre-Seed)

You can create the four enterprise OUs either directly from **NEXUS AD MANAGER -> Departments & OUs**, or via `samba-tool`:

```bash
sudo samba-tool ou create "OU=IT,DC=corp,DC=example,DC=test"
sudo samba-tool ou create "OU=HR,DC=corp,DC=example,DC=test"
sudo samba-tool ou create "OU=Finance,DC=corp,DC=example,DC=test"
sudo samba-tool ou create "OU=Management,DC=corp,DC=example,DC=test"
```

---

## Step 8 — Connect Windows 10 Pro Host (NEXUS AD MANAGER)

1. Verify Windows 10 Pro can reach `<UBUNTU_DC_IP>` on port `636` (LDAPS):
   ```powershell
   Test-NetConnection -ComputerName <UBUNTU_DC_IP> -Port 636
   ```
2. Open **NEXUS AD MANAGER -> System Settings**:
   - **Directory Operation Mode**: `Live Samba AD DC`
   - **DC Host / IP**: `<UBUNTU_DC_IP>` (or `dc1.corp.example.test` if Windows DNS/hosts resolves it)
   - **Use LDAPS**: Checked (port `636`)
   - **Verify DC TLS Certificate**: Unchecked if using Samba's default self-signed cert (or import `/var/lib/samba/private/tls/ca.pem` into Windows Trusted Root store)
   - **Domain Name**: `corp.example.test`
   - **Base DN**: `DC=corp,DC=example,DC=test`
   - **Bind DN**: `Administrator@corp.example.test`
   - **Bind Password**: Your Samba Administrator password
3. Click **Save Configuration** and **Test AD Connection**.

---

## Samba-Specific Compatibility Limitations

1. **LDAPS Required for Password Operations**: Samba AD rejects `unicodePwd` updates over unencrypted LDAP (`389`). Always enable LDAPS (`636`) or StartTLS in System Settings.
2. **Self-Signed TLS Certificate**: By default, Samba generates a self-signed certificate in `/var/lib/samba/private/tls/`. Keep *Verify TLS* disabled unless you trust that CA on Windows.
3. **Username (`sAMAccountName`) Length**: Limited strictly to 20 characters by AD schema.
4. **SYSVOL / GPO Limitations**: Samba stores GPO metadata in LDAP (`CN=Policies,CN=System`) and files in `/var/lib/samba/sysvol/`, which NEXUS AD MANAGER reads. Multi-DC SYSVOL replication is not built-in (requires `rsync`/`osync`), and `.admx` GPO template authoring requires Windows RSAT GPMC.
5. **Account Lockout / Unlock**: Clearing `lockoutTime` via LDAP (`lockoutTime = 0`) requires Domain Admin privileges and works when a user exceeds the configured `lockoutThreshold`.
