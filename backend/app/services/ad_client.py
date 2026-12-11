"""Real Samba Active Directory LDAP / LDAPS client powered by ldap3."""

from __future__ import annotations

import ssl
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from ldap3 import (
    ALL,
    ALL_ATTRIBUTES,
    BASE,
    MODIFY_ADD,
    MODIFY_DELETE,
    MODIFY_REPLACE,
    NONE,
    SUBTREE,
    Connection,
    Server,
    Tls,
)
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars

UAC_DISABLE = 0x0002
UAC_NORMAL_ACCOUNT = 0x0200
UAC_WORKSTATION_TRUST = 0x1000
UAC_DONT_EXPIRE_PASSWORD = 0x10000

GROUP_TYPE_MAP = {
    ("Global", "Security"): -2147483646,
    ("DomainLocal", "Security"): -2147483644,
    ("Universal", "Security"): -2147483640,
    ("Global", "Distribution"): 2,
    ("DomainLocal", "Distribution"): 4,
    ("Universal", "Distribution"): 8,
}


class ADConnectionError(Exception):
    """Raised when the Samba AD DC cannot be reached or bound."""


class ADOperationError(Exception):
    """Raised when an LDAP operation fails on the Samba AD DC."""


@dataclass
class ADSettingsData:
    dc_host: str
    ldap_port: int
    ldaps_port: int
    use_ldaps: bool
    use_starttls: bool
    verify_tls: bool
    domain_name: str
    netbios_name: str
    base_dn: str
    bind_dn: str
    bind_password: str
    timeout_seconds: int = 5


def _filetime_interval_to_days(val: Any) -> int:
    try:
        iv = abs(int(val))
        return max(0, round(iv / (86_400 * 10_000_000)))
    except (TypeError, ValueError):
        return 0


def _filetime_interval_to_minutes(val: Any) -> int:
    try:
        iv = abs(int(val))
        return max(0, round(iv / (60 * 10_000_000)))
    except (TypeError, ValueError):
        return 0


def _days_to_filetime_interval(days: int) -> str:
    return str(-int(days) * 86_400 * 10_000_000)


def _minutes_to_filetime_interval(minutes: int) -> str:
    return str(-int(minutes) * 60 * 10_000_000)


def _first_str(entry: Any, attr: str, default: str = "") -> str:
    if attr not in entry:
        return default
    val = entry[attr].value
    if isinstance(val, list):
        return str(val[0]) if val else default
    return str(val) if val is not None else default


def _first_int(entry: Any, attr: str, default: int = 0) -> int:
    raw = _first_str(entry, attr, "")
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _parse_ad_time(val: Any) -> Optional[str]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc).isoformat()
    raw = str(val)
    for fmt in ("%Y%m%d%H%M%S.0Z", "%Y%m%d%H%M%SZ"):
        try:
            dt = datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            continue
    return raw


def _escape_dn_value(value: str) -> str:
    for ch in ("\\", ",", "+", '"', "<", ">", ";", "="):
        value = value.replace(ch, f"\\{ch}")
    return value.strip()


def _extract_ou_name(dn: str, base_dn: str) -> str:
    if not dn:
        return ""
    parts = dn.split(",")
    for part in parts:
        if part.upper().startswith("OU="):
            return part[3:]
    if dn.lower() == f"cn=users,{base_dn.lower()}":
        return "Users (Default)"
    return ""


