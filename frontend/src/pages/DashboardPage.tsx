import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Building2,
  CheckCircle2,
  Lock,
  Monitor,
  Network,
  Plus,
  RefreshCw,
  Server,
  Shield,
  UserCheck,
  UserPlus,
  Users,
  UserX,
  XCircle,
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
import { AdOfflineBanner } from "@/components/ui/AdOfflineBanner";
import { Badge, Button, Card } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { formatRelativeTime } from "@/lib/utils";
import type { DashboardSummary } from "@/types";

export const DashboardPage: React.FC = () => {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<DashboardSummary>("/api/dashboard/summary");
      setData(res);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const stats = data?.stats;

  const kpis = [
    { label: "Total Users", value: stats ? stats.total_users : "—", icon: Users, accent: "text-brand-600 bg-brand-50" },
    { label: "Active Users", value: stats ? stats.active_users : "—", icon: UserCheck, accent: "text-emerald-600 bg-emerald-50" },
    { label: "Disabled Users", value: stats ? stats.disabled_users : "—", icon: UserX, accent: "text-slate-600 bg-slate-100" },
    { label: "Locked Accounts", value: stats ? stats.locked_users : "—", icon: Lock, accent: "text-rose-600 bg-rose-50" },
    { label: "Departments / OUs", value: stats ? stats.total_departments : "—", icon: Building2, accent: "text-indigo-600 bg-indigo-50" },
    { label: "Security Groups", value: stats ? stats.security_groups : "—", icon: Shield, accent: "text-sky-600 bg-sky-50" },
    { label: "Domain Computers", value: stats ? stats.domain_computers : "—", icon: Monitor, accent: "text-violet-600 bg-violet-50" },
  ];

  return (
    <div className="space-y-6">
      {/* Header Row */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Enterprise Directory Overview</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Real-time Active Directory telemetry, departmental distribution, and operational audit stream.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadSummary} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Link to="/users?new=1">
            <Button>
              <UserPlus className="h-4 w-4" />
              New Employee
            </Button>
          </Link>
        </div>
      </div>

      {/* Explicit AD Unavailable or Sandbox Banner */}
      {data && <AdOfflineBanner mode={data.directory_mode} error={data.error} onRetry={loadSummary} />}

      {/* KPI Grid + Directory Status Card */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{kpi.label}</span>
                <div className={`flex h-8 w-8 items-center justify-center rounded-lg ${kpi.accent}`}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <div className="mt-3 text-2xl font-bold tabular-nums text-slate-900">{kpi.value}</div>
            </Card>
          );
        })}

        {/* Directory Connection Status KPI */}
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Directory Status</span>
            <div
              className={`flex h-8 w-8 items-center justify-center rounded-lg ${
                data?.connected ? "bg-emerald-50 text-emerald-600" : "bg-rose-50 text-rose-600"
              }`}
            >
              <Server className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3 flex items-center gap-2">
            {data?.connected ? (
              <Badge tone="success">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Connected ({data.health.latency_ms ?? 0}ms)
              </Badge>
            ) : (
              <Badge tone="danger">
                <XCircle className="h-3.5 w-3.5" />
                Unavailable
              </Badge>
            )}
          </div>
          <div className="mt-1.5 truncate font-mono text-[11px] text-slate-500">
            {data?.health?.dc_host || "Not configured"}
          </div>
        </Card>
      </div>

      {/* Charts + Quick Actions */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Department-wise Employee Chart */}
        <Card className="p-5 lg:col-span-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Employees by Department</h2>
              <p className="text-xs text-slate-500">Active Directory OU headcount</p>
            </div>
            <Link to="/departments" className="text-xs font-medium text-brand-600 hover:underline">
              Manage OUs
            </Link>
          </div>
          {data?.connected && data.department_chart.length > 0 ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.department_chart} margin={{ top: 8, right: 10, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                  <XAxis dataKey="department" tick={{ fontSize: 12, fill: "#475569" }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#475569" }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }}
                  />
                  <Bar dataKey="users" name="Users" fill="#2563EB" radius={[6, 6, 0, 0]} maxBarSize={44} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
              {data?.connected ? "No department data available." : "Connect Samba AD DC to load live department chart."}
            </div>
          )}
        </Card>

        {/* Account Status Breakdown */}
        <Card className="p-5 lg:col-span-4">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Account Status Distribution</h2>
            <p className="text-xs text-slate-500">Enabled, disabled, and locked states</p>
          </div>
          {data?.connected && data.status_chart.some((s) => s.value > 0) ? (
            <div className="flex h-60 flex-col items-center justify-center">
              <ResponsiveContainer width="100%" height="80%">
                <PieChart>
                  <Pie
                    data={data.status_chart}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={76}
                    paddingAngle={3}
                  >
                    {data.status_chart.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
              <div className="flex flex-wrap justify-center gap-4 text-xs">
                {data.status_chart.map((s) => (
                  <div key={s.name} className="flex items-center gap-1.5 text-slate-600">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: s.color }} />
                    <span>{s.name}:</span>
                    <span className="font-semibold text-slate-900">{s.value}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
              {data?.connected ? "No user accounts found." : "Directory statistics unavailable offline."}
            </div>
          )}
        </Card>

        {/* Directory Connection Health + Quick Actions */}
        <Card className="flex flex-col justify-between p-5 lg:col-span-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Directory Health</h2>
            <p className="text-xs text-slate-500">Samba AD DC binding diagnostics</p>
            <dl className="mt-4 space-y-2.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Mode</dt>
                <dd className="font-semibold uppercase text-slate-900">{data?.directory_mode || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Protocol</dt>
                <dd className="font-medium text-slate-800">{data?.health?.protocol || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Host</dt>
                <dd className="truncate font-mono text-slate-800">{data?.health?.dc_host || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-500">Base DN</dt>
                <dd className="truncate font-mono text-slate-800">
                  {data?.health?.default_naming_context || "—"}
                </dd>
              </div>
            </dl>
          </div>

          <div className="mt-5 space-y-2 border-t border-slate-100 pt-4">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Quick Actions</div>
            <div className="grid grid-cols-2 gap-2">
              <Link to="/users?new=1">
                <Button variant="outline" size="sm" className="w-full justify-start">
                  <Plus className="h-3.5 w-3.5" /> Add User
                </Button>
              </Link>
              <Link to="/departments">
                <Button variant="outline" size="sm" className="w-full justify-start">
                  <Building2 className="h-3.5 w-3.5" /> New OU
                </Button>
              </Link>
              <Link to="/groups">
                <Button variant="outline" size="sm" className="w-full justify-start">
                  <Shield className="h-3.5 w-3.5" /> Groups
                </Button>
              </Link>
              <Link to="/network-lab">
                <Button variant="outline" size="sm" className="w-full justify-start">
                  <Network className="h-3.5 w-3.5" /> Cisco Lab
                </Button>
              </Link>
            </div>
          </div>
        </Card>
      </div>

      {/* Bottom Row: Recently Created Users & Recent Activities */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recently Created Users</h2>
              <p className="text-xs text-slate-500">Latest directory employee accounts</p>
            </div>
            <Link to="/users" className="text-xs font-medium text-brand-600 hover:underline">
              View all users
            </Link>
          </div>
          {data?.connected && data.recent_users.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {data.recent_users.map((u) => (
                <div key={u.username} className="flex items-center justify-between py-2.5 text-sm">
                  <div className="min-w-0">
                    <div className="truncate font-medium text-slate-900">{u.full_name}</div>
                    <div className="truncate text-xs text-slate-500">
                      @{u.username} · {u.department || "Unassigned"} · {u.job_title || "Staff"}
                    </div>
                  </div>
                  <Badge tone={u.status === "Active" ? "success" : u.status === "Locked" ? "danger" : "neutral"}>
                    {u.status}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-8 text-center text-xs text-slate-400">
              {data?.connected ? "No user entries found in directory." : "Unavailable while AD DC is offline."}
            </p>
          )}
        </Card>

        <Card className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recent Administrative Activity</h2>
              <p className="text-xs text-slate-500">Audit trail stored locally in SQLite</p>
            </div>
            <Link to="/logs" className="text-xs font-medium text-brand-600 hover:underline">
              Full audit log
            </Link>
          </div>
          {data?.recent_activities && data.recent_activities.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {data.recent_activities.map((a) => (
                <div key={a.id} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                      <Activity className="h-3.5 w-3.5" />
                    </div>
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-slate-800">
                        {a.action} <span className="font-normal text-slate-500">on</span> {a.target_name}
                      </div>
                      <div className="text-slate-500">
                        by @{a.actor_username} · {formatRelativeTime(a.timestamp)}
                      </div>
                    </div>
                  </div>
                  <Badge tone={a.status === "success" ? "success" : "danger"}>{a.status}</Badge>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-8 text-center text-xs text-slate-400">No administrative actions logged yet.</p>
          )}
        </Card>
      </div>
    </div>
  );
};
