# Zero Trust Security Live Demonstration Guide

Follow this sequence to demonstrate **Part 1 + Part 2** during your semester evaluation:

1. **Start Servers**: Run `scripts\start-dev.ps1` and sign in at `http://localhost:5173`.
2. **Verify Active Directory Mode**: Open **System Settings** (`/settings`) — connect to Live Ubuntu Samba AD DC (or switch explicitly to **Offline Sandbox Mode** for offline classroom demos).
3. **Identity Verification**: Open **Zero Trust Security -> Identity Verification** (`/zero-trust/identity`), verify an employee (`smalik` or `arahman`), and observe group claims & authentication event logging.
4. **TOTP MFA Setup**: Open **MFA Management** (`/zero-trust/mfa`), enroll `smalik`, scan or enter the Base32 secret in an authenticator app, and verify the 6-digit TOTP code.
5. **Device Trust Lifecycle**: Open **Trusted Devices** (`/zero-trust/devices`), register a laptop (`HR-LAPTOP-01`), observe its initial `pending_approval` / `untrusted` state, then click **Approve**.
6. **Policy Engine Scenarios**: Open **Access Policies** (`/zero-trust/policies`) and use the **Live Zero Trust Policy Evaluation Console**:
   - Test `smalik` -> `HR_PORTAL` (Trusted Device + MFA) -> **ALLOW**.
   - Test `smalik` -> `FINANCE_ERP` -> **DENY** (Explicit policy block + Security Alert).
   - Revoke `HR-LAPTOP-01` in **Trusted Devices**, re-test `smalik` -> `HR_PORTAL` -> **DENY**.
7. **Monitoring & Audit**: Show triggered alerts in **Security Alerts** (`/zero-trust/alerts`), decision trails in **Access Request History** (`/zero-trust/history`), analytics on **Zero Trust Dashboard** (`/zero-trust`), and VLAN segmentation on **Network Security** (`/zero-trust/network`).