class SambaADClient:
    """Thin, deterministic wrapper around ldap3 for Samba Active Directory DC."""

    def __init__(self, settings: ADSettingsData):
        self.settings = settings

    def _build_server(self, get_info=NONE) -> Server:
        port = self.settings.ldaps_port if self.settings.use_ldaps else self.settings.ldap_port
        tls = Tls(validate=ssl.CERT_REQUIRED if self.settings.verify_tls else ssl.CERT_NONE)
        return Server(
            self.settings.dc_host,
            port=port,
            use_ssl=self.settings.use_ldaps,
            tls=tls,
            get_info=get_info,
            connect_timeout=self.settings.timeout_seconds,
        )

    def _connect(self, get_info=NONE) -> Connection:
        if not self.settings.dc_host or not self.settings.bind_dn:
            raise ADConnectionError("Active Directory host or bind DN is not configured.")
        if not self.settings.bind_password:
            raise ADConnectionError("Active Directory bind password is not configured in System Settings.")
        server = self._build_server(get_info=get_info)
        try:
            conn = Connection(
                server,
                user=self.settings.bind_dn,
                password=self.settings.bind_password,
                auto_bind=False,
                receive_timeout=self.settings.timeout_seconds,
            )
            if not conn.open():
                raise ADConnectionError(f"Unable to open TCP connection to {self.settings.dc_host}.")
            if not self.settings.use_ldaps and self.settings.use_starttls:
                if not conn.start_tls():
                    raise ADConnectionError(f"StartTLS negotiation failed: {conn.result}")
            if not conn.bind():
                desc = conn.result.get("description", "bindFailed")
                msg = conn.result.get("message", "")
                raise ADConnectionError(f"LDAP bind failed ({desc}): {msg}")
            return conn
        except ADConnectionError:
            raise
        except LDAPException as exc:
            raise ADConnectionError(f"Cannot reach Samba AD DC ({self.settings.dc_host}): {exc}") from exc
        except OSError as exc:
            raise ADConnectionError(f"Network error contacting Samba AD DC ({self.settings.dc_host}): {exc}") from exc

    def test_connection(self) -> dict[str, Any]:
        started = time.perf_counter()
        conn = self._connect(get_info=ALL)
        try:
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            conn.search(
                search_base="",
                search_filter="(objectClass=*)",
                search_scope=BASE,
                attributes=[
                    "defaultNamingContext",
                    "dnsHostName",
                    "domainFunctionality",
                    "forestFunctionality",
                    "serverName",
                    "supportedLDAPVersion",
                    "supportedSASLMechanisms",
                ],
            )
            root = conn.entries[0] if conn.entries else None
            return {
                "connected": True,
                "latency_ms": latency_ms,
                "protocol": "LDAPS" if self.settings.use_ldaps else ("LDAP+StartTLS" if self.settings.use_starttls else "LDAP (Unencrypted)"),
                "dc_host": self.settings.dc_host,
                "port": self.settings.ldaps_port if self.settings.use_ldaps else self.settings.ldap_port,
                "default_naming_context": _first_str(root, "defaultNamingContext", self.settings.base_dn) if root else self.settings.base_dn,
                "dns_hostname": _first_str(root, "dnsHostName", self.settings.dc_host) if root else self.settings.dc_host,
                "domain_functionality": _first_str(root, "domainFunctionality", "Unknown") if root else "Unknown",
                "server_name": _first_str(root, "serverName", "") if root else "",
                "tls_secured": bool(self.settings.use_ldaps or self.settings.use_starttls),
            }
        finally:
            conn.unbind()

    # --- Users ---

    def _entry_to_user(self, entry: Any) -> dict[str, Any]:
        dn = str(entry.entry_dn)
        uac = _first_int(entry, "userAccountControl", UAC_NORMAL_ACCOUNT)
        lockout_time = _first_int(entry, "lockoutTime", 0)
        enabled = not bool(uac & UAC_DISABLE)
        locked = lockout_time > 0
        dept = _first_str(entry, "department", "") or _extract_ou_name(dn, self.settings.base_dn)
        first = _first_str(entry, "givenName", "")
        last = _first_str(entry, "sn", "")
        full = _first_str(entry, "displayName", "") or _first_str(entry, "cn", "") or f"{first} {last}".strip()
        member_of_raw = entry["memberOf"].values if "memberOf" in entry else []
        groups = [g.split(",")[0][3:] for g in member_of_raw if str(g).upper().startswith("CN=")]
        return {
            "dn": dn,
            "username": _first_str(entry, "sAMAccountName", ""),
            "upn": _first_str(entry, "userPrincipalName", ""),
            "first_name": first,
            "last_name": last,
            "full_name": full,
            "employee_id": _first_str(entry, "employeeID", ""),
            "email": _first_str(entry, "mail", ""),
            "department": dept,
            "job_title": _first_str(entry, "title", ""),
            "ou_dn": dn.split(",", 1)[1] if "," in dn else self.settings.base_dn,
            "enabled": enabled,
            "locked": locked,
            "status": "Locked" if locked else ("Active" if enabled else "Disabled"),
            "must_change_password": _first_int(entry, "pwdLastSet", -1) == 0,
            "groups": groups,
            "member_of_dns": [str(g) for g in member_of_raw],
            "created_at": _parse_ad_time(_first_str(entry, "whenCreated", "")),
            "last_logon": None,
        }

    def list_users(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            conn.search(
                search_base=self.settings.base_dn,
                search_filter="(&(objectClass=user)(objectCategory=person)(!(isCriticalSystemObject=TRUE)))",
                search_scope=SUBTREE,
                attributes=[
                    "sAMAccountName",
                    "userPrincipalName",
                    "givenName",
                    "sn",
                    "displayName",
                    "cn",
                    "employeeID",
                    "mail",
                    "department",
                    "title",
                    "userAccountControl",
                    "lockoutTime",
                    "pwdLastSet",
                    "memberOf",
                    "whenCreated",
                ],
            )
            users = []
            for entry in conn.entries:
                sam = _first_str(entry, "sAMAccountName", "")
                if not sam or sam.lower() in {"krbtgt", "guest"}:
                    continue
                users.append(self._entry_to_user(entry))
            users.sort(key=lambda u: u["full_name"].lower())
            return users
        finally:
            conn.unbind()

    def get_user(self, username: str) -> dict[str, Any]:
        conn = self._connect()
        try:
            safe_u = escape_filter_chars(username)
            conn.search(
                search_base=self.settings.base_dn,
                search_filter=f"(&(objectClass=user)(objectCategory=person)(sAMAccountName={safe_u}))",
                search_scope=SUBTREE,
                attributes=ALL_ATTRIBUTES,
            )
            if not conn.entries:
                raise ADOperationError(f"User '{username}' was not found in Active Directory.")
            return self._entry_to_user(conn.entries[0])
        finally:
            conn.unbind()

    def create_user(self, payload: dict[str, Any]) -> dict[str, Any]:
        conn = self._connect()
        try:
            full_name = (payload.get("full_name") or f"{payload['first_name']} {payload['last_name']}").strip()
            container = payload.get("ou_dn") or f"CN=Users,{self.settings.base_dn}"
            dn = f"CN={_escape_dn_value(full_name)},{container}"
            upn = f"{payload['username']}@{self.settings.domain_name}"

            attrs: dict[str, Any] = {
                "objectClass": ["top", "person", "organizationalPerson", "user"],
                "cn": full_name,
                "givenName": payload["first_name"],
                "sn": payload["last_name"],
                "displayName": full_name,
                "sAMAccountName": payload["username"],
                "userPrincipalName": upn,
                "mail": payload["email"],
                "department": payload["department"],
                "userAccountControl": str(UAC_NORMAL_ACCOUNT | UAC_DISABLE),  # create disabled first, set pwd, then enable
            }
            if payload.get("employee_id"):
                attrs["employeeID"] = payload["employee_id"]
            if payload.get("job_title"):
                attrs["title"] = payload["job_title"]

            if not conn.add(dn, attributes=attrs):
                raise ADOperationError(f"Failed to create AD user '{payload['username']}': {conn.result.get('message') or conn.result}")

            # Set password via unicodePwd (requires LDAPS/StartTLS)
            encoded_pwd = f'"{payload["password"]}"'.encode("utf-16-le")
            if not conn.modify(dn, {"unicodePwd": [(MODIFY_REPLACE, [encoded_pwd])]}):
                # Clean up half-created disabled user so caller doesn't get stranded accounts
                conn.delete(dn)
                raise ADOperationError(
                    "User creation aborted because Samba AD rejected the password update "
                    f"({conn.result.get('description')}: {conn.result.get('message')}). "
                    "Ensure LDAPS (port 636) or StartTLS is enabled and the password meets domain complexity rules."
                )

            uac = UAC_NORMAL_ACCOUNT if payload.get("enabled", True) else (UAC_NORMAL_ACCOUNT | UAC_DISABLE)
            mods: dict[str, Any] = {"userAccountControl": [(MODIFY_REPLACE, [str(uac)])]}
            if payload.get("must_change_password"):
                mods["pwdLastSet"] = [(MODIFY_REPLACE, ["0"])]
            if not conn.modify(dn, mods):
                raise ADOperationError(f"User created, but status flags update failed: {conn.result}")

            return self.get_user(payload["username"])
        finally:
            conn.unbind()

    def update_user(self, username: str, updates: dict[str, Any]) -> dict[str, Any]:
        conn = self._connect()
        try:
            user = self.get_user(username)
            dn = user["dn"]
            mods: dict[str, Any] = {}
            field_map = {
                "first_name": "givenName",
                "last_name": "sn",
                "full_name": "displayName",
                "employee_id": "employeeID",
                "email": "mail",
                "department": "department",
                "job_title": "title",
            }
            for key, ad_attr in field_map.items():
                if key in updates and updates[key] is not None:
                    val = str(updates[key]).strip()
                    if val:
                        mods[ad_attr] = [(MODIFY_REPLACE, [val])]
                    else:
                        mods[ad_attr] = [(MODIFY_DELETE, [])]
            if mods:
                if not conn.modify(dn, mods):
                    raise ADOperationError(f"Failed to update user attributes: {conn.result}")

            target_ou = updates.get("ou_dn")
            if target_ou and target_ou.lower() != user["ou_dn"].lower():
                rdn = dn.split(",", 1)[0]
                if not conn.modify_dn(dn, rdn, new_superior=target_ou):
                    raise ADOperationError(f"Failed to move user to OU '{target_ou}': {conn.result}")

            return self.get_user(username)
        finally:
            conn.unbind()

    def set_user_enabled(self, username: str, enabled: bool) -> dict[str, Any]:
        conn = self._connect()
        try:
            safe_u = escape_filter_chars(username)
            conn.search(
                search_base=self.settings.base_dn,
                search_filter=f"(&(objectClass=user)(objectCategory=person)(sAMAccountName={safe_u}))",
                search_scope=SUBTREE,
                attributes=["userAccountControl"],
            )
            if not conn.entries:
                raise ADOperationError(f"User '{username}' not found.")
            dn = str(conn.entries[0].entry_dn)
            uac = _first_int(conn.entries[0], "userAccountControl", UAC_NORMAL_ACCOUNT)
            new_uac = (uac & ~UAC_DISABLE) if enabled else (uac | UAC_DISABLE)
            if not conn.modify(dn, {"userAccountControl": [(MODIFY_REPLACE, [str(new_uac)])]}):
                raise ADOperationError(f"Failed to update account status: {conn.result}")
            return self.get_user(username)
        finally:
            conn.unbind()

    def reset_user_password(self, username: str, new_password: str, must_change: bool = False) -> dict[str, Any]:
        conn = self._connect()
        try:
            user = self.get_user(username)
            dn = user["dn"]
            encoded_pwd = f'"{new_password}"'.encode("utf-16-le")
            if not conn.modify(dn, {"unicodePwd": [(MODIFY_REPLACE, [encoded_pwd])]}):
                raise ADOperationError(
                    f"Password reset failed ({conn.result.get('description')}: {conn.result.get('message')}). "
                    "Verify LDAPS/StartTLS is active and password satisfies domain policy."
                )
            if must_change:
                conn.modify(dn, {"pwdLastSet": [(MODIFY_REPLACE, ["0"])]})
            return self.get_user(username)
        finally:
            conn.unbind()

    def unlock_user(self, username: str) -> dict[str, Any]:
        conn = self._connect()
        try:
            user = self.get_user(username)
            if not conn.modify(user["dn"], {"lockoutTime": [(MODIFY_REPLACE, ["0"])]}):
                raise ADOperationError(f"Failed to unlock account '{username}': {conn.result}")
            return self.get_user(username)
        finally:
            conn.unbind()

    # --- OUs / Departments ---

    def list_ous(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            conn.search(
                search_base=self.settings.base_dn,
                search_filter="(objectClass=organizationalUnit)",
                search_scope=SUBTREE,
                attributes=["ou", "description", "whenCreated"],
            )
            ous = []
            for entry in conn.entries:
                name = _first_str(entry, "ou", "")
                if name == "Domain Controllers":
                    continue
                ous.append(
                    {
                        "name": name,
                        "dn": str(entry.entry_dn),
                        "description": _first_str(entry, "description", ""),
                        "created_at": _parse_ad_time(_first_str(entry, "whenCreated", "")),
                    }
                )
            ous.sort(key=lambda o: o["name"].lower())
            return ous
        finally:
            conn.unbind()

    def create_ou(self, name: str, description: str = "") -> dict[str, Any]:
        conn = self._connect()
        try:
            dn = f"OU={_escape_dn_value(name)},{self.settings.base_dn}"
            attrs: dict[str, Any] = {"objectClass": ["top", "organizationalUnit"], "ou": name}
            if description:
                attrs["description"] = description
            if not conn.add(dn, attributes=attrs):
                raise ADOperationError(f"Failed to create OU '{name}': {conn.result}")
            return {"name": name, "dn": dn, "description": description}
        finally:
            conn.unbind()

    # --- Groups ---

    def list_groups(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            conn.search(
                search_base=self.settings.base_dn,
                search_filter="(&(objectClass=group)(!(isCriticalSystemObject=TRUE)))",
                search_scope=SUBTREE,
                attributes=["cn", "sAMAccountName", "description", "groupType", "member", "whenCreated"],
            )
            groups = []
            for entry in conn.entries:
                gt = _first_int(entry, "groupType", -2147483646)
                is_security = bool(gt & 0x80000000)
                scope = "Universal" if (gt & 8) else ("DomainLocal" if (gt & 4) else "Global")
                members = entry["member"].values if "member" in entry else []
                groups.append(
                    {
                        "name": _first_str(entry, "sAMAccountName", "") or _first_str(entry, "cn", ""),
                        "dn": str(entry.entry_dn),
                        "description": _first_str(entry, "description", ""),
                        "scope": scope,
                        "group_type": "Security" if is_security else "Distribution",
                        "member_count": len(members),
                        "member_dns": [str(m) for m in members],
                        "created_at": _parse_ad_time(_first_str(entry, "whenCreated", "")),
                    }
                )
            groups.sort(key=lambda g: g["name"].lower())
            return groups
        finally:
            conn.unbind()

    def create_group(self, name: str, description: str = "", scope: str = "Global", group_type: str = "Security", ou_dn: Optional[str] = None) -> dict[str, Any]:
        conn = self._connect()
        try:
            container = ou_dn or f"CN=Users,{self.settings.base_dn}"
            dn = f"CN={_escape_dn_value(name)},{container}"
            gt_code = GROUP_TYPE_MAP.get((scope, group_type), -2147483646)
            attrs: dict[str, Any] = {
                "objectClass": ["top", "group"],
                "cn": name,
                "sAMAccountName": name,
                "groupType": str(gt_code),
            }
            if description:
                attrs["description"] = description
            if not conn.add(dn, attributes=attrs):
                raise ADOperationError(f"Failed to create group '{name}': {conn.result}")
            return {
                "name": name,
                "dn": dn,
                "description": description,
                "scope": scope,
                "group_type": group_type,
                "member_count": 0,
                "member_dns": [],
            }
        finally:
            conn.unbind()

    def modify_group_member(self, group_name: str, username: str, add: bool) -> None:
        conn = self._connect()
        try:
            safe_g = escape_filter_chars(group_name)
            conn.search(
                search_base=self.settings.base_dn,
                search_filter=f"(&(objectClass=group)(|(sAMAccountName={safe_g})(cn={safe_g})))",
                search_scope=SUBTREE,
                attributes=["distinguishedName"],
            )
            if not conn.entries:
                raise ADOperationError(f"Group '{group_name}' not found.")
            group_dn = str(conn.entries[0].entry_dn)

            user = self.get_user(username)
            op = MODIFY_ADD if add else MODIFY_DELETE
            if not conn.modify(group_dn, {"member": [(op, [user["dn"]])]}):
                raise ADOperationError(f"Failed to update group membership: {conn.result}")
        finally:
            conn.unbind()

    def delete_group(self, group_name: str) -> None:
        conn = self._connect()
        try:
            safe_g = escape_filter_chars(group_name)
            conn.search(
                search_base=self.settings.base_dn,
                search_filter=f"(&(objectClass=group)(|(sAMAccountName={safe_g})(cn={safe_g})))",
                search_scope=SUBTREE,
                attributes=["distinguishedName"],
            )
            if not conn.entries:
                raise ADOperationError(f"Group '{group_name}' not found.")
            if not conn.delete(str(conn.entries[0].entry_dn)):
                raise ADOperationError(f"Failed to delete group '{group_name}': {conn.result}")
        finally:
            conn.unbind()

    # --- Computers ---

    def list_computers(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            conn.search(
                search_base=self.settings.base_dn,
                search_filter="(objectClass=computer)",
                search_scope=SUBTREE,
                attributes=["cn", "dNSHostName", "operatingSystem", "operatingSystemVersion", "userAccountControl", "whenCreated"],
            )
            computers = []
            for entry in conn.entries:
                dn = str(entry.entry_dn)
                uac = _first_int(entry, "userAccountControl", UAC_WORKSTATION_TRUST)
                enabled = not bool(uac & UAC_DISABLE)
                computers.append(
                    {
                        "name": _first_str(entry, "cn", ""),
                        "dn": dn,
                        "dns_hostname": _first_str(entry, "dNSHostName", ""),
                        "os_name": _first_str(entry, "operatingSystem", "Unknown OS"),
                        "os_version": _first_str(entry, "operatingSystemVersion", ""),
                        "ou_dn": dn.split(",", 1)[1] if "," in dn else self.settings.base_dn,
                        "department": _extract_ou_name(dn, self.settings.base_dn),
                        "enabled": enabled,
                        "created_at": _parse_ad_time(_first_str(entry, "whenCreated", "")),
                    }
                )
            computers.sort(key=lambda c: c["name"].lower())
            return computers
        finally:
            conn.unbind()

    def create_computer(self, name: str, os_name: str = "Windows 10 Pro", os_version: str = "10.0", ou_dn: Optional[str] = None) -> dict[str, Any]:
        conn = self._connect()
        try:
            container = ou_dn or f"CN=Computers,{self.settings.base_dn}"
            dn = f"CN={_escape_dn_value(name)},{container}"
            attrs = {
                "objectClass": ["top", "person", "organizationalPerson", "user", "computer"],
                "cn": name,
                "sAMAccountName": f"{name.upper()}$",
                "dNSHostName": f"{name.lower()}.{self.settings.domain_name}",
                "operatingSystem": os_name,
                "operatingSystemVersion": os_version,
                "userAccountControl": str(UAC_WORKSTATION_TRUST),
            }
            if not conn.add(dn, attributes=attrs):
                raise ADOperationError(f"Failed to create computer '{name}': {conn.result}")
            return {
                "name": name,
                "dn": dn,
                "dns_hostname": attrs["dNSHostName"],
                "os_name": os_name,
                "os_version": os_version,
                "ou_dn": container,
                "department": _extract_ou_name(dn, self.settings.base_dn),
                "enabled": True,
            }
        finally:
            conn.unbind()

    def set_computer_enabled(self, name: str, enabled: bool) -> None:
        conn = self._connect()
        try:
            safe_c = escape_filter_chars(name)
            conn.search(
                search_base=self.settings.base_dn,
                search_filter=f"(&(objectClass=computer)(cn={safe_c}))",
                search_scope=SUBTREE,
                attributes=["userAccountControl"],
            )
            if not conn.entries:
                raise ADOperationError(f"Computer '{name}' not found.")
            dn = str(conn.entries[0].entry_dn)
            uac = _first_int(conn.entries[0], "userAccountControl", UAC_WORKSTATION_TRUST)
            new_uac = (uac & ~UAC_DISABLE) if enabled else (uac | UAC_DISABLE)
            if not conn.modify(dn, {"userAccountControl": [(MODIFY_REPLACE, [str(new_uac)])]}):
                raise ADOperationError(f"Failed to update computer status: {conn.result}")
        finally:
            conn.unbind()

    def move_computer(self, name: str, target_ou: str) -> None:
        conn = self._connect()
        try:
            safe_c = escape_filter_chars(name)
            conn.search(
                search_base=self.settings.base_dn,
                search_filter=f"(&(objectClass=computer)(cn={safe_c}))",
                search_scope=SUBTREE,
                attributes=["cn"],
            )
            if not conn.entries:
                raise ADOperationError(f"Computer '{name}' not found.")
            dn = str(conn.entries[0].entry_dn)
            rdn = dn.split(",", 1)[0]
            if not conn.modify_dn(dn, rdn, new_superior=target_ou):
                raise ADOperationError(f"Failed to move computer '{name}' to '{target_ou}': {conn.result}")
        finally:
            conn.unbind()

    # --- Password Policy & GPOs ---

    def get_password_policy(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            conn.search(
                search_base=self.settings.base_dn,
                search_filter="(objectClass=domain)",
                search_scope=BASE,
                attributes=[
                    "minPwdLength",
                    "pwdHistoryLength",
                    "maxPwdAge",
                    "minPwdAge",
                    "lockoutThreshold",
                    "lockoutDuration",
                    "lockoutObservationWindow",
                    "pwdProperties",
                ],
            )
            if not conn.entries:
                raise ADOperationError("Domain policy object could not be read.")
            e = conn.entries[0]
            pwd_props = _first_int(e, "pwdProperties", 1)
            return {
                "min_pwd_length": _first_int(e, "minPwdLength", 7),
                "pwd_history_length": _first_int(e, "pwdHistoryLength", 24),
                "max_pwd_age_days": _filetime_interval_to_days(_first_str(e, "maxPwdAge", "-36288000000000")),
                "min_pwd_age_days": _filetime_interval_to_days(_first_str(e, "minPwdAge", "-864000000000")),
                "lockout_threshold": _first_int(e, "lockoutThreshold", 0),
                "lockout_duration_mins": _filetime_interval_to_minutes(_first_str(e, "lockoutDuration", "-18000000000")),
                "lockout_window_mins": _filetime_interval_to_minutes(_first_str(e, "lockoutObservationWindow", "-18000000000")),
                "complexity_enabled": bool(pwd_props & 1),
            }
        finally:
            conn.unbind()

    def update_password_policy(self, policy: dict[str, Any]) -> dict[str, Any]:
        conn = self._connect()
        try:
            mods = {
                "minPwdLength": [(MODIFY_REPLACE, [str(policy["min_pwd_length"])])],
                "pwdHistoryLength": [(MODIFY_REPLACE, [str(policy["pwd_history_length"])])],
                "maxPwdAge": [(MODIFY_REPLACE, [_days_to_filetime_interval(policy["max_pwd_age_days"])])],
                "minPwdAge": [(MODIFY_REPLACE, [_days_to_filetime_interval(policy["min_pwd_age_days"])])],
                "lockoutThreshold": [(MODIFY_REPLACE, [str(policy["lockout_threshold"])])],
                "lockoutDuration": [(MODIFY_REPLACE, [_minutes_to_filetime_interval(policy["lockout_duration_mins"])])],
                "lockoutObservationWindow": [(MODIFY_REPLACE, [_minutes_to_filetime_interval(policy["lockout_window_mins"])])],
                "pwdProperties": [(MODIFY_REPLACE, ["1" if policy["complexity_enabled"] else "0"])],
            }
            if not conn.modify(self.settings.base_dn, mods):
                raise ADOperationError(f"Failed to update domain password policy: {conn.result}")
            return self.get_password_policy()
        finally:
            conn.unbind()

    def list_gpos(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            policies_base = f"CN=Policies,CN=System,{self.settings.base_dn}"
            conn.search(
                search_base=policies_base,
                search_filter="(objectClass=groupPolicyContainer)",
                search_scope=SUBTREE,
                attributes=["displayName", "name", "gPCFileSysPath", "versionNumber", "flags", "whenChanged"],
            )
            gpos = []
            for entry in conn.entries:
                flags = _first_int(entry, "flags", 0)
                status = "Enabled" if flags == 0 else ("User Disabled" if flags == 1 else ("Computer Disabled" if flags == 2 else "Disabled"))
                gpos.append(
                    {
                        "guid": _first_str(entry, "name", ""),
                        "name": _first_str(entry, "displayName", "") or _first_str(entry, "name", ""),
                        "sysvol_path": _first_str(entry, "gPCFileSysPath", ""),
                        "version": _first_int(entry, "versionNumber", 0),
                        "status": status,
                        "linked_ou": self.settings.base_dn,
                        "updated_at": _parse_ad_time(_first_str(entry, "whenChanged", "")),
                    }
                )
            return gpos
        finally:
            conn.unbind()
