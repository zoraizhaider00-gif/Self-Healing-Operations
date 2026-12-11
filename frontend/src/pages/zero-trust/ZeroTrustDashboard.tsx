import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  Laptop,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  Sliders,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { formatRelativeTime } from "@/lib/utils";
import type { ZeroTrustDashboardData } from "@/types";

export const ZeroTrustDashboard: React.FC = () => {
  const [data, setData] = useState<ZeroTrustDashboardData | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<ZeroTrustDashboardData>("/api/zero-trust/dashboard");
      setData(res);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const m = data?.metrics;

  const kpis = [
    { label: "Registered Devices", value: m?.total_devices ?? 0, icon: Laptop, accent: "bg-brand-50 text-brand-600" },
    { label: "Trusted Devices", value: m?.trusted_devices ?? 0, icon: ShieldCheck, accent: "bg-emerald-50 text-emerald-600" },
    { label: "Untrusted / Revoked", value: m?.untrusted_devices ?? 0, icon: ShieldOff, accent: "bg-amber-50 text-amber-600" },
    { label: "Total Access Requests", value: m?.total_access_requests ?? 0, icon: Activity, accent: "bg-indigo-50 text-indigo-600" },
    { label: "Allowed Requests", value: m?.allowed_requests ?? 0, icon: CheckCircle2, accent: "bg-emerald-50 text-emerald-600" },
    { label: "Denied Requests", value: m?.denied_requests ?? 0, icon: Lock, accent: "bg-rose-50 text-rose-600" },
    { label: "Open Security Alerts", value: m?.open_security_alerts ?? 0, icon: ShieldAlert, accent: "bg-rose-50 text-rose-600" },
    { label: "Failed Auth Attempts", value: m?.failed_auth_attempts ?? 0, icon: AlertTriangle, accent: "bg-amber-50 text-amber-600" },
    { label: "MFA Enrolled Users", value: m?.mfa_enabled_users ?? 0, icon: KeyRound, accent: "bg-sky-50 text-sky-600" },
    { label: "Active Policies", value: m?.active_policies ?? 0, icon: Sliders, accent: "bg-violet-50 text-violet-600" },
  ];

  const decisionTone = (d: string) =>
    d === "ALLOW" ? "success" : d === "DENY" ? "danger" : "warning";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">Zero Trust Security Overview</h1>
            {data && (
              <Badge tone={data.overall_status === "Attention Required" ? "danger" : "success"}>
                {data.overall_status}
              </Badge>
            )}
          </div>
          <p className="mt-0.5 text-sm text-slate-500">
            NIST SP 800-207 &amp; CISA Zero Trust Maturity Model — Never Trust, Always Verify.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={load} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Link to="/zero-trust/policies">
            <Button>Evaluate Access Policy</Button>
          </Link>
        </div>
      </div>

      {/* Mode Clarity Notice */}
      <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 shadow-card">
        All metrics below are computed from live SQLite Zero Trust policy evaluations, device registrations, MFA records,
        and security alerts. Simulated drill events are explicitly tagged <Badge tone="warning">Simulated</Badge>.
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label} className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{k.label}</span>
                <div className={`flex h-7 w-7 items-center justify-center rounded-lg ${k.accent}`}>
                  <Icon className="h-3.5 w-3.5" />
                </div>
              </div>
              <div className="mt-2.5 text-2xl font-bold tabular-nums text-slate-900">{k.value}</div>
            </Card>
          );
        })}
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="p-5 lg:col-span-5">
          <h2 className="text-sm font-semibold text-slate-900">Department-Wise Access Decisions</h2>
          <p className="mb-4 text-xs text-slate-500">Allowed vs Denied vs Challenged requests by department</p>
          {data && data.department_security_stats.length > 0 ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.department_security_stats} margin={{ top: 8, right: 10, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                  <XAxis dataKey="department" tick={{ fontSize: 12, fill: "#475569" }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#475569" }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                  <Bar dataKey="allowed" name="Allowed" fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="denied" name="Denied" fill="#ef4444" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="challenged" name="MFA / Approval" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
              Run an evaluation in Access Policies to generate department security analytics.
            </div>
          )}
        </Card>

        <Card className="p-5 lg:col-span-4">
          <h2 className="text-sm font-semibold text-slate-900">Access Request Analytics</h2>
          <p className="mb-4 text-xs text-slate-500">Policy Engine decision distribution</p>
          {data && data.access_decision_chart.some((d) => d.value > 0) ? (
            <div className="flex h-60 flex-col items-center justify-center">
              <ResponsiveContainer width="100%" height="80%">
                <PieChart>
                  <Pie data={data.access_decision_chart} dataKey="value" nameKey="name" innerRadius={50} outerRadius={74} paddingAngle={3}>
                    {data.access_decision_chart.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
              <div className="flex flex-wrap justify-center gap-3 text-xs">
                {data.access_decision_chart.map((s) => (
                  <div key={s.name} className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: s.color }} />
                    <span>{s.name}:</span>
                    <span className="font-semibold">{s.value}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
              No access evaluations recorded yet.
            </div>
          )}
        </Card>

        <Card className="p-5 lg:col-span-3">
          <h2 className="text-sm font-semibold text-slate-900">Device Trust Distribution</h2>
          <p className="mb-4 text-xs text-slate-500">Enrolled device trust posture</p>
          {data && data.device_trust_chart.some((d) => d.value > 0) ? (
            <div className="flex h-60 flex-col items-center justify-center">
              <ResponsiveContainer width="100%" height="75%">
                <PieChart>
                  <Pie data={data.device_trust_chart} dataKey="value" nameKey="name" innerRadius={44} outerRadius={68} paddingAngle={3}>
                    {data.device_trust_chart.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
              <div className="space-y-1 text-xs">
                {data.device_trust_chart.map((s) => (
                  <div key={s.name} className="flex items-center justify-between gap-4">
                    <span className="flex items-center gap-1.5 text-slate-600">
                      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: s.color }} />
                      {s.name}
                    </span>
                    <span className="font-semibold text-slate-900">{s.value}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
              No devices registered yet.
            </div>
          )}
        </Card>
      </div>

      {/* Bottom Feed */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent Access Policy Decisions</h2>
            <Link to="/zero-trust/history" className="text-xs font-medium text-brand-600 hover:underline">
              View history
            </Link>
          </div>
          {data && data.recent_access_events.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {data.recent_access_events.map((e) => (
                <div key={e.id} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                  <div className="min-w-0">
                    <div className="truncate font-semibold text-slate-900">
                      @{e.username} → {e.resource}
                    </div>
                    <div className="text-slate-500">
                      {e.device_name} · {e.policy_name} · {formatRelativeTime(e.created_at)}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {e.is_simulated && <Badge tone="warning">Sim</Badge>}
                    <Badge tone={decisionTone(e.decision)}>{e.decision}</Badge>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-8 text-center text-xs text-slate-400">No access requests evaluated yet.</p>
          )}
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent Security Alerts</h2>
            <Link to="/zero-trust/alerts" className="text-xs font-medium text-brand-600 hover:underline">
              Manage alerts
            </Link>
          </div>
          {data && data.recent_alerts.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {data.recent_alerts.map((a) => (
                <div key={a.id} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                  <div className="min-w-0">
                    <div className="truncate font-semibold text-slate-900">{a.title}</div>
                    <div className="text-slate-500">
                      Status: {a.status} · {formatRelativeTime(a.created_at)}
                    </div>
                  </div>
                  <Badge tone={a.severity === "critical" || a.severity === "high" ? "danger" : "warning"}>
                    {a.severity}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-8 text-center text-xs text-slate-400">No security alerts triggered.</p>
          )}
        </Card>
      </div>
    </div>
  );
};
