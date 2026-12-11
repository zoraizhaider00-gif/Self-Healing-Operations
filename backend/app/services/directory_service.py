"""Unified Directory Service routing strictly between Live Samba AD and explicit Offline Sandbox."""

from __future__ import annotations

from typing import Any, Optional
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, hash_password
from app.db.models import (
    ADConfiguration,
    DepartmentMetadata,
    SandboxComputer,
    SandboxGPO,
    SandboxGroup,
    SandboxGroupMember,
    SandboxOU,
    SandboxPolicy,
    SandboxUser,
)
from app.services.ad_client import ADConnectionError, ADOperationError, ADSettingsData, SambaADClient


DEFAULT_DEPARTMENTS = [
    {"name": "IT", "code": "IT-01", "manager": "A. Rahman", "description": "Information Technology & Infrastructure", "vlan_id": 10, "subnet": "192.168.10.0/24"},
    {"name": "HR", "code": "HR-02", "manager": "S. Malik", "description": "Human Resources & Talent Operations", "vlan_id": 20, "subnet": "192.168.20.0/24"},
    {"name": "Finance", "code": "FIN-03", "manager": "K. Qureshi", "description": "Corporate Finance & Accounting", "vlan_id": 30, "subnet": "192.168.30.0/24"},
    {"name": "Management", "code": "MGT-04", "manager": "Z. Siddiqui", "description": "Executive Leadership & Governance", "vlan_id": None, "subnet": "192.168.99.0/24"},
]


def get_or_create_ad_config(db: Session) -> ADConfiguration:
    cfg = db.query(ADConfiguration).filter(ADConfiguration.id == 1).first()
    if not cfg:
        cfg = ADConfiguration(id=1, directory_mode="live")
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    # Ensure default department metadata records exist (non-directory metadata)
    if db.query(DepartmentMetadata).count() == 0:
        for d in DEFAULT_DEPARTMENTS:
            db.add(
                DepartmentMetadata(
                    name=d["name"],
                    code=d["code"],
                    ou_dn=f"OU={d['name']},{cfg.base_dn}",
                    manager=d["manager"],
                    description=d["description"],
                    vlan_id=d["vlan_id"],
                    subnet=d["subnet"],
                )
            )
        db.commit()
    return cfg


