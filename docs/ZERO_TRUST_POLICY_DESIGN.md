# Zero Trust Policy Design

## Policy Evaluation Pipeline (`zero_trust_engine.py`)

When `POST /api/zero-trust/access/evaluate` is invoked, the backend executes these sequential checks:

1. **Identity & AD Status Check**: Confirms the user exists in Active Directory (Live Samba AD or Sandbox), is enabled, and is not locked out.
2. **Policy Matching (Priority Order)**: Evaluates active `access_policies` matching the requested `resource` and the user's `department`, `job_title`, and AD `groups`.
   - **Explicit `DENY` Wins**: Any matching `DENY` policy (e.g., `Deny-HR-To-Finance-ERP`, priority `10`) immediately denies access and raises an `UNAUTHORIZED_RESOURCE_ACCESS` alert.
   - **Default-Deny Baseline**: If no matching `ALLOW` policy exists, access is denied.
3. **Device Trust & Credential Verification**:
   - Unregistered or `pending_approval` devices return `REQUIRE_ADMIN_APPROVAL` (or `DENY` if strict).
   - `revoked` or `untrusted` devices return `DENY` and emit a `REVOKED_DEVICE_ACCESS` / `UNTRUSTED_DEVICE_ACCESS` security alert.
   - Trusted devices must pass HMAC-SHA256 credential signature and expiration checks (`device_credentials`).
4. **Network Context Check**: If `source_vlan` is provided and the policy specifies `allowed_vlans`, requests from unauthorized VLANs are denied.
5. **MFA Verification Check**: If `require_mfa` is enabled:
   - Invalid TOTP codes or simulated MFA failures return `DENY` and log `AuthenticationEvent` failures.
   - Unverified requests return `REQUIRE_MFA` until TOTP verification succeeds.
6. **Final Decision**: Returns `ALLOW` only when every required check passes, and writes audit records to `access_request_logs`, `device_access_history`, and `activity_logs`.
