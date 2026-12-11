import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Badge, Button, Card, Select } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { AccessLogItem } from "@/types";

export const AccessHistory: React.FC = () => {
  const [logs, setLogs] = useState<AccessLogItem[]>([]);
  const [decision, setDecision] = useState("all");
  const [resource, setResource] = useState("all");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (decision !== "all") params.set("decision", decision);
      if (resource !== "all") params.set("resource", resource);
      const res = await apiFetch<{ items: AccessLogItem[] }>(`/api/zero-trust/access-logs?${params.toString()}`);
      setLogs(res.items);
    } finally {
      setLoading(false);
    }
  }, [decision, resource]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Access Request History</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Complete Zero Trust Policy Engine decision audit trail across users, devices, VLANs, and resources.
          </p>
        </div>
        <Button variant="outline" onClick={load} disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:w-1/2">
          <Select value={decision} onChange={(e) => setDecision(e.target.value)}>
            <option value="all">All Decisions</option>
            <option value="ALLOW">ALLOW</option>
            <option value="DENY">DENY</option>
            <option value="REQUIRE_MFA">REQUIRE_MFA</option>
            <option value="REQUIRE_ADMIN_APPROVAL">REQUIRE_ADMIN_APPROVAL</option>
          </Select>
          <Select value={resource} onChange={(e) => setResource(e.target.value)}>
            <option value="all">All Resources</option>
            <option value="HR_PORTAL">HR_PORTAL</option>
            <option value="FINANCE_ERP">FINANCE_ERP</option>
            <option value="IT_MGMT_CONSOLE">IT_MGMT_CONSOLE</option>
            <option value="EMPLOYEE_RECORDS">EMPLOYEE_RECORDS</option>
          </Select>
        </div>
      </Card>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Request ID</th>
                <th className="px-4 py-3">User / Dept</th>
                <th className="px-4 py-3">Device</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">VLAN / MFA</th>
                <th className="px-4 py-3">Policy</th>
                <th className="px-4 py-3">Decision</th>
                <th className="px-4 py-3">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-slate-400">
                    No Zero Trust access evaluations recorded yet.
                  </td>
                </tr>
              ) : (
                logs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-4 py-2.5 text-slate-500">{formatDateTime(l.created_at)}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">{l.request_id}</td>
                    <td className="px-4 py-2.5">
                      <div className="font-semibold text-slate-900">@{l.username}</div>
                      <div className="text-slate-400">{l.user_department || "—"}</div>
                    </td>
                    <td className="px-4 py-2.5">
                      <div>{l.device_name}</div>
                      <div className="text-slate-400">{l.device_trust_status}</div>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-800">{l.resource}</td>
                    <td className="px-4 py-2.5">
                      <div>{l.source_vlan ? `VLAN ${l.source_vlan}` : "—"}</div>
                      <div className="text-slate-400">MFA: {l.mfa_verified ? "Yes" : "No"}</div>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-600">{l.policy_name}</td>
                    <td className="px-4 py-2.5">
                      <Badge
                        tone={
                          l.decision === "ALLOW" ? "success" : l.decision === "DENY" ? "danger" : "warning"
                        }
                      >
                        {l.decision}
                      </Badge>
                    </td>
                    <td className="max-w-xs truncate px-4 py-2.5 text-slate-600" title={l.reason}>
                      {l.reason}
                    </td>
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
