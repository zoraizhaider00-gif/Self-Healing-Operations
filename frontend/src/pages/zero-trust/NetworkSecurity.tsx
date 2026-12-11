import React, { useEffect, useState } from "react";
import { AlertCircle, Network, Shield, ShieldAlert } from "lucide-react";
import { Badge, Card } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { NetworkSecurityData } from "@/types";

export const NetworkSecurity: React.FC = () => {
  const [data, setData] = useState<NetworkSecurityData | null>(null);

  useEffect(() => {
    apiFetch<NetworkSecurityData>("/api/zero-trust/network-security").then(setData).catch(() => {});
  }, []);

  if (!data) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading network segmentation telemetry...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Network Security &amp; Micro-Segmentation</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Zero Trust VLAN segmentation policies, Cisco ACL rules, and blocked cross-department traffic visibility.
          </p>
        </div>
        <Badge tone="info">
          <Network className="h-3.5 w-3.5" />
          VLAN 10 / 20 / 30 / 99
        </Badge>
      </div>

      {/* Simulation vs Enforcement Distinction */}
      <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3.5 text-xs text-amber-900">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
        <div>
          <div className="font-semibold">Simulated Network vs. Real Application Enforcement</div>
          <p className="mt-0.5 leading-relaxed">{data.simulation_disclaimer}</p>
        </div>
      </div>

      {/* Department Network Segments */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
        {data.vlans.map((v) => (
          <Card key={v.vlan_id} className="p-4">
            <div className="flex items-center justify-between">
              <Badge tone="indigo">VLAN {v.vlan_id}</Badge>
              <span className="font-mono text-xs text-slate-500">{v.name}</span>
            </div>
            <div className="mt-3 font-semibold text-slate-900">{v.department}</div>
            <div className="mt-1 font-mono text-xs text-slate-600">{v.subnet}</div>
            <div className="mt-1 text-xs text-slate-500">Gateway: {v.gateway}</div>
            <div className="mt-0.5 text-[11px] text-slate-400">Ports: {v.switch_ports}</div>
          </Card>
        ))}
      </div>

      {/* Segmentation Policies & ACL Summary */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2">
            <Shield className="h-4 w-4 text-brand-600" />
            <h2 className="text-sm font-semibold text-slate-900">Zero Trust Segmentation Matrix</h2>
          </div>
          <div className="space-y-3 text-xs">
            {data.segmentation_policies.map((sp, i) => (
              <div key={i} className="rounded-lg border border-slate-200 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">
                    {sp.source} → {sp.destination}
                  </span>
                  <Badge tone={sp.policy === "DENY" ? "danger" : "success"}>{sp.policy}</Badge>
                </div>
                <div className="mt-1 text-slate-600">{sp.enforcement}</div>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-600" />
            <h2 className="text-sm font-semibold text-slate-900">Simulated Blocked Connections (Packet Tracer)</h2>
          </div>
          <div className="space-y-3 text-xs">
            {data.simulated_blocked_connections.map((b) => (
              <div key={b.id} className="rounded-lg border border-rose-200 bg-rose-50/50 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-900">
                    VLAN {b.source_vlan} ({b.source_ip}) → {b.dest_ip}
                  </span>
                  <Badge tone="warning">Simulated</Badge>
                </div>
                <div className="mt-1 text-slate-700">
                  ACL: <span className="font-mono">{b.acl}</span> · {b.action}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Real Application-Enforced Network Context Events */}
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-900">Backend Network-Context Denial Events</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">User</th>
                <th className="px-4 py-3">Source VLAN / IP</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">Decision</th>
                <th className="px-4 py-3">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.network_security_events.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                    No VLAN-context policy denials recorded yet.
                  </td>
                </tr>
              ) : (
                data.network_security_events.map((e) => (
                  <tr key={e.id}>
                    <td className="px-4 py-2.5 text-slate-500">{formatDateTime(e.created_at)}</td>
                    <td className="px-4 py-2.5 font-semibold text-slate-900">@{e.username}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">
                      VLAN {e.source_vlan} ({e.source_ip})
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-800">{e.resource}</td>
                    <td className="px-4 py-2.5">
                      <Badge tone="danger">{e.decision}</Badge>
                    </td>
                    <td className="px-4 py-2.5 text-slate-600">{e.reason}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
