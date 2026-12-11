import React, { useEffect, useState } from "react";
import { AlertCircle, Check, CheckCircle2, Copy, Network, Server, Shield } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { CiscoLabBlueprint } from "@/types";

export const CiscoLabPage: React.FC = () => {
  const [lab, setLab] = useState<CiscoLabBlueprint | null>(null);
  const [copiedTarget, setCopiedTarget] = useState<string | null>(null);
  const [checkedTests, setCheckedTests] = useState<Record<string, boolean>>({});

  useEffect(() => {
    apiFetch<CiscoLabBlueprint>("/api/network/cisco-lab").then(setLab).catch(() => {});
  }, []);

  const copyConfig = async (label: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedTarget(label);
    window.setTimeout(() => setCopiedTarget(null), 2000);
  };

  if (!lab) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading Cisco Network Lab blueprint...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Cisco Packet Tracer Network Lab</h1>
          <p className="mt-0.5 text-sm text-slate-500">{lab.title}</p>
        </div>
        <Badge tone="info">
          <Network className="h-3.5 w-3.5" />
          Simulated Enterprise VLAN Topology
        </Badge>
      </div>

      {/* Explicit Separation Notice */}
      <div className="flex items-start gap-3 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3.5 text-sm text-sky-900">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-sky-600" />
        <div>
          <div className="font-semibold">Simulation Boundary &amp; Architecture Separation</div>
          <p className="mt-0.5 text-xs leading-relaxed text-sky-800">{lab.simulation_notice}</p>
        </div>
      </div>

      {/* Interactive SVG Topology Diagram */}
      <Card className="p-6">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Enterprise Network Topology</h2>
            <p className="text-xs text-slate-500">Router-on-a-Stick (802.1Q Trunk) + 3 Department VLANs + Server-PT</p>
          </div>
          <span className="font-mono text-xs text-slate-500">Trunk: Gi0/1 ↔ Gi0/0 (VLAN 10, 20, 30, 99)</span>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-slate-950 p-4">
          <svg viewBox="0 0 920 340" className="mx-auto w-full max-w-4xl">
            {/* Links */}
            <line x1="460" y1="70" x2="460" y2="145" stroke="#38bdf8" strokeWidth="3" />
            <text x="470" y="112" fill="#7dd3fc" fontSize="11" fontFamily="monospace">
              802.1Q Trunk (Gi0/0 ↔ Gi0/1)
            </text>

            {/* Switch to Server-PT */}
            <line x1="535" y1="170" x2="730" y2="170" stroke="#a78bfa" strokeWidth="2.5" />
            <text x="580" y="160" fill="#c4b5fd" fontSize="10" fontFamily="monospace">
              Fa0/24 · VLAN 99
            </text>

            {/* Switch to 3 VLAN groups */}
            <line x1="415" y1="195" x2="170" y2="255" stroke="#34d399" strokeWidth="2.5" />
            <line x1="460" y1="195" x2="460" y2="255" stroke="#fbbf24" strokeWidth="2.5" />
            <line x1="505" y1="195" x2="750" y2="255" stroke="#fb7185" strokeWidth="2.5" />

            {/* Router HQ-Core-R1 */}
            <rect x="365" y="20" width="190" height="52" rx="10" fill="#1e293b" stroke="#38bdf8" strokeWidth="2" />
            <text x="460" y="43" textAnchor="middle" fill="#f8fafc" fontSize="13" fontWeight="bold">
              HQ-Core-R1 (Router)
            </text>
            <text x="460" y="60" textAnchor="middle" fill="#94a3b8" fontSize="10" fontFamily="monospace">
              Inter-VLAN + Extended ACLs
            </text>

            {/* Switch HQ-Access-SW1 */}
            <rect x="370" y="145" width="180" height="50" rx="10" fill="#1e293b" stroke="#60a5fa" strokeWidth="2" />
            <text x="460" y="167" textAnchor="middle" fill="#f8fafc" fontSize="13" fontWeight="bold">
              HQ-Access-SW1 (2960)
            </text>
            <text x="460" y="184" textAnchor="middle" fill="#94a3b8" fontSize="10" fontFamily="monospace">
              SVI VLAN 99: 192.168.99.2
            </text>

            {/* Server-PT */}
            <rect x="720" y="138" width="175" height="62" rx="10" fill="#1e1b4b" stroke="#a78bfa" strokeWidth="2" />
            <text x="807" y="160" textAnchor="middle" fill="#f8fafc" fontSize="12" fontWeight="bold">
              HQ-Services-PT
            </text>
            <text x="807" y="176" textAnchor="middle" fill="#c4b5fd" fontSize="10" fontFamily="monospace">
              192.168.99.10 (VLAN 99)
            </text>
            <text x="807" y="191" textAnchor="middle" fill="#94a3b8" fontSize="9">
              DHCP · DNS · HTTP · FTP · Syslog
            </text>

            {/* VLAN 10 IT */}
            <rect x="45" y="255" width="250" height="68" rx="10" fill="#064e3b" stroke="#34d399" strokeWidth="2" />
            <text x="170" y="277" textAnchor="middle" fill="#ecfdf5" fontSize="12" fontWeight="bold">
              VLAN 10 — Information Technology
            </text>
            <text x="170" y="294" textAnchor="middle" fill="#a7f3d0" fontSize="10" fontFamily="monospace">
              192.168.10.0/24 · GW .1
            </text>
            <text x="170" y="310" textAnchor="middle" fill="#6ee7b7" fontSize="10">
              IT-PC01, IT-PC02 (Fa0/1-6)
            </text>

            {/* VLAN 20 HR */}
            <rect x="335" y="255" width="250" height="68" rx="10" fill="#451a03" stroke="#fbbf24" strokeWidth="2" />
            <text x="460" y="277" textAnchor="middle" fill="#fffbeb" fontSize="12" fontWeight="bold">
              VLAN 20 — Human Resources
            </text>
            <text x="460" y="294" textAnchor="middle" fill="#fde68a" fontSize="10" fontFamily="monospace">
              192.168.20.0/24 · GW .1
            </text>
            <text x="460" y="310" textAnchor="middle" fill="#fcd34d" fontSize="10">
              HR-PC01, HR-PC02 (Fa0/7-12)
            </text>

            {/* VLAN 30 Finance */}
            <rect x="625" y="255" width="250" height="68" rx="10" fill="#4c0519" stroke="#fb7185" strokeWidth="2" />
            <text x="750" y="277" textAnchor="middle" fill="#fff1f2" fontSize="12" fontWeight="bold">
              VLAN 30 — Finance
            </text>
            <text x="750" y="294" textAnchor="middle" fill="#fecdd3" fontSize="10" fontFamily="monospace">
              192.168.30.0/24 · GW .1
            </text>
            <text x="750" y="310" textAnchor="middle" fill="#fda4af" fontSize="10">
              FIN-PC01, FIN-PC02 (Fa0/13-18)
            </text>
          </svg>
        </div>
      </Card>

      {/* VLANs & IP Addressing Table */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">VLAN Allocation Table</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">VLAN</th>
                  <th className="px-4 py-2.5">Department</th>
                  <th className="px-4 py-2.5">Subnet</th>
                  <th className="px-4 py-2.5">Switch Ports</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {lab.vlans.map((v) => (
                  <tr key={v.vlan_id}>
                    <td className="px-4 py-2.5 font-mono font-semibold text-brand-700">VLAN {v.vlan_id}</td>
                    <td className="px-4 py-2.5 font-medium text-slate-800">{v.department}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-600">{v.subnet}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-500">{v.switch_ports}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="overflow-hidden">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">IP Addressing Plan</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Device</th>
                  <th className="px-4 py-2.5">Interface</th>
                  <th className="px-4 py-2.5">IP Address</th>
                  <th className="px-4 py-2.5">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {lab.ip_table.map((row, idx) => (
                  <tr key={idx}>
                    <td className="px-4 py-2 font-medium text-slate-800">{row.device}</td>
                    <td className="px-4 py-2 font-mono text-slate-600">{row.interface}</td>
                    <td className="px-4 py-2 font-mono text-slate-900">{row.ip}</td>
                    <td className="px-4 py-2 text-slate-500">{row.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      {/* Router & Switch IOS Configurations */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="flex flex-col overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Router IOS Configuration (HQ-Core-R1)</h2>
              <p className="text-xs text-slate-500">Subinterfaces, ip helper-address, Extended ACLs, Syslog</p>
            </div>
            <Button size="sm" variant="outline" onClick={() => copyConfig("router", lab.router_ios)}>
              {copiedTarget === "router" ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedTarget === "router" ? "Copied" : "Copy IOS"}
            </Button>
          </div>
          <pre className="max-h-96 overflow-auto bg-slate-950 p-4 font-mono text-xs leading-relaxed text-emerald-300">
            {lab.router_ios}
          </pre>
        </Card>

        <Card className="flex flex-col overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Switch IOS Configuration (HQ-Access-SW1)</h2>
              <p className="text-xs text-slate-500">VLANs 10/20/30/99, Access Ports, 802.1Q Trunk</p>
            </div>
            <Button size="sm" variant="outline" onClick={() => copyConfig("switch", lab.switch_ios)}>
              {copiedTarget === "switch" ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedTarget === "switch" ? "Copied" : "Copy IOS"}
            </Button>
          </div>
          <pre className="max-h-96 overflow-auto bg-slate-950 p-4 font-mono text-xs leading-relaxed text-sky-300">
            {lab.switch_ios}
          </pre>
        </Card>
      </div>

      {/* ACL Rules & Server-PT Services */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2">
            <Shield className="h-4 w-4 text-rose-600" />
            <h2 className="text-sm font-semibold text-slate-900">Access Control List (ACL) Security Matrix</h2>
          </div>
          <div className="space-y-3">
            {lab.acl_rules.map((a) => (
              <div key={a.acl_name} className="rounded-lg border border-slate-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-900">{a.acl_name}</span>
                  <Badge tone={a.effect === "Allow" ? "success" : "danger"}>{a.effect}</Badge>
                </div>
                <div className="mt-1 text-slate-700">{a.rule}</div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">Applied: {a.applied_on}</div>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2">
            <Server className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Server-PT Network Services Setup</h2>
          </div>
          <div className="space-y-3">
            {lab.server_pt_services.map((s) => (
              <div key={s.service} className="rounded-lg border border-slate-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">{s.service}</span>
                  <Badge tone="success">{s.status}</Badge>
                </div>
                <p className="mt-1 leading-relaxed text-slate-600">{s.details}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Interactive Packet Tracer Verification Checklist */}
      <Card className="p-5">
        <div className="mb-3 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <h2 className="text-sm font-semibold text-slate-900">Packet Tracer Network Verification Checklist</h2>
        </div>
        <div className="divide-y divide-slate-100">
          {lab.verification_tests.map((t) => (
            <label key={t.id} className="flex cursor-pointer items-start gap-3 py-3 text-xs">
              <input
                type="checkbox"
                checked={Boolean(checkedTests[t.id])}
                onChange={(e) => setCheckedTests({ ...checkedTests, [t.id]: e.target.checked })}
                className="mt-0.5"
              />
              <div className="flex-1">
                <div className="font-semibold text-slate-900">
                  {t.id}: {t.test}
                </div>
                <div className="mt-0.5 font-mono text-[11px] text-brand-700">{t.command}</div>
                <div className="mt-0.5 text-slate-500">Expected: {t.expected}</div>
              </div>
            </label>
          ))}
        </div>
      </Card>
    </div>
  );
};
