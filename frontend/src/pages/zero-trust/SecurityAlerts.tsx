import React, { useCallback, useEffect, useState } from "react";
import { Check, CheckCheck, Plus, RefreshCw, ShieldAlert } from "lucide-react";
import { Badge, Button, Card, FieldLabel, Input, Modal, Select } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { SecurityAlertItem } from "@/types";

export const SecurityAlerts: React.FC = () => {
  const [alerts, setAlerts] = useState<SecurityAlertItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [showSimModal, setShowSimModal] = useState(false);
  const [simForm, setSimForm] = useState({
    severity: "high",
    title: "Untrusted device attempted to access Finance resources.",
    description: "Simulated red-team drill verifying Zero Trust alert pipeline.",
    username: "smalik",
    resource: "FINANCE_ERP",
  });

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (statusFilter !== "all") params.set("status_filter", statusFilter);
      if (severityFilter !== "all") params.set("severity_filter", severityFilter);
      const res = await apiFetch<{ items: SecurityAlertItem[] }>(
        `/api/zero-trust/security-alerts?${params.toString()}`
      );
      setAlerts(res.items);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, severityFilter]);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  const handleAlertState = async (id: number, action: "acknowledge" | "resolve") => {
    await apiFetch(`/api/zero-trust/security-alerts/${id}/${action}`, { method: "POST" });
    await loadAlerts();
  };

  const handleSimulate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/zero-trust/security-alerts/simulate", {
      method: "POST",
      body: JSON.stringify(simForm),
    });
    setShowSimModal(false);
    await loadAlerts();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Security Monitoring &amp; Alerts</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Track repeated failed logins, untrusted device access, MFA failures, and unauthorized access attempts.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadAlerts} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Button variant="secondary" onClick={() => setShowSimModal(true)}>
            <Plus className="h-4 w-4" /> Simulate Drill Alert
          </Button>
        </div>
      </div>

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:w-1/2">
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All Statuses</option>
            <option value="open">Open</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="resolved">Resolved</option>
          </Select>
          <Select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
            <option value="all">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </Select>
        </div>
      </Card>

      <div className="space-y-3">
        {alerts.length === 0 ? (
          <Card className="py-12 text-center text-sm text-slate-400">No security alerts match the selected filters.</Card>
        ) : (
          alerts.map((a) => (
            <Card key={a.id} className="flex flex-wrap items-start justify-between gap-4 p-4">
              <div className="flex items-start gap-3">
                <div
                  className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
                    a.severity === "critical" || a.severity === "high"
                      ? "bg-rose-50 text-rose-600"
                      : "bg-amber-50 text-amber-600"
                  }`}
                >
                  <ShieldAlert className="h-4 w-4" />
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-slate-900">{a.title}</span>
                    <Badge tone={a.severity === "critical" || a.severity === "high" ? "danger" : "warning"}>
                      {a.severity.toUpperCase()}
                    </Badge>
                    <Badge tone={a.status === "resolved" ? "success" : a.status === "acknowledged" ? "info" : "neutral"}>
                      {a.status}
                    </Badge>
                    {a.is_simulated ? <Badge tone="warning">Simulated</Badge> : <Badge tone="indigo">Real Event</Badge>}
                  </div>
                  <p className="mt-1 text-xs text-slate-600">{a.description}</p>
                  <div className="mt-1.5 text-[11px] text-slate-400">
                    {formatDateTime(a.created_at)}
                    {a.username ? ` · User: @${a.username}` : ""}
                    {a.resource ? ` · Resource: ${a.resource}` : ""}
                    {a.acknowledged_by ? ` · Handled by: @${a.acknowledged_by}` : ""}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2">
                {a.status === "open" && (
                  <Button size="sm" variant="outline" onClick={() => handleAlertState(a.id, "acknowledge")}>
                    <Check className="h-3.5 w-3.5" /> Acknowledge
                  </Button>
                )}
                {a.status !== "resolved" && (
                  <Button size="sm" variant="primary" onClick={() => handleAlertState(a.id, "resolve")}>
                    <CheckCheck className="h-3.5 w-3.5" /> Resolve
                  </Button>
                )}
              </div>
            </Card>
          ))
        )}
      </div>

      <Modal
        open={showSimModal}
        onClose={() => setShowSimModal(false)}
        title="Simulate Security Alert Drill"
        subtitle="Explicitly tagged as Simulated to separate drills from real detections."
      >
        <form onSubmit={handleSimulate} className="space-y-4">
          <div>
            <FieldLabel>Severity</FieldLabel>
            <Select value={simForm.severity} onChange={(e) => setSimForm({ ...simForm, severity: e.target.value })}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </Select>
          </div>
          <div>
            <FieldLabel required>Alert Title</FieldLabel>
            <Input value={simForm.title} onChange={(e) => setSimForm({ ...simForm, title: e.target.value })} required />
          </div>
          <div>
            <FieldLabel required>Description</FieldLabel>
            <Input
              value={simForm.description}
              onChange={(e) => setSimForm({ ...simForm, description: e.target.value })}
              required
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel>Target Username</FieldLabel>
              <Input value={simForm.username} onChange={(e) => setSimForm({ ...simForm, username: e.target.value })} />
            </div>
            <div>
              <FieldLabel>Target Resource</FieldLabel>
              <Input value={simForm.resource} onChange={(e) => setSimForm({ ...simForm, resource: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowSimModal(false)}>
              Cancel
            </Button>
            <Button type="submit">Create Simulated Alert</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