def ensure_sandbox_seeded(db: Session, base_dn: str = "DC=corp,DC=example,DC=test", domain_name: str = "corp.example.test") -> None:
    """Seed SQLite sandbox tables ONLY when explicit sandbox mode is used and empty."""
    if db.query(SandboxOU).count() > 0:
        return

    for d in DEFAULT_DEPARTMENTS:
        db.add(
            SandboxOU(
                name=d["name"],
                dn=f"OU={d['name']},{base_dn}",
                description=d["description"],
                manager=d["manager"],
                vlan_id=d["vlan_id"],
                subnet=d["subnet"],
            )
        )
    db.flush()

    seed_users = [
        ("Ayesha", "Rahman", "EMP-1001", "arahman", f"arahman@{domain_name}", "IT", "Systems Administrator", True, False),
        ("Bilal", "Ahmed", "EMP-1002", "bahmed", f"bahmed@{domain_name}", "IT", "Network Engineer", True, False),
        ("Sana", "Malik", "EMP-2001", "smalik", f"smalik@{domain_name}", "HR", "HR Manager", True, False),
        ("Hamza", "Tariq", "EMP-2002", "htariq", f"htariq@{domain_name}", "HR", "Talent Specialist", True, True),
        ("Kamran", "Qureshi", "EMP-3001", "kqureshi", f"kqureshi@{domain_name}", "Finance", "Finance Controller", True, False),
        ("Nadia", "Farooq", "EMP-3002", "nfarooq", f"nfarooq@{domain_name}", "Finance", "Payroll Analyst", False, False),
        ("Zain", "Siddiqui", "EMP-4001", "zsiddiqui", f"zsiddiqui@{domain_name}", "Management", "IT Director", True, False),
    ]
    created_users: dict[str, SandboxUser] = {}
    for first, last, emp_id, uname, email, dept, title, enabled, locked in seed_users:
        full = f"{first} {last}"
        ou_dn = f"OU={dept},{base_dn}"
        u = SandboxUser(
            first_name=first,
            last_name=last,
            full_name=full,
            employee_id=emp_id,
            username=uname,
            email=email,
            department=dept,
            job_title=title,
            ou_dn=ou_dn,
            dn=f"CN={full},{ou_dn}",
            enabled=enabled,
            locked=locked,
            password_hash=hash_password("SandboxOnly!2026"),
        )
        db.add(u)
        created_users[uname] = u
    db.flush()

    seed_groups = [
        ("IT-Admins", "Domain infrastructure and server administrators", "Global", "Security", f"OU=IT,{base_dn}", ["arahman", "bahmed"]),
        ("HR-Staff", "Human Resources portal & records access", "Global", "Security", f"OU=HR,{base_dn}", ["smalik", "htariq"]),
        ("Finance-Team", "ERP and financial ledger access", "Global", "Security", f"OU=Finance,{base_dn}", ["kqureshi", "nfarooq"]),
        ("Executive-Board", "Management & executive reporting", "Global", "Security", f"OU=Management,{base_dn}", ["zsiddiqui"]),
        ("VPN-Remote-Users", "Authorized remote VPN security group", "Global", "Security", f"CN=Users,{base_dn}", ["arahman", "kqureshi", "zsiddiqui"]),
    ]
    for gname, desc, scope, gtype, ou_dn, members in seed_groups:
        g = SandboxGroup(name=gname, dn=f"CN={gname},{ou_dn}", description=desc, scope=scope, group_type=gtype, ou_dn=ou_dn)
        db.add(g)
        db.flush()
        for uname in members:
            if uname in created_users:
                db.add(SandboxGroupMember(group_id=g.id, user_id=created_users[uname].id))

    seed_computers = [
        ("IT-WS01", f"it-ws01.{domain_name}", "Windows 10 Pro", "10.0 (19045)", f"OU=IT,{base_dn}", "IT", True),
        ("IT-WS02", f"it-ws02.{domain_name}", "Windows 11 Pro", "10.0 (22631)", f"OU=IT,{base_dn}", "IT", True),
        ("HR-WS01", f"hr-ws01.{domain_name}", "Windows 10 Pro", "10.0 (19045)", f"OU=HR,{base_dn}", "HR", True),
        ("FIN-WS01", f"fin-ws01.{domain_name}", "Windows 10 Pro", "10.0 (19045)", f"OU=Finance,{base_dn}", "Finance", True),
        ("FIN-WS02", f"fin-ws02.{domain_name}", "Windows 10 Pro", "10.0 (19045)", f"OU=Finance,{base_dn}", "Finance", False),
        ("DC1", f"dc1.{domain_name}", "Ubuntu Server (Samba AD DC)", "4.19", f"OU=Domain Controllers,{base_dn}", "IT", True),
    ]
    for cname, dns_h, os_n, os_v, ou_dn, dept, enabled in seed_computers:
        db.add(
            SandboxComputer(
                name=cname,
                dns_hostname=dns_h,
                os_name=os_n,
                os_version=os_v,
                ou_dn=ou_dn,
                dn=f"CN={cname},{ou_dn}",
                department=dept,
                enabled=enabled,
            )
        )

    db.add(SandboxPolicy(id=1))

    seed_gpos = [
        ("{31B2F340-016D-11D2-945F-00C04FB984F9}", "Default Domain Policy", base_dn, f"\\\\{domain_name}\\sysvol\\{domain_name}\\Policies\\{{31B2F340-016D-11D2-945F-00C04FB984F9}}", 4, "Enabled", "Baseline password, Kerberos ticket, and account lockout policy."),
        ("{6AC1786C-016F-11D2-945F-00C04FB984F9}", "Default Domain Controllers Policy", f"OU=Domain Controllers,{base_dn}", f"\\\\{domain_name}\\sysvol\\{domain_name}\\Policies\\{{6AC1786C-016F-11D2-945F-00C04FB984F9}}", 2, "Enabled", "Domain Controller audit and user rights assignment policy."),
        ("{9A4B2E10-7C31-4E5B-9D82-11A0C8430112}", "Finance Workstation Hardening", f"OU=Finance,{base_dn}", f"\\\\{domain_name}\\sysvol\\{domain_name}\\Policies\\{{9A4B2E10-7C31-4E5B-9D82-11A0C8430112}}", 3, "Enabled", "Screen lock timeout (10 mins) and USB storage restriction for Finance VLAN."),
    ]
    for guid, name, linked, sysvol, ver, status, desc in seed_gpos:
        db.add(SandboxGPO(guid=guid, name=name, linked_ou=linked, sysvol_path=sysvol, version=ver, status=status, description=desc))

    db.commit()


