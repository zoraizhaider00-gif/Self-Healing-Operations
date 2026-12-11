# Application-Level TOTP MFA Implementation (`mfa_service.py`)

## Architecture Decision
Samba Active Directory Domain Controller provides LDAP, Kerberos, and DNS services, but does **not** include built-in RFC 6238 TOTP Multi-Factor Authentication. Therefore, NEXUS AD MANAGER implements application-level TOTP MFA separately in Python (`backend/app/services/mfa_service.py`).

## Security Controls
- **Standard**: RFC 6238 TOTP (HMAC-SHA1, 6 digits, 30-second period, `±1` step clock-drift tolerance).
- **Encrypted Secret Storage**: Base32 TOTP secrets are encrypted with Fernet (`encrypt_secret`) before storage in `mfa_settings.totp_secret_enc`. Raw TOTP secrets are never stored in SQLite.
- **Hashed Backup Codes**: 6 single-use recovery codes are generated at enrollment and stored exclusively as SHA-256 hashes in `backup_codes_hash_json`.
- **Brute-Force & Anomaly Monitoring**: Failed TOTP attempts increment `failed_attempts`, log `AuthenticationEvent` rows, and trigger a `MFA_FAILURE_SPIKE` / `REPEATED_AUTH_FAILURE` security alert after 3+ failures.

## API Flow
1. `POST /api/zero-trust/mfa/setup` — Generates encrypted secret, `otpauth://` URI for authenticator apps, and 6 backup codes.
2. `POST /api/zero-trust/mfa/verify` — Validates a 6-digit TOTP (or single-use backup code) and activates MFA.
3. `POST /api/zero-trust/mfa/disable` — Deactivates MFA for a user.
