# Access Control Testing & Seven Mandatory Scenarios

All seven Zero Trust scenarios are implemented and verified in `backend/tests/test_zero_trust.py`.

| Scenario | Test Condition | Expected Decision | Verification Method |
| :--- | :--- | :--- | :--- |
| **1** | HR employee (`smalik`) accesses `HR_PORTAL` from trusted HR device on VLAN 20 before/after MFA | `REQUIRE_MFA` -> `ALLOW` | `test_all_seven_zero_trust_scenarios` |
| **2** | HR employee (`smalik`) requests `FINANCE_ERP` | `DENY` + Security Alert | Policy `Deny-HR-To-Finance-ERP` |
| **3** | Unregistered or unapproved device requests access | `REQUIRE_ADMIN_APPROVAL` or `DENY` | `device_uid=None` evaluation |
| **4** | IT administrator (`arahman`) accesses `IT_MGMT_CONSOLE` from trusted device on VLAN 10 with MFA | `ALLOW` | Policy `IT-Management-Console-Access` |
| **5** | User fails TOTP MFA verification | `DENY` + `MFA_VERIFICATION_FAILED` alert | `simulate_mfa_failure=True` / wrong code |
| **6** | Administrator revokes device trust -> subsequent access request | `DENY` + `REVOKED_DEVICE_ACCESS` alert | `POST /devices/{id}/revoke` + re-evaluate |
| **7** | Repeated unauthorized access requests (>= 3 within 15 min) | `REPEATED_UNAUTHORIZED_ACCESS` alert + audit log | 3x denied `FINANCE_ERP` evaluations |

Run automated verification on Windows 10 Pro:
```powershell
cd "c:\Users\Admin\Desktop\SNA Project"
.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_api.py backend\tests\test_zero_trust.py -v
```
