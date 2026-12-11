import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  BellRing,
  Boxes,
  ExternalLink,
  Gauge,
  HeartPulse,
  Layers,
  RefreshCw,
  Server,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Button, Card } from "@/components/ui/Primitives";
import { EventTimeline, SectionTitle, SiteCard, StatusPill, formatDuration } from "@/components/platform/PlatformWidgets";
import { apiFetch } from "@/lib/api";
import { cn, formatRelativeTime } from "@/lib/utils";
import type { ClusterSummary, PlatformOverview, SiteSummary } from "@/types/platform";

const REFRESH_MS = 5000;

export const PlatformOverviewPage: React.FC = () => {
  const [data, setData] = useState<PlatformOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [auto, setAuto] = useState(true);
  const [selectedSite, setSelectedSite] = useState<"local" | "peer">("local");

  const load = useCallback(async () => {
    try {
      const res = await apiFetch<PlatformOverview>("/api/platform/overview");
      setData(res);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load platform overview");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    if (!auto) return;
    const id = window.setInterval(load, REFRESH_MS);
    return () => window.clearInterval(id);
  }, [load, auto]);

  // Always show Site A first regardless of which site served the request.
  const sites = useMemo(() => {
    if (!data) return [];
    const list: { key: "local" | "peer"; site: SiteSummary | PlatformOverview["peer_site"]; isLocal: boolean }[] = [
      { key: "local", site: data.local_site, isLocal: true },
    ];
    if (data.peer_site.configured) list.push({ key: "peer", site: data.peer_site, isLocal: false });
    return list.sort((a, b) => (a.site.name || "zz").localeCompare(b.site.name || "zz"));
  }, [data]);

  const cluster: ClusterSummary | undefined =
    selectedSite === "local" ? data?.local_site.cluster : data?.peer_site.reachable ? data?.peer_site.cluster : undefined;
  const clusterSiteName = selectedSite === "local" ? data?.local_site.name : data?.peer_site.name;
  const firing = data?.alerts.alerts.filter((a) => a.state === "firing") || [];
  const pending = data?.alerts.alerts.filter((a) => a.state === "pending") || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Self-Healing Operations</h1>
          <p className="mt-1 text-sm text-slate-500">
            Live multi-site platform state from the Kubernetes API, the self-healing controllers, Prometheus and the peer site.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {data && (
            <span className="text-xs text-slate-500">
              Served by <span className="font-semibold text-slate-700">{data.local_site.name}</span> · updated{" "}
              {formatRelativeTime(data.generated_at)}
            </span>
          )}
          <Button variant={auto ? "secondary" : "outline"} size="sm" onClick={() => setAuto((v) => !v)}>
            {auto ? "Auto-refresh on" : "Auto-refresh off"}
          </Button>
          <Button variant="outline" size="sm" onClick={load} disabled={loading}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Card className="border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          Could not load platform data: {error}
        </Card>
      )}

      {data && (
        <>
          {/* Overall health banner */}
          <Card
            className={cn(
              "flex flex-wrap items-center justify-between gap-4 p-5",
              data.overall_status === "healthy" && "border-emerald-200 bg-emerald-50/40",
              data.overall_status === "degraded" && "border-amber-200 bg-amber-50/40",
              data.overall_status === "critical" && "border-rose-200 bg-rose-50/40"
            )}
          >
            <div className="flex items-center gap-3">
              <HeartPulse
                className={cn(
                  "h-8 w-8",
                  data.overall_status === "healthy" ? "text-emerald-600" : data.overall_status === "degraded" ? "text-amber-600" : "text-rose-600"
                )}
              />
              <div>
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Overall platform health</div>
                <div className="flex items-center gap-2">
                  <span className="text-lg font-bold capitalize text-slate-900">{data.overall_status}</span>
                  <StatusPill status={data.overall_status} />
                </div>
              </div>
            </div>
            <div className="flex flex-wrap gap-6 text-sm">
              <div>
                <div className="text-xs text-slate-500">Firing alerts</div>
                <div className={cn("font-bold", firing.length ? "text-rose-600" : "text-slate-900")}>
                  {data.alerts.available ? firing.length : "n/a"}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Open incidents (this site)</div>
                <div className="font-bold text-slate-900">{data.local_site.controller.open_incidents?.length ?? "n/a"}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Healing events (last 40)</div>
                <div className="font-bold text-slate-900">{data.events.length}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Prometheus targets</div>
                <div className="font-bold text-slate-900">
                  {data.monitoring.targets.available ? `${data.monitoring.targets.up}/${data.monitoring.targets.total} up` : "n/a"}
                </div>
              </div>
            </div>
          </Card>

          {/* Sites */}
          <div className="grid gap-4 lg:grid-cols-2">
            {sites.map(({ key, site, isLocal }) => (
              <SiteCard
                key={key}
                site={site}
                isLocal={isLocal}
                label={isLocal ? "This site (served this page)" : "Peer site via inter-site link"}
                selected={selectedSite === key}
                onSelect={() => setSelectedSite(key)}
              />
            ))}
            {!data.peer_site.configured && (
              <Card className="flex items-center justify-center p-5 text-sm text-slate-500">
                No peer site configured (standalone deployment).
              </Card>
            )}
          </div>

          {/* Cluster details */}
          <Card>
            <SectionTitle
              icon={Boxes}
              title={`Kubernetes cluster — ${clusterSiteName || "—"}`}
              subtitle={cluster?.available ? `namespace ${cluster.namespace} · metrics-server ${cluster.metrics_server ? "on" : "off"}` : undefined}
              right={<span className="text-xs text-slate-400">Click a site card to switch</span>}
            />
            {!cluster || !cluster.available ? (
              <p className="px-5 py-6 text-sm text-slate-500">
                Cluster data unavailable{cluster?.reason ? `: ${cluster.reason}` : "."}
              </p>
            ) : (
              <div className="space-y-6 p-5">
                {/* Nodes */}
                <div>
                  <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <Server className="h-3.5 w-3.5" /> Nodes
                  </h4>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead className="text-xs text-slate-500">
                        <tr>
                          <th className="py-1.5 pr-4 font-medium">Name</th>
                          <th className="pr-4 font-medium">Status</th>
                          <th className="pr-4 font-medium">Roles</th>
                          <th className="pr-4 font-medium">IP</th>
                          <th className="pr-4 font-medium">CPU (use / cap)</th>
                          <th className="pr-4 font-medium">Memory (use / cap)</th>
                          <th className="pr-4 font-medium">Version</th>
                          <th className="font-medium">Age</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {cluster.nodes?.map((n) => (
                          <tr key={n.name}>
                            <td className="py-2 pr-4 font-mono text-xs">{n.name}</td>
                            <td className="pr-4">
                              <Badge tone={n.ready ? "success" : "danger"}>{n.ready ? "Ready" : "NotReady"}</Badge>
                              {n.pressure.map((p) => (
                                <Badge key={p} tone="warning" className="ml-1">{p}</Badge>
                              ))}
                            </td>
                            <td className="pr-4 text-xs">{n.roles.join(", ")}</td>
                            <td className="pr-4 font-mono text-xs">{n.internal_ip}</td>
                            <td className="pr-4 text-xs">{n.cpu_usage ?? "—"} / {n.cpu_capacity}</td>
                            <td className="pr-4 text-xs">{n.memory_usage ?? "—"} / {n.memory_capacity}</td>
                            <td className="pr-4 text-xs">{n.kubelet_version}</td>
                            <td className="text-xs">{formatDuration(n.age_seconds)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Deployments */}
                <div>
                  <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <Layers className="h-3.5 w-3.5" /> Workloads
                  </h4>
                  <div className="grid gap-3 md:grid-cols-3">
                    {cluster.deployments?.map((d) => (
                      <div key={d.name} className="rounded-lg border border-slate-200 p-3">
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-xs font-semibold text-slate-800">{d.name}</span>
                          <Badge tone={d.healthy ? "success" : d.ready === 0 ? "danger" : "warning"}>
                            {d.ready}/{d.desired} ready
                          </Badge>
                        </div>
                        <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={cn("h-full rounded-full", d.healthy ? "bg-emerald-500" : "bg-amber-500")}
                            style={{ width: `${d.desired ? Math.min(100, (d.ready / d.desired) * 100) : 0}%` }}
                          />
                        </div>
                        <div className="mt-2 flex flex-wrap gap-x-3 text-[11px] text-slate-500">
                          <span>updated {d.updated}</span>
                          <span>available {d.available}</span>
                          {d.managed && <span className="text-indigo-600">self-heal floor {d.min_replicas}</span>}
                          <span className="truncate font-mono">{d.image}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Pods */}
                <div>
                  <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <Activity className="h-3.5 w-3.5" /> Pods
                  </h4>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead className="text-xs text-slate-500">
                        <tr>
                          <th className="py-1.5 pr-4 font-medium">Pod</th>
                          <th className="pr-4 font-medium">Phase</th>
                          <th className="pr-4 font-medium">Ready</th>
                          <th className="pr-4 font-medium">Restarts</th>
                          <th className="pr-4 font-medium">Reason / last exit</th>
                          <th className="pr-4 font-medium">IP</th>
                          <th className="font-medium">Age</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {cluster.pods?.map((p) => (
                          <tr key={p.name}>
                            <td className="py-2 pr-4 font-mono text-xs">{p.name}</td>
                            <td className="pr-4 text-xs">{p.phase}</td>
                            <td className="pr-4">
                              <Badge tone={p.ready ? "success" : "danger"}>{p.ready ? "Ready" : "NotReady"}</Badge>
                            </td>
                            <td className={cn("pr-4 text-xs", p.restarts > 0 && "font-semibold text-amber-700")}>{p.restarts}</td>
                            <td className="pr-4 text-xs text-slate-600">{p.reason || p.last_termination || "—"}</td>
                            <td className="pr-4 font-mono text-xs">{p.pod_ip}</td>
                            <td className="text-xs">{formatDuration(p.age_seconds)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Alerts */}
            <Card>
              <SectionTitle
                icon={BellRing}
                title="Active alerts"
                subtitle="Prometheus alert rules (firing and pending)"
                right={data.alerts.available ? <Badge tone={firing.length ? "danger" : "success"}>{firing.length} firing</Badge> : undefined}
              />
              <div className="p-5">
                {!data.alerts.available ? (
                  <p className="text-sm text-slate-500">{data.alerts.reason}</p>
                ) : firing.length + pending.length === 0 ? (
                  <p className="flex items-center gap-2 text-sm text-emerald-700">
                    <ShieldCheck className="h-4 w-4" /> No alerts firing.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {[...firing, ...pending].map((a, i) => (
                      <li key={`${a.alertname}-${i}`} className="rounded-lg border border-slate-200 p-3">
                        <div className="flex items-center gap-2 text-xs">
                          <Badge tone={a.severity === "critical" ? "danger" : a.severity === "info" ? "info" : "warning"}>{a.severity}</Badge>
                          <span className="font-semibold text-slate-900">{a.alertname}</span>
                          <Badge tone={a.state === "firing" ? "danger" : "neutral"}>{a.state}</Badge>
                          {a.site && <Badge tone="indigo">{a.site}</Badge>}
                        </div>
                        <p className="mt-1 text-xs text-slate-600">{a.summary}</p>
                        <p className="text-[11px] text-slate-400">since {formatRelativeTime(a.active_at)}</p>
                      </li>
                    ))}
                  </ul>
                )}
                {data.alert_history.length > 0 && (
                  <div className="mt-5">
                    <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Alertmanager notifications received
                    </h4>
                    <ul className="max-h-48 space-y-1 overflow-y-auto text-xs">
                      {data.alert_history.map((a, i) => (
                        <li key={i} className="flex items-center gap-2">
                          <Badge tone={a.status === "resolved" ? "success" : "danger"}>{a.status}</Badge>
                          <span className="font-medium text-slate-800">{a.alertname}</span>
                          <span className="text-slate-500">{a.site}</span>
                          <span className="ml-auto text-slate-400">{formatRelativeTime(a.received_at)}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </Card>

            {/* Self-healing events */}
            <Card>
              <SectionTitle
                icon={HeartPulse}
                title="Recent self-healing events"
                subtitle="Detection → action → verification, both sites"
                right={
                  <Link to="/operations/self-healing" className="text-xs font-medium text-brand-600 hover:underline">
                    Full history
                  </Link>
                }
              />
              <div className="max-h-[420px] overflow-y-auto p-5">
                <EventTimeline events={data.events.slice(0, 15)} />
              </div>
            </Card>
          </div>

          {/* Monitoring */}
          <Card>
            <SectionTitle icon={Gauge} title="Monitoring" subtitle="Prometheus scrape targets and tool links (Site A hosts the stack)" />
            <div className="grid gap-6 p-5 lg:grid-cols-3">
              <div className="lg:col-span-2">
                {!data.monitoring.targets.available ? (
                  <p className="text-sm text-slate-500">
                    Prometheus target list unavailable{data.monitoring.targets.reason ? ` (${data.monitoring.targets.reason})` : ""}.
                  </p>
                ) : (
                  <table className="w-full text-left text-sm">
                    <thead className="text-xs text-slate-500">
                      <tr>
                        <th className="py-1.5 pr-4 font-medium">Job</th>
                        <th className="pr-4 font-medium">Instance</th>
                        <th className="font-medium">Health</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.monitoring.targets.targets?.map((t, i) => (
                        <tr key={i}>
                          <td className="py-1.5 pr-4 text-xs font-medium">{t.job}</td>
                          <td className="pr-4 font-mono text-xs">{t.instance}</td>
                          <td className="text-xs">
                            <Badge tone={t.health === "up" ? "success" : "danger"}>{t.health}</Badge>
                            {t.last_error && <span className="ml-2 text-rose-600">{t.last_error}</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
              <div className="space-y-2 text-sm">
                <p className="text-xs text-slate-500">Open on the Ubuntu VM running the platform:</p>
                {[
                  ["Prometheus", "http://localhost:9090"],
                  ["Alertmanager", "http://localhost:9093"],
                  ["GSLB statistics", "http://localhost:8404/stats"],
                  ...(data.monitoring.grafana_url ? [["Grafana (optional)", data.monitoring.grafana_url]] : []),
                ].map(([label, href]) => (
                  <a
                    key={label}
                    href={href}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 hover:bg-slate-50"
                  >
                    <span className="font-medium text-slate-800">{label}</span>
                    <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
                  </a>
                ))}
              </div>
            </div>
          </Card>
        </>
      )}
    </div>
  );
};

export default PlatformOverviewPage;
