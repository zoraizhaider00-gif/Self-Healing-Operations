import React, { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw, Search } from "lucide-react";
import { Badge, Button, Card, Input, Select } from "@/components/ui/Primitives";
import { apiFetch, getStoredToken } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { ActivityLogEntry } from "@/types";

export const LogsPage: React.FC = () => {
  const [logs, setLogs] = useState<ActivityLogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [modeFilter, setModeFilter] = useState("all");

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter !== "all") params.set("status_filter", statusFilter);
      if (modeFilter !== "all") params.set("mode_filter", modeFilter);
      const res = await apiFetch<{ items: ActivityLogEntry[] }>(`/api/logs?${params.toString()}`);
      setLogs(res.items);
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, modeFilter]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  const handleExportCsv = async () => {
    const token = getStoredToken();
    const res = await fetch("/api/logs/export", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "nexus_ad_activity_logs.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Administrative Activity Logs</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Immutable SQLite audit trail of authentication, user provisioning, policy edits, and directory changes.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadLogs} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button variant="secondary" onClick={handleExportCsv}>
            <Download className="h-4 w-4" />
            Export CSV
          </Button>
        </div>
      </div>

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="relative md:col-span-6">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by actor, action, target, or details..."
              className="pl-9"
            />
          </div>
          <div className="md:col-span-3">
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All Outcomes</option>
              <option value="success">Success</option>
              <option value="failure">Failure</option>
            </Select>
          </div>
          <div className="md:col-span-3">
            <Select value={modeFilter} onChange={(e) => setModeFilter(e.target.value)}>
              <option value="all">All Modes</option>
              <option value="live">Live Samba AD</option>
              <option value="sandbox">Offline Sandbox</option>
            </Select>
          </div>
        </div>
      </Card>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Target</th>
                <th className="px-4 py-3">Mode</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-sm text-slate-400">
                    {loading ? "Loading audit logs..." : "No activity records match the filters."}
                  </td>
                </tr>
              ) : (
                logs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-4 py-2.5 text-slate-500">
                      {formatDateTime(l.timestamp)}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-slate-900">@{l.actor_username}</td>
                    <td className="px-4 py-2.5 font-mono font-semibold text-slate-800">{l.action}</td>
                    <td className="px-4 py-2.5">
                      <span className="font-medium text-slate-800">{l.target_name}</span>
                      <span className="ml-1 text-slate-400">({l.target_type})</span>
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge tone={l.mode === "live" ? "indigo" : "warning"}>{l.mode}</Badge>
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge tone={l.status === "success" ? "success" : "danger"}>{l.status}</Badge>
                    </td>
                    <td className="max-w-xs truncate px-4 py-2.5 font-mono text-[11px] text-slate-500" title={l.details}>
                      {l.details || "—"}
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
