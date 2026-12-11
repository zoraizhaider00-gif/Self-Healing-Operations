# Cisco Network Segmentation & Zero Trust Alignment

## Segmented VLAN Topology
- **VLAN 10 (`IT_DEPT`)**: `192.168.10.0/24` — Information Technology administrators
- **VLAN 20 (`HR_DEPT`)**: `192.168.20.0/24` — Human Resources workstations
- **VLAN 30 (`FINANCE_DEPT`)**: `192.168.30.0/24` — Finance workstations
- **VLAN 99 (`MGMT_SERVERS`)**: `192.168.99.0/24` — Switch SVI & `Server-PT` (`192.168.99.10`)

## Enforced Packet Tracer ACL Policies (`cisco/router-r1.ios`)
- `FINANCE_PROTECT_OUT`: Blocks HR (`192.168.20.0/24`) from accessing Finance (`192.168.30.0/24`), while permitting IT (`192.168.10.0/24`) management reachability.
- `HR_PROTECT_OUT`: Blocks Finance (`192.168.30.0/24`) from directly accessing HR (`192.168.20.0/24`).
- Syslog events are forwarded to `Server-PT` (`192.168.99.10`).

## Critical Boundary Distinction
Cisco Packet Tracer is an **isolated network simulation**. Packet Tracer router ACLs do **not** inspect or filter real IP traffic between your Windows 10 Pro host and your VMware Workstation Ubuntu Samba AD DC VM. Real application-layer authorization and VLAN-context policy enforcement in NEXUS AD MANAGER are executed by the Python backend `ZeroTrustPolicyEngine`.
