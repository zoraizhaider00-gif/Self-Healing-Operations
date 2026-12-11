# Cisco Packet Tracer Enterprise Network Simulation Guide

> [!NOTE]
> **Simulation Boundary Notice**
> Cisco Packet Tracer is an isolated network simulation environment. `Server-PT` demonstrates simulated DHCP, DNS, HTTP, FTP, and Syslog services inside Packet Tracer and is **not** directly connected to the VMware Workstation Ubuntu Samba AD DC VM.
> Also note: no binary `.pkt` file has been pre-generated or fabricated in this repository; follow the step-by-step instructions below and paste the verified IOS scripts from `cisco/router-r1.ios` and `cisco/switch-sw1.ios` directly into Packet Tracer.

---

## 1. Topology Overview

Devices required in Cisco Packet Tracer:
- **1x Cisco Router**: `2911` or `ISR4321` (`HQ-Core-R1`)
- **1x Cisco Switch**: `2960-24TT` (`HQ-Access-SW1`)
- **1x Server**: `Server-PT` (`HQ-Services-PT`)
- **6x PCs**: `PC-PT` (`IT-PC01`, `IT-PC02`, `HR-PC01`, `HR-PC02`, `FIN-PC01`, `FIN-PC02`)

Cabling (Copper Straight-Through):
- `HQ-Core-R1` (`GigabitEthernet0/0`) ↔ `HQ-Access-SW1` (`GigabitEthernet0/1`) — **802.1Q Trunk**
- `HQ-Access-SW1` (`FastEthernet0/24`) ↔ `HQ-Services-PT` (`FastEthernet0`) — **VLAN 99**
- `HQ-Access-SW1` (`FastEthernet0/1 - 2`) ↔ `IT-PC01`, `IT-PC02` — **VLAN 10**
- `HQ-Access-SW1` (`FastEthernet0/7 - 8`) ↔ `HR-PC01`, `HR-PC02` — **VLAN 20**
- `HQ-Access-SW1` (`FastEthernet0/13 - 14`) ↔ `FIN-PC01`, `FIN-PC02` — **VLAN 30**

---

## 2. VLAN & IP Addressing Table

| VLAN ID | Name | Department | Subnet | Default Gateway | DHCP Range / Host IP | Switch Ports |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **10** | `IT_DEPT` | Information Technology | `192.168.10.0/24` | `192.168.10.1` | `192.168.10.10 - .200` | `Fa0/1 - Fa0/6` |
| **20** | `HR_DEPT` | Human Resources | `192.168.20.0/24` | `192.168.20.1` | `192.168.20.10 - .200` | `Fa0/7 - Fa0/12` |
| **30** | `FINANCE_DEPT` | Finance | `192.168.30.0/24` | `192.168.30.1` | `192.168.30.10 - .200` | `Fa0/13 - Fa0/18` |
| **99** | `MGMT_SERVERS` | Infrastructure / Server-PT | `192.168.99.0/24` | `192.168.99.1` | SW1: `.2`, Server-PT: `.10` | `Fa0/24`, `Gi0/1` |

---

## 3. Switch Configuration (`HQ-Access-SW1`)

Open `HQ-Access-SW1` -> **CLI** tab and paste the configuration from [`cisco/switch-sw1.ios`](../cisco/switch-sw1.ios).

---

## 4. Router Configuration (`HQ-Core-R1`)

Open `HQ-Core-R1` -> **CLI** tab and paste the configuration from [`cisco/router-r1.ios`](../cisco/router-r1.ios).

This configures:
- **Router-on-a-Stick** 802.1Q subinterfaces (`Gi0/0.10`, `Gi0/0.20`, `Gi0/0.30`, `Gi0/0.99`)
- **DHCP Relay** (`ip helper-address 192.168.99.10`) so VLAN 10, 20, and 30 workstations receive IPs from `Server-PT`
- **Extended ACLs**:
  - `FINANCE_PROTECT_OUT`: Blocks HR (`192.168.20.0/24`) from accessing Finance (`192.168.30.0/24`), while allowing IT (`192.168.10.0/24`) administrative access.
  - `HR_PROTECT_OUT`: Blocks Finance (`192.168.30.0/24`) from directly reaching HR (`192.168.20.0/24`).
- **Syslog Forwarding**: `logging host 192.168.99.10`

---

## 5. Server-PT (`HQ-Services-PT`) Setup

1. **Desktop -> IP Configuration**:
   - IP Address: `192.168.99.10`
   - Subnet Mask: `255.255.255.0`
   - Default Gateway: `192.168.99.1`
   - DNS Server: `192.168.99.10`
2. **Services -> DHCP** (Turn **ON** and create 3 pools):
   - `VLAN10_IT`: Gateway `192.168.10.1`, DNS `192.168.99.10`, Start IP `192.168.10.10`, Mask `255.255.255.0`
   - `VLAN20_HR`: Gateway `192.168.20.1`, DNS `192.168.99.10`, Start IP `192.168.20.10`, Mask `255.255.255.0`
   - `VLAN30_FIN`: Gateway `192.168.30.1`, DNS `192.168.99.10`, Start IP `192.168.30.10`, Mask `255.255.255.0`
3. **Services -> DNS** (Turn **ON**):
   - Add A record: `intranet.corp.local` -> `192.168.99.10`
   - Add A record: `files.corp.local` -> `192.168.99.10`
4. **Services -> HTTP** (Turn **ON**):
   - Edit `index.html` with an internal Nexus Enterprise Intranet page.
5. **Services -> FTP** (Turn **ON**):
   - Create users `it_admin`, `hr_user`, `fin_user` with Read/Write/List permissions.
6. **Services -> SYSLOG** (Turn **ON**):
   - Keep enabled to capture ACL deny & interface events from `HQ-Core-R1`.

---

## 6. Verification & Testing Guide

Set all 6 PCs (`IT-PC01..`, `HR-PC01..`, `FIN-PC01..`) to **DHCP** under Desktop -> IP Configuration, then run:

1. **Verify DHCP & Gateway**:
   - `ipconfig /all` on each PC confirms `192.168.10.x`, `192.168.20.x`, or `192.168.30.x` with DNS `192.168.99.10`.
2. **Verify Inter-VLAN Routing to Server-PT**:
   - `ping 192.168.99.10` from all three departments -> **Success**.
3. **Verify IT Administrative Reachability to Finance**:
   - From `IT-PC01`, `ping 192.168.30.10` -> **Success**.
4. **Verify Departmental ACL Isolation**:
   - From `HR-PC01`, `ping 192.168.30.10` -> **Request timed out / Unreachable**.
   - On `HQ-Core-R1`, run `show access-lists` to verify hit counts on `FINANCE_PROTECT_OUT`.
5. **Verify DNS + HTTP**:
   - On `IT-PC01` -> Web Browser -> `http://intranet.corp.local` -> Displays the corporate page.
6. **Verify Syslog**:
   - Check `HQ-Services-PT` -> Services -> SYSLOG to confirm log messages from `192.168.99.1`.
