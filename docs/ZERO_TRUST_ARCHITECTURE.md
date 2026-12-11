# Zero Trust Security Architecture — NEXUS AD MANAGER

NEXUS AD MANAGER Part 2 extends the enterprise Active Directory & Network console with a practical Zero Trust framework modeled after **NIST SP 800-207 (Zero Trust Architecture)** and the **CISA Zero Trust Maturity Model (ZTMM)**.

Core principle: **Never Trust, Always Verify.** Implicit network location (e.g., being on an internal corporate subnet or VLAN) never grants access on its own.

---

## The Five Zero Trust Pillars

### 1. Identity
- **Active Directory Backing**: Employee identities, enabled/disabled states, lockout flags, departments, and security group memberships are verified directly against Samba AD DC (or explicit Sandbox mode) via `DirectoryService` and `authenticate_ad_identity()`.
- **Application-Level TOTP MFA**: Implemented independently via RFC 6238 TOTP (`mfa_service.py`), because Samba AD DC does not natively include built-in TOTP MFA.
- **Least Privilege**: Default-deny policy enforcement checks AD group and departmental scope before allowing access to sensitive resources.

### 2. Devices
- **Device Enrollment & Trust Lifecycle**: Devices must register (`registered_devices`), receive signed HMAC-SHA256 enrollment credentials (`device_credentials`), and be explicitly approved (`trusted`) by an administrator (`device_service.py`).
- **Continuous Trust Verification**: Revoked or untrusted devices are denied access immediately at policy evaluation time (`evaluate_zero_trust_access`).
- **Prototype Boundary**: Application-level device enrollment and signed tokens are a university lab prototype and do **not** replace hardware TPM attestation or enterprise MDM/EDR compliance checks.

### 3. Networks
- **Micro-Segmentation (Cisco Packet Tracer Lab)**: Departmental traffic is segmented into VLAN 10 (IT), VLAN 20 (HR), VLAN 30 (Finance), and VLAN 99 (Management/Server-PT) using Router-on-a-Stick 802.1Q subinterfaces and Extended ACLs (`FINANCE_PROTECT_OUT`, `HR_PROTECT_OUT`).
- **Simulation Boundary**: Cisco Packet Tracer ACLs simulate L3/VLAN segmentation inside Packet Tracer and do **not** enforce live network traffic between the Windows 10 Pro host and the VMware Ubuntu VM. Application-layer VLAN/IP context checks are enforced by the Python backend Policy Engine.

### 4. Applications and Workloads
- **Centralized Policy Decision & Enforcement Point**: Every protected Zero Trust request is evaluated server-side by `ZeroTrustPolicyEngine` (`zero_trust_engine.py`) across identity, role/group, device trust, resource, network context, MFA, and active policies—returning `ALLOW`, `DENY`, `REQUIRE_MFA`, or `REQUIRE_ADMIN_APPROVAL`.
- **Safe Predefined Rules**: Administrators manage policies via `AccessPolicies.tsx` using structured fields (priority, resource, department scope, roles, AD groups, VLANs, MFA/device flags) without executable user-supplied expressions (`eval`).

### 5. Data
- **Secret Protection**: AD employee passwords are never stored in SQLite. AD bind credentials and TOTP secrets are encrypted at rest with Fernet (`cryptography`), and backup codes / device credentials are stored as SHA-256 hashes.
- **Departmental Data Isolation**: Cross-department access (such as HR requesting `FINANCE_ERP`) is explicitly blocked at the backend policy layer.

---

## Three Cross-Cutting Capabilities (CISA ZTMM)

1. **Visibility and Analytics**:
   - Real-time telemetry on `ZeroTrustDashboard.tsx`, `AccessHistory.tsx`, `AuthenticationEvent`, and `DeviceAccessHistory` tables.
   - Real events vs. simulated drill events are explicitly separated (`is_simulated` flag and UI badges).
2. **Automation and Orchestration**:
   - Automated anomaly detection (`security_monitoring.py`) triggers alerts on 3+ failed authentication attempts or 3+ denied access requests within 15 minutes, as well as revoked/untrusted device access attempts.
3. **Governance**:
   - Every policy decision produces immutable audit records across `access_request_logs`, `device_access_history`, and `activity_logs` (with CSV export).
