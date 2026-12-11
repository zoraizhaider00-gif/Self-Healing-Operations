# Device Security & Enrollment Guide

## Lifecycle Overview (`device_service.py`)

1. **Registration (`POST /api/zero-trust/devices/register`)**:
   - Registers device metadata (`device_name`, `owner_username`, `department`, `operating_system`, `os_version`) in `registered_devices`.
   - Generates an HMAC-SHA256 signed credential (`device_credentials`) and returns the one-time enrollment secret and signature. Only the SHA-256 hash and HMAC signature are persisted.
   - By default, new devices enter `pending_approval` / `untrusted` state.
2. **Approval (`POST /api/zero-trust/devices/{device_id}/approve`)**:
   - An administrator verifies the device and marks it `approved` + `trusted`, recording `approved_by` and `approved_at`.
3. **Revocation (`POST /api/zero-trust/devices/{device_id}/revoke`)**:
   - Marks `trust_status = "revoked"`, revokes all active `DeviceCredential` records, and triggers a security alert. Any subsequent Zero Trust evaluation using that device returns `DENY`.
4. **Access History (`GET /api/zero-trust/devices/{device_id}/history`)**:
   - Records every policy decision (`device_access_history`) and updates `last_seen_at`.

## Lab Prototype Limitations
- Application-level signed credentials prove enrollment inside NEXUS AD MANAGER only.
- They do **not** perform TPM 2.0 hardware attestation, BitLocker disk encryption checks, or OS patch compliance scanning.