class DirectoryService:
    """Facade selecting Live Samba AD or explicit Sandbox Mode based on ADConfiguration."""

    def __init__(self, db: Session):
        self.db = db
        self.config = get_or_create_ad_config(db)
        self.mode = self.config.directory_mode

    def _live_client(self) -> SambaADClient:
        settings = ADSettingsData(
            dc_host=self.config.dc_host,
            ldap_port=self.config.ldap_port,
            ldaps_port=self.config.ldaps_port,
            use_ldaps=self.config.use_ldaps,
            use_starttls=self.config.use_starttls,
            verify_tls=self.config.verify_tls,
            domain_name=self.config.domain_name,
            netbios_name=self.config.netbios_name,
            base_dn=self.config.base_dn,
            bind_dn=self.config.bind_dn,
            bind_password=decrypt_secret(self.config.bind_password_enc),
            timeout_seconds=self.config.timeout_seconds,
        )
        return SambaADClient(settings)

    def test_connection(self) -> dict[str, Any]:
        if self.mode == "sandbox":
            ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
            return {
                "connected": True,
                "mode": "sandbox",
                "latency_ms": 0.4,
                "protocol": "SQLite Local Sandbox",
                "dc_host": "localhost (Sandbox)",
                "port": 0,
                "default_naming_context": self.config.base_dn,
                "dns_hostname": f"sandbox.{self.config.domain_name}",
                "domain_functionality": "Simulated Samba AD",
                "tls_secured": False,
            }
        info = self._live_client().test_connection()
        info["mode"] = "live"
        return info

    # --- Users ---

    def list_users(self) -> list[dict[str, Any]]:
        if self.mode == "live":
            return self._live_client().list_users()
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        users = self.db.query(SandboxUser).order_by(SandboxUser.full_name.asc()).all()
        groups_by_id = {g.id: g for g in self.db.query(SandboxGroup).all()}
        memberships = self.db.query(SandboxGroupMember).all()
        user_groups: dict[int, list[str]] = {}
        user_group_dns: dict[int, list[str]] = {}
        for m in memberships:
            g = groups_by_id.get(m.group_id)
            if g:
                user_groups.setdefault(m.user_id, []).append(g.name)
                user_group_dns.setdefault(m.user_id, []).append(g.dn)
        return [
            {
                "dn": u.dn,
                "username": u.username,
                "upn": f"{u.username}@{self.config.domain_name}",
                "first_name": u.first_name,
                "last_name": u.last_name,
                "full_name": u.full_name,
                "employee_id": u.employee_id,
                "email": u.email,
                "department": u.department,
                "job_title": u.job_title,
                "ou_dn": u.ou_dn,
                "enabled": u.enabled,
                "locked": u.locked,
                "status": "Locked" if u.locked else ("Active" if u.enabled else "Disabled"),
                "must_change_password": u.must_change_password,
                "groups": user_groups.get(u.id, []),
                "member_of_dns": user_group_dns.get(u.id, []),
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "last_logon": u.last_logon.isoformat() if u.last_logon else None,
            }
            for u in users
        ]

    def get_user(self, username: str) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().get_user(username)
        users = self.list_users()
        for u in users:
            if u["username"].lower() == username.lower():
                return u
        raise ADOperationError(f"User '{username}' not found.")

    def create_user(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.mode == "live":
            if not payload.get("ou_dn"):
                payload["ou_dn"] = f"OU={payload['department']},{self.config.base_dn}"
            return self._live_client().create_user(payload)
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        existing = self.db.query(SandboxUser).filter(SandboxUser.username.ilike(payload["username"])).first()
        if existing:
            raise ADOperationError(f"Username '{payload['username']}' already exists.")
        full = (payload.get("full_name") or f"{payload['first_name']} {payload['last_name']}").strip()
        ou_dn = payload.get("ou_dn") or f"OU={payload['department']},{self.config.base_dn}"
        u = SandboxUser(
            first_name=payload["first_name"],
            last_name=payload["last_name"],
            full_name=full,
            employee_id=payload.get("employee_id", ""),
            username=payload["username"],
            email=payload["email"],
            department=payload["department"],
            job_title=payload.get("job_title", ""),
            ou_dn=ou_dn,
            dn=f"CN={full},{ou_dn}",
            enabled=payload.get("enabled", True),
            locked=False,
            password_hash=hash_password(payload["password"]),
            must_change_password=payload.get("must_change_password", False),
        )
        self.db.add(u)
        self.db.commit()
        return self.get_user(u.username)

    def update_user(self, username: str, updates: dict[str, Any]) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().update_user(username, updates)
        u = self.db.query(SandboxUser).filter(SandboxUser.username.ilike(username)).first()
        if not u:
            raise ADOperationError(f"User '{username}' not found.")
        for field in ("first_name", "last_name", "full_name", "employee_id", "email", "department", "job_title", "ou_dn"):
            if field in updates and updates[field] is not None:
                setattr(u, field, updates[field])
        if not updates.get("full_name") and (updates.get("first_name") or updates.get("last_name")):
            u.full_name = f"{u.first_name} {u.last_name}".strip()
        u.dn = f"CN={u.full_name},{u.ou_dn}"
        self.db.commit()
        return self.get_user(u.username)

    def set_user_enabled(self, username: str, enabled: bool) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().set_user_enabled(username, enabled)
        u = self.db.query(SandboxUser).filter(SandboxUser.username.ilike(username)).first()
        if not u:
            raise ADOperationError(f"User '{username}' not found.")
        u.enabled = enabled
        self.db.commit()
        return self.get_user(u.username)

    def reset_user_password(self, username: str, new_password: str, must_change: bool = False) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().reset_user_password(username, new_password, must_change)
        u = self.db.query(SandboxUser).filter(SandboxUser.username.ilike(username)).first()
        if not u:
            raise ADOperationError(f"User '{username}' not found.")
        u.password_hash = hash_password(new_password)
        u.must_change_password = must_change
        self.db.commit()
        return self.get_user(u.username)

    def unlock_user(self, username: str) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().unlock_user(username)
        u = self.db.query(SandboxUser).filter(SandboxUser.username.ilike(username)).first()
        if not u:
            raise ADOperationError(f"User '{username}' not found.")
        u.locked = False
        self.db.commit()
        return self.get_user(u.username)

    # --- Departments / OUs ---

    def list_departments(self) -> list[dict[str, Any]]:
        meta_by_name = {m.name.lower(): m for m in self.db.query(DepartmentMetadata).all()}
        if self.mode == "live":
            ous = self._live_client().list_ous()
            users = self._live_client().list_users()
        else:
            ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
            ous = [
                {
                    "name": o.name,
                    "dn": o.dn,
                    "description": o.description,
                    "created_at": o.created_at.isoformat() if o.created_at else None,
                }
                for o in self.db.query(SandboxOU).order_by(SandboxOU.name.asc()).all()
            ]
            users = self.list_users()

        counts: dict[str, int] = {}
        for u in users:
            dept = (u.get("department") or "").strip().lower()
            counts[dept] = counts.get(dept, 0) + 1

        result = []
        for ou in ous:
            meta = meta_by_name.get(ou["name"].lower())
            result.append(
                {
                    "name": ou["name"],
                    "ou_dn": ou["dn"],
                    "code": meta.code if meta else ou["name"][:4].upper(),
                    "manager": meta.manager if meta else "",
                    "description": ou["description"] or (meta.description if meta else ""),
                    "vlan_id": meta.vlan_id if meta else None,
                    "subnet": meta.subnet if meta else "",
                    "user_count": counts.get(ou["name"].lower(), 0),
                    "created_at": ou.get("created_at"),
                }
            )
        return result

    def create_department(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = payload["name"].strip()
        ou_dn = f"OU={name},{self.config.base_dn}"
        if self.mode == "live":
            if payload.get("create_ad_ou", True):
                created = self._live_client().create_ou(name, payload.get("description", ""))
                ou_dn = created["dn"]
        else:
            ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
            if self.db.query(SandboxOU).filter(SandboxOU.name.ilike(name)).first():
                raise ADOperationError(f"Department OU '{name}' already exists.")
            self.db.add(
                SandboxOU(
                    name=name,
                    dn=ou_dn,
                    description=payload.get("description", ""),
                    manager=payload.get("manager", ""),
                    vlan_id=payload.get("vlan_id"),
                    subnet=payload.get("subnet", ""),
                )
            )
            self.db.commit()

        meta = self.db.query(DepartmentMetadata).filter(DepartmentMetadata.name.ilike(name)).first()
        if not meta:
            meta = DepartmentMetadata(
                name=name,
                code=payload.get("code") or name[:4].upper(),
                ou_dn=ou_dn,
                manager=payload.get("manager", ""),
                description=payload.get("description", ""),
                vlan_id=payload.get("vlan_id"),
                subnet=payload.get("subnet", ""),
            )
            self.db.add(meta)
        else:
            meta.ou_dn = ou_dn
            meta.code = payload.get("code") or meta.code
            meta.manager = payload.get("manager", meta.manager)
            meta.description = payload.get("description", meta.description)
            meta.vlan_id = payload.get("vlan_id", meta.vlan_id)
            meta.subnet = payload.get("subnet", meta.subnet)
        self.db.commit()
        return {
            "name": name,
            "ou_dn": ou_dn,
            "code": meta.code,
            "manager": meta.manager,
            "description": meta.description,
            "vlan_id": meta.vlan_id,
            "subnet": meta.subnet,
            "user_count": 0,
        }

    def update_department_meta(self, name: str, updates: dict[str, Any]) -> dict[str, Any]:
        meta = self.db.query(DepartmentMetadata).filter(DepartmentMetadata.name.ilike(name)).first()
        if not meta:
            meta = DepartmentMetadata(name=name, ou_dn=f"OU={name},{self.config.base_dn}")
            self.db.add(meta)
        for field in ("code", "manager", "description", "vlan_id", "subnet"):
            if field in updates and updates[field] is not None:
                setattr(meta, field, updates[field])
        if self.mode == "sandbox":
            sou = self.db.query(SandboxOU).filter(SandboxOU.name.ilike(name)).first()
            if sou:
                for field in ("manager", "description", "vlan_id", "subnet"):
                    if field in updates and updates[field] is not None:
                        setattr(sou, field, updates[field])
        self.db.commit()
        depts = self.list_departments()
        for d in depts:
            if d["name"].lower() == name.lower():
                return d
        return {
            "name": meta.name,
            "ou_dn": meta.ou_dn,
            "code": meta.code,
            "manager": meta.manager,
            "description": meta.description,
            "vlan_id": meta.vlan_id,
            "subnet": meta.subnet,
            "user_count": 0,
        }

    # --- Groups ---

    def list_groups(self) -> list[dict[str, Any]]:
        if self.mode == "live":
            return self._live_client().list_groups()
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        groups = self.db.query(SandboxGroup).order_by(SandboxGroup.name.asc()).all()
        users_by_id = {u.id: u for u in self.db.query(SandboxUser).all()}
        memberships = self.db.query(SandboxGroupMember).all()
        by_group: dict[int, list[dict[str, str]]] = {}
        for m in memberships:
            u = users_by_id.get(m.user_id)
            if u:
                by_group.setdefault(m.group_id, []).append(
                    {"username": u.username, "full_name": u.full_name, "dn": u.dn, "department": u.department}
                )
        return [
            {
                "name": g.name,
                "dn": g.dn,
                "description": g.description,
                "scope": g.scope,
                "group_type": g.group_type,
                "ou_dn": g.ou_dn,
                "member_count": len(by_group.get(g.id, [])),
                "members": by_group.get(g.id, []),
                "member_dns": [m["dn"] for m in by_group.get(g.id, [])],
                "created_at": g.created_at.isoformat() if g.created_at else None,
            }
            for g in groups
        ]

    def get_group(self, group_name: str) -> dict[str, Any]:
        groups = self.list_groups()
        target = next((g for g in groups if g["name"].lower() == group_name.lower()), None)
        if not target:
            raise ADOperationError(f"Group '{group_name}' not found.")
        if self.mode == "live" and "members" not in target:
            users = self.list_users()
            by_dn = {u["dn"].lower(): u for u in users}
            members = []
            for mdn in target.get("member_dns", []):
                u = by_dn.get(mdn.lower())
                if u:
                    members.append(
                        {"username": u["username"], "full_name": u["full_name"], "dn": u["dn"], "department": u["department"]}
                    )
                else:
                    cn = mdn.split(",")[0].replace("CN=", "")
                    members.append({"username": cn, "full_name": cn, "dn": mdn, "department": ""})
            target["members"] = members
        return target

    def create_group(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().create_group(
                name=payload["name"],
                description=payload.get("description", ""),
                scope=payload.get("scope", "Global"),
                group_type=payload.get("group_type", "Security"),
                ou_dn=payload.get("ou_dn"),
            )
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        if self.db.query(SandboxGroup).filter(SandboxGroup.name.ilike(payload["name"])).first():
            raise ADOperationError(f"Group '{payload['name']}' already exists.")
        ou_dn = payload.get("ou_dn") or f"CN=Users,{self.config.base_dn}"
        g = SandboxGroup(
            name=payload["name"],
            dn=f"CN={payload['name']},{ou_dn}",
            description=payload.get("description", ""),
            scope=payload.get("scope", "Global"),
            group_type=payload.get("group_type", "Security"),
            ou_dn=ou_dn,
        )
        self.db.add(g)
        self.db.commit()
        return self.get_group(g.name)

    def modify_group_member(self, group_name: str, username: str, add: bool) -> dict[str, Any]:
        if self.mode == "live":
            self._live_client().modify_group_member(group_name, username, add=add)
            return self.get_group(group_name)
        g = self.db.query(SandboxGroup).filter(SandboxGroup.name.ilike(group_name)).first()
        u = self.db.query(SandboxUser).filter(SandboxUser.username.ilike(username)).first()
        if not g:
            raise ADOperationError(f"Group '{group_name}' not found.")
        if not u:
            raise ADOperationError(f"User '{username}' not found.")
        existing = (
            self.db.query(SandboxGroupMember)
            .filter(SandboxGroupMember.group_id == g.id, SandboxGroupMember.user_id == u.id)
            .first()
        )
        if add and not existing:
            self.db.add(SandboxGroupMember(group_id=g.id, user_id=u.id))
            self.db.commit()
        elif not add and existing:
            self.db.delete(existing)
            self.db.commit()
        return self.get_group(group_name)

    def delete_group(self, group_name: str) -> None:
        if self.mode == "live":
            self._live_client().delete_group(group_name)
            return
        g = self.db.query(SandboxGroup).filter(SandboxGroup.name.ilike(group_name)).first()
        if not g:
            raise ADOperationError(f"Group '{group_name}' not found.")
        self.db.delete(g)
        self.db.commit()

    # --- Computers ---

    def list_computers(self) -> list[dict[str, Any]]:
        if self.mode == "live":
            return self._live_client().list_computers()
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        comps = self.db.query(SandboxComputer).order_by(SandboxComputer.name.asc()).all()
        return [
            {
                "name": c.name,
                "dn": c.dn,
                "dns_hostname": c.dns_hostname,
                "os_name": c.os_name,
                "os_version": c.os_version,
                "ou_dn": c.ou_dn,
                "department": c.department,
                "enabled": c.enabled,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in comps
        ]

    def create_computer(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().create_computer(
                name=payload["name"],
                os_name=payload.get("os_name", "Windows 10 Pro"),
                os_version=payload.get("os_version", "10.0"),
                ou_dn=payload.get("ou_dn"),
            )
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        if self.db.query(SandboxComputer).filter(SandboxComputer.name.ilike(payload["name"])).first():
            raise ADOperationError(f"Computer '{payload['name']}' already exists.")
        ou_dn = payload.get("ou_dn") or (f"OU={payload['department']},{self.config.base_dn}" if payload.get("department") else f"CN=Computers,{self.config.base_dn}")
        c = SandboxComputer(
            name=payload["name"].upper(),
            dns_hostname=f"{payload['name'].lower()}.{self.config.domain_name}",
            os_name=payload.get("os_name", "Windows 10 Pro"),
            os_version=payload.get("os_version", "10.0 (19045)"),
            ou_dn=ou_dn,
            dn=f"CN={payload['name'].upper()},{ou_dn}",
            department=payload.get("department", ""),
            enabled=True,
        )
        self.db.add(c)
        self.db.commit()
        return {
            "name": c.name,
            "dn": c.dn,
            "dns_hostname": c.dns_hostname,
            "os_name": c.os_name,
            "os_version": c.os_version,
            "ou_dn": c.ou_dn,
            "department": c.department,
            "enabled": c.enabled,
        }

    def set_computer_enabled(self, name: str, enabled: bool) -> None:
        if self.mode == "live":
            self._live_client().set_computer_enabled(name, enabled)
            return
        c = self.db.query(SandboxComputer).filter(SandboxComputer.name.ilike(name)).first()
        if not c:
            raise ADOperationError(f"Computer '{name}' not found.")
        c.enabled = enabled
        self.db.commit()

    def move_computer(self, name: str, target_ou: str, department: Optional[str] = None) -> None:
        if self.mode == "live":
            self._live_client().move_computer(name, target_ou)
            return
        c = self.db.query(SandboxComputer).filter(SandboxComputer.name.ilike(name)).first()
        if not c:
            raise ADOperationError(f"Computer '{name}' not found.")
        c.ou_dn = target_ou
        c.dn = f"CN={c.name},{target_ou}"
        if department is not None:
            c.department = department
        self.db.commit()

    # --- Security Policy & GPOs ---

    def get_password_policy(self) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().get_password_policy()
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        p = self.db.query(SandboxPolicy).filter(SandboxPolicy.id == 1).first()
        return {
            "min_pwd_length": p.min_pwd_length,
            "pwd_history_length": p.pwd_history_length,
            "max_pwd_age_days": p.max_pwd_age_days,
            "min_pwd_age_days": p.min_pwd_age_days,
            "lockout_threshold": p.lockout_threshold,
            "lockout_duration_mins": p.lockout_duration_mins,
            "lockout_window_mins": p.lockout_window_mins,
            "complexity_enabled": p.complexity_enabled,
        }

    def update_password_policy(self, policy: dict[str, Any]) -> dict[str, Any]:
        if self.mode == "live":
            return self._live_client().update_password_policy(policy)
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        p = self.db.query(SandboxPolicy).filter(SandboxPolicy.id == 1).first()
        for k, v in policy.items():
            if hasattr(p, k):
                setattr(p, k, v)
        self.db.commit()
        return self.get_password_policy()

    def list_gpos(self) -> list[dict[str, Any]]:
        if self.mode == "live":
            return self._live_client().list_gpos()
        ensure_sandbox_seeded(self.db, self.config.base_dn, self.config.domain_name)
        gpos = self.db.query(SandboxGPO).all()
        return [
            {
                "guid": g.guid,
                "name": g.name,
                "linked_ou": g.linked_ou,
                "sysvol_path": g.sysvol_path,
                "version": g.version,
                "status": g.status,
                "description": g.description,
                "updated_at": g.updated_at.isoformat() if g.updated_at else None,
            }
            for g in gpos
        ]
