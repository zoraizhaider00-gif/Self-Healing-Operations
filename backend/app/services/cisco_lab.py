"""Structured Cisco Packet Tracer Enterprise Network Lab specification."""

from __future__ import annotations

from typing import Any


def get_cisco_lab_blueprint() -> dict[str, Any]:
    return {
        "title": "Enterprise Segmented VLAN & Inter-VLAN Routing Lab",
        "simulation_notice": (
            "Cisco Packet Tracer is an isolated network simulation environment. "
            "Server-PT demonstrates simulated DHCP, DNS, HTTP, FTP, and Syslog services inside Packet Tracer "
            "and is NOT directly bridged to the VMware Workstation Ubuntu Samba AD DC VM."
        ),
        "devices": [
            {"id": "R1", "name": "HQ-Core-R1", "model": "Cisco 2911 / ISR4321", "role": "Inter-VLAN Router (Router-on-a-Stick) & ACL Enforcement"},
            {"id": "SW1", "name": "HQ-Access-SW1", "model": "Cisco 2960-24TT", "role": "Layer 2 VLAN Access & 802.1Q Trunk Switch"},
            {"id": "SRV-PT", "name": "HQ-Services-PT", "model": "Server-PT", "role": "Simulated DHCP, DNS, HTTP, FTP, Syslog Server (VLAN 99)"},
            {"id": "PC-IT-1", "name": "IT-PC01", "model": "PC-PT", "role": "IT Workstation (VLAN 10)"},
            {"id": "PC-IT-2", "name": "IT-PC02", "model": "PC-PT", "role": "IT Workstation (VLAN 10)"},
            {"id": "PC-HR-1", "name": "HR-PC01", "model": "PC-PT", "role": "HR Workstation (VLAN 20)"},
            {"id": "PC-HR-2", "name": "HR-PC02", "model": "PC-PT", "role": "HR Workstation (VLAN 20)"},
            {"id": "PC-FIN-1", "name": "FIN-PC01", "model": "PC-PT", "role": "Finance Workstation (VLAN 30)"},
            {"id": "PC-FIN-2", "name": "FIN-PC02", "model": "PC-PT", "role": "Finance Workstation (VLAN 30)"},
        ],
        "vlans": [
            {
                "vlan_id": 10,
                "name": "IT_DEPT",
                "department": "Information Technology",
                "subnet": "192.168.10.0/24",
                "gateway": "192.168.10.1",
                "dhcp_pool": "192.168.10.10 - 192.168.10.200",
                "switch_ports": "Fa0/1 - Fa0/6",
            },
            {
                "vlan_id": 20,
                "name": "HR_DEPT",
                "department": "Human Resources",
                "subnet": "192.168.20.0/24",
                "gateway": "192.168.20.1",
                "dhcp_pool": "192.168.20.10 - 192.168.20.200",
                "switch_ports": "Fa0/7 - Fa0/12",
            },
            {
                "vlan_id": 30,
                "name": "FINANCE_DEPT",
                "department": "Finance",
                "subnet": "192.168.30.0/24",
                "gateway": "192.168.30.1",
                "dhcp_pool": "192.168.30.10 - 192.168.30.200",
                "switch_ports": "Fa0/13 - Fa0/18",
            },
            {
                "vlan_id": 99,
                "name": "MGMT_SERVERS",
                "department": "Core Infrastructure / Server-PT",
                "subnet": "192.168.99.0/24",
                "gateway": "192.168.99.1",
                "dhcp_pool": "Static Assignments Only",
                "switch_ports": "Fa0/24 (Server-PT), Gi0/1 (Trunk to R1)",
            },
        ],
        "ip_table": [
            {"device": "HQ-Core-R1", "interface": "Gi0/0.10", "ip": "192.168.10.1", "mask": "255.255.255.0", "vlan": 10, "notes": "IT Default Gateway"},
            {"device": "HQ-Core-R1", "interface": "Gi0/0.20", "ip": "192.168.20.1", "mask": "255.255.255.0", "vlan": 20, "notes": "HR Default Gateway"},
            {"device": "HQ-Core-R1", "interface": "Gi0/0.30", "ip": "192.168.30.1", "mask": "255.255.255.0", "vlan": 30, "notes": "Finance Default Gateway"},
            {"device": "HQ-Core-R1", "interface": "Gi0/0.99", "ip": "192.168.99.1", "mask": "255.255.255.0", "vlan": 99, "notes": "Management & Server Gateway"},
            {"device": "HQ-Access-SW1", "interface": "VLAN 99 SVI", "ip": "192.168.99.2", "mask": "255.255.255.0", "vlan": 99, "notes": "Switch Management SVI"},
            {"device": "HQ-Services-PT", "interface": "FastEthernet0", "ip": "192.168.99.10", "mask": "255.255.255.0", "vlan": 99, "notes": "DHCP, DNS, HTTP, FTP, Syslog"},
            {"device": "IT-PC01 / PC02", "interface": "FastEthernet0", "ip": "DHCP (192.168.10.10+)", "mask": "255.255.255.0", "vlan": 10, "notes": "DNS: 192.168.99.10"},
            {"device": "HR-PC01 / PC02", "interface": "FastEthernet0", "ip": "DHCP (192.168.20.10+)", "mask": "255.255.255.0", "vlan": 20, "notes": "DNS: 192.168.99.10"},
            {"device": "FIN-PC01 / PC02", "interface": "FastEthernet0", "ip": "DHCP (192.168.30.10+)", "mask": "255.255.255.0", "vlan": 30, "notes": "DNS: 192.168.99.10"},
        ],
        "acl_rules": [
            {
                "acl_name": "FINANCE_ISOLATION_IN",
                "applied_on": "R1 Gi0/0.30 (inbound) & outbound protection on Gi0/0.30",
                "rule": "Permit IT (192.168.10.0/24) -> Finance (192.168.30.0/24) for IT support & management",
                "effect": "Allow",
            },
            {
                "acl_name": "FINANCE_PROTECT_OUT",
                "applied_on": "R1 Gi0/0.30 out",
                "rule": "Deny HR (192.168.20.0/24) -> Finance (192.168.30.0/24)",
                "effect": "Deny",
            },
            {
                "acl_name": "HR_ISOLATION_OUT",
                "applied_on": "R1 Gi0/0.20 out",
                "rule": "Deny Finance (192.168.30.0/24) -> HR (192.168.20.0/24)",
                "effect": "Deny",
            },
            {
                "acl_name": "SERVER_SERVICES_IN",
                "applied_on": "All department subinterfaces",
                "rule": "Permit DHCP, DNS (53), HTTP (80), FTP (20-21), Syslog (514) to Server-PT (192.168.99.10)",
                "effect": "Allow",
            },
        ],
        "router_ios": """enable
configure terminal
hostname HQ-Core-R1
no ip domain-lookup

interface GigabitEthernet0/0
 no ip address
 no shutdown

interface GigabitEthernet0/0.10
 description IT Department VLAN 10
 encapsulation dot1Q 10
 ip address 192.168.10.1 255.255.255.0
 ip helper-address 192.168.99.10

interface GigabitEthernet0/0.20
 description HR Department VLAN 20
 encapsulation dot1Q 20
 ip address 192.168.20.1 255.255.255.0
 ip helper-address 192.168.99.10
 ip access-group HR_PROTECT_OUT out

interface GigabitEthernet0/0.30
 description Finance Department VLAN 30
 encapsulation dot1Q 30
 ip address 192.168.30.1 255.255.255.0
 ip helper-address 192.168.99.10
 ip access-group FINANCE_PROTECT_OUT out

interface GigabitEthernet0/0.99
 description Management & Server-PT VLAN 99
 encapsulation dot1Q 99 native
 ip address 192.168.99.1 255.255.255.0

! --- Extended ACLs for Departmental Segmentation ---
ip access-list extended FINANCE_PROTECT_OUT
 remark Block HR from reaching Finance workstations directly
 deny ip 192.168.20.0 0.0.0.255 192.168.30.0 0.0.0.255 log
 permit ip any any

ip access-list extended HR_PROTECT_OUT
 remark Block Finance from reaching HR workstations directly
 deny ip 192.168.30.0 0.0.0.255 192.168.20.0 0.0.0.255 log
 permit ip any any

! --- Syslog Forwarding to Server-PT ---
logging host 192.168.99.10
logging trap informational

end
write memory""",
        "switch_ios": """enable
configure terminal
hostname HQ-Access-SW1
no ip domain-lookup

vlan 10
 name IT_DEPT
vlan 20
 name HR_DEPT
vlan 30
 name FINANCE_DEPT
vlan 99
 name MGMT_SERVERS

interface range FastEthernet0/1 - 6
 description IT Department Ports
 switchport mode access
 switchport access vlan 10
 spanning-tree portfast

interface range FastEthernet0/7 - 12
 description HR Department Ports
 switchport mode access
 switchport access vlan 20
 spanning-tree portfast

interface range FastEthernet0/13 - 18
 description Finance Department Ports
 switchport mode access
 switchport access vlan 30
 spanning-tree portfast

interface FastEthernet0/24
 description HQ-Services-PT Server
 switchport mode access
 switchport access vlan 99
 spanning-tree portfast

interface GigabitEthernet0/1
 description 802.1Q Trunk to HQ-Core-R1
 switchport mode trunk
 switchport trunk native vlan 99
 switchport trunk allowed vlan 10,20,30,99

interface vlan 99
 ip address 192.168.99.2 255.255.255.0
 no shutdown

ip default-gateway 192.168.99.1
end
write memory""",
        "server_pt_services": [
            {
                "service": "DHCP",
                "status": "Enabled",
                "details": "Create 3 pools: VLAN10_IT (GW 192.168.10.1, Start 192.168.10.10, DNS 192.168.99.10), VLAN20_HR (GW 192.168.20.1, Start 192.168.20.10, DNS 192.168.99.10), VLAN30_FIN (GW 192.168.30.1, Start 192.168.30.10, DNS 192.168.99.10). Router uses ip helper-address 192.168.99.10.",
            },
            {
                "service": "DNS",
                "status": "Enabled",
                "details": "Add A-records: intranet.corp.local -> 192.168.99.10, files.corp.local -> 192.168.99.10, gateway-it.corp.local -> 192.168.10.1.",
            },
            {
                "service": "HTTP",
                "status": "Enabled",
                "details": "Serve internal enterprise intranet welcome page at http://intranet.corp.local (192.168.99.10).",
            },
            {
                "service": "FTP",
                "status": "Enabled",
                "details": "Create lab service accounts (it_admin, hr_user, fin_user) with appropriate Read/Write permissions for file transfer tests.",
            },
            {
                "service": "SYSLOG",
                "status": "Enabled",
                "details": "Receives router interface & ACL deny log events forwarded from HQ-Core-R1 (logging host 192.168.99.10).",
            },
        ],
        "verification_tests": [
            {"id": "T1", "test": "Verify DHCP Lease Acquisition", "command": "ipconfig /all (on IT-PC01, HR-PC01, FIN-PC01)", "expected": "Each PC receives an IP in its respective VLAN subnet with DNS 192.168.99.10."},
            {"id": "T2", "test": "Verify Inter-VLAN Routing to Server-PT", "command": "ping 192.168.99.10", "expected": "All three departments (VLAN 10, 20, 30) receive 100% ICMP replies."},
            {"id": "T3", "test": "Verify IT Administrative Access to Finance", "command": "ping 192.168.30.10 (from IT-PC01)", "expected": "Success — IT is permitted to reach Finance for administrative support."},
            {"id": "T4", "test": "Verify ACL Segmentation (HR blocked from Finance)", "command": "ping 192.168.30.10 (from HR-PC01)", "expected": "Destination host unreachable / Request timed out; ACL hit counter increments on R1."},
            {"id": "T5", "test": "Verify DNS & HTTP Intranet Access", "command": "Web Browser -> http://intranet.corp.local", "expected": "Resolves via Server-PT DNS and renders the corporate portal page."},
            {"id": "T6", "test": "Verify Syslog Event Capture", "command": "show access-lists (on R1) & check Server-PT Syslog tab", "expected": "ACL deny matches appear in Server-PT Syslog viewer."},
        ],
    }
