import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Bot, FlaskConical, History, RefreshCw, ShieldAlert, Timer, Zap } from "lucide-react";
import { Badge, Button, Card, Select } from "@/components/ui/Primitives";
import { EventTimeline, SectionTitle } from "@/components/platform/PlatformWidgets";
import { apiFetch } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { ControllerStatus, HealingEvent, PlatformOverview } from "@/types/platform";

interface IncidentRow {
  id: string;
  site: string;
  condition: string;
  target: string;
  events: HealingEvent[];
  outcome: "recovered" | "escalated" | "failed" | "open";
  recoverySeconds?: number;
  controllerActions: number;
}

function buildIncidents(events: HealingEvent[]): IncidentRow[] {
  const map = new Map<string, IncidentRow>();
  for (const e of [...events].reverse()) {
    if (!e.incident_id) continue;
    let row = map.get(e.incident_id);
    if (!row) {
      row = { id: e.incident_id, site: e.site, condition: e.condition, target: e.target, events: [], outcome: "open", controllerActions: 0 };
      map.set(e.incident_id, row);
    }
    row.events.push(e);
    if (e.kind === "action" && e.status === "succeeded") row.controllerActions += 1;
    if (e.kind === "escalation") row.outcome = "escalated";
    if (e.kind === "action" && e.status === "failed" && row.outcome === "open") row.outcome = "failed";
    if (e.kind === "verification" && e.status === "succeeded") {
      row.outcome = "recovered";
      try {
        row.recoverySeconds = JSON.parse(e.details || "{}").recovery_seconds;
      } catch {
        /* details not JSON */
      }
    }
  }
  return [...map.values()].reverse();
}

const ControllerPanel: React.FC<{ title: string; ctrl?: ControllerStatus; reachable: boolean }> = ({ title, ctrl, reachable }) => (
  <div className="rounded-lg border border-slate-200 p-4">
    <div className="flex items-center justify-between">
      <span className="text-sm font-semibold text-slate-900">{title}</span>
      {!reachable || !ctrl?.available ? (
        <Badge tone="danger">offline</Badge>
      ) : (
        <Badge tone={ctrl.dry_run ? "warning" : "success"}>{ctrl.dry_run ? "dry run" : "active"}</Badge>
      )}
    </div>
    {reachable && ctrl?.available ? (
      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
        <dt className="text-slate-500">Role</dt>
        <dd className="font-medium">{ctrl.effective_role}</dd>
        <dt className="text-slate-500">Loop interval</dt>
        <dd className="font-medium">{ctrl.interval_seconds}s (last {ctrl.last_loop_age_seconds}s ago)</dd>
        <dt className="text-slate-500">Cooldown / budget</dt>
        <dd className="font-medium">
          {ctrl.action_budget?.cooldown_seconds}s / {ctrl.action_budget?.max_per_hour} per hour per target
        </dd>
        <dt className="text-slate-500">Actions used (1h)</dt>
        <dd className="font-mono">
          {Object.entries(ctrl.action_budget?.used || {})
            .filter(([, n]) => n > 0)
            .map(([t, n]) => `${t}:${n}`)
            .join(", ") || "none"}
        </dd>
        <dt className="text-slate-500">Peer</dt>
        <dd className="font-medium">
          {ctrl.peer?.name || "—"} {ctrl.peer?.up === false ? "DOWN" : ctrl.peer?.up ? "up" : ""}{" "}
          {ctrl.peer?.latency_ms != null ? `(${ctrl.peer.latency_ms} ms)` : ""}
        </dd>
        <dt className="text-slate-500">Unreported events</dt>
        <dd className="font-medium">{ctrl.unreported_events}</dd>
        {ctrl.last_error && (
          <>
            <dt className="text-rose-600">Last error</dt>
            <dd className="text-rose-600">{ctrl.last_error}</dd>
          </>
        )}
      </dl>
    ) : (
      <p className="mt-2 text-xs text-slate-500">{ctrl?.reason || "Site not reachable."}</p>
    )}
    {ctrl?.open_incidents && ctrl.open_incidents.length > 0 && (
      <div className="mt-3 space-y-1.5">
        <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Open incidents</div>
        {ctrl.open_incidents.map((i) => (
          <div key={i.id} className={cn("rounded border px-2 py-1.5 text-xs", i.escalated ? "border-rose-200 bg-rose-50" : "border-amber-200 bg-amber-50")}>
            <span className="font-mono font-semibold">{i.condition}</span> · {i.target} · {i.open_seconds}s · {i.actions} action(s)
            {i.escalated && <span className="ml-1 font-semibold text-rose-700">ESCALATED</span>}
            <div className="text-slate-600">{i.message}</div>
          </div>
        ))}
      </div>
    )}
  </div>
);

export const SelfHealingPage: React.FC = () => {
  const [overview, setOverview] = useState<PlatformOverview | null>(null);
  const [events, setEvents] = useState<HealingEvent[]>([]);
  const [site, setSite] = useState("");
  const [kind, setKind] = useState("");
  const [chaosMsg, setChaosMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [ov, ev] = await Promise.allSettled([
      apiFetch<PlatformOverview>("/api/platform/overview"),
      apiFetch<{ items: HealingEvent[] }>(`/api/platform/events?limit=300${site ? `&site=${encodeURIComponent(site)}` : ""}`),
    ]);
    if (ov.status === "fulfilled") setOverview(ov.value);
    if (ev.status === "fulfilled") setEvents(ev.value.items);
  }, [site]);

  useEffect(() => {
    load();
    const id = window.setInterval(load, 5000);
    return () => window.clearInterval(id);
  }, [load]);

  const filtered = useMemo(() => events.filter((e) => !kind || e.kind === kind), [events, kind]);
  const incidents = useMemo(() => buildIncidents(events), [events]);
  const recovered = incidents.filter((i) => i.outcome === "recovered");
  const avgRecovery = recovered.filter((i) => i.recoverySeconds != null);
  const mttr = avgRecovery.length
    ? Math.round(avgRecovery.reduce((s, i) => s + (i.recoverySeconds || 0), 0) / avgRecovery.length)
    : null;

  const runChaos = async (action: "fail-health" | "crash" | "recover") => {
    setBusy(true);
    setChaosMsg(null);
    try {
      const res = await apiFetch<{ pod: string; site: string }>(`/api/platform/chaos/${action}`, { method: "POST" });
      setChaosMsg(`'${action}' injected into pod ${res.pod} at ${res.site}. Watch the events below.`);
    } catch (e) {
      setChaosMsg(e instanceof Error ? e.message : "Request failed");
    } finally {
      setBusy(false);
      window.setTimeout(load, 1000);
    }
  };

  const localCtrl = overview?.local_site.controller;
  const peerCtrl = overview?.peer_site.controller;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Self-Healing Events & Recovery History</h1>
          <p className="mt-1 text-sm text-slate-500">
            Every detection, recovery action, verification and escalation recorded by the controllers at both sites.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={load}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      </div>

      {/* KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Incidents recorded", value: incidents.length, icon: History },
          { label: "Recovered automatically", value: recovered.length, icon: Zap },
          { label: "Escalated to a human", value: incidents.filter((i) => i.outcome === "escalated").length, icon: ShieldAlert },
          { label: "Mean time to recovery", value: mttr != null ? `${mttr}s` : "—", icon: Timer },
        ].map((k) => (
          <Card key={k.label} className="flex items-center gap-3 p-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <k.icon className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xs text-slate-500">{k.label}</div>
              <div className="text-xl font-bold text-slate-900">{k.value}</div>
            </div>
          </Card>
        ))}
      </div>

      {/* Controllers */}
      <Card>
        <SectionTitle icon={Bot} title="Self-healing controllers" subtitle="One controller per site (namespace-scoped RBAC, cooldown + hourly action budget)" />
        <div className="grid gap-4 p-5 md:grid-cols-2">
          <ControllerPanel title={`${overview?.local_site.name || "This site"} (this site)`} ctrl={localCtrl} reachable />
          {overview?.peer_site.configured && (
            <ControllerPanel
              title={`${overview.peer_site.name || "Peer site"} (peer)`}
              ctrl={peerCtrl}
              reachable={overview.peer_site.reachable}
            />
          )}
        </div>
      </Card>

      {/* Incidents */}
      <Card>
        <SectionTitle icon={History} title="Recovery history" subtitle="Events grouped by incident" />
        <div className="overflow-x-auto p-5">
          {incidents.length === 0 ? (
            <p className="text-sm text-slate-500">No incidents yet. Use the fault-injection tools to trigger one.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500">
                <tr>
                  <th className="py-1.5 pr-4 font-medium">Incident</th>
                  <th className="pr-4 font-medium">Site</th>
                  <th className="pr-4 font-medium">Condition</th>
                  <th className="pr-4 font-medium">Target</th>
                  <th className="pr-4 font-medium">Controller actions</th>
                  <th className="pr-4 font-medium">Recovery time</th>
                  <th className="font-medium">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {incidents.slice(0, 50).map((i) => (
                  <tr key={i.id}>
                    <td className="py-2 pr-4 font-mono text-xs">{i.id}</td>
                    <td className="pr-4 text-xs">{i.site}</td>
                    <td className="pr-4 font-mono text-xs">{i.condition}</td>
                    <td className="pr-4 font-mono text-xs">{i.target}</td>
                    <td className="pr-4 text-xs">{i.controllerActions || "none (Kubernetes-native)"}</td>
                    <td className="pr-4 text-xs">{i.recoverySeconds != null ? `${i.recoverySeconds}s` : "—"}</td>
                    <td>
                      <Badge
                        tone={i.outcome === "recovered" ? "success" : i.outcome === "open" ? "warning" : "danger"}
                      >
                        {i.outcome}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Event log */}
        <Card className="lg:col-span-2">
          <SectionTitle
            icon={History}
            title="Event log"
            right={
              <div className="flex gap-2">
                <Select value={site} onChange={(e) => setSite(e.target.value)} className="h-8 w-32 text-xs">
                  <option value="">All sites</option>
                  <option value="site-a">site-a</option>
                  <option value="site-b">site-b</option>
                </Select>
                <Select value={kind} onChange={(e) => setKind(e.target.value)} className="h-8 w-36 text-xs">
                  <option value="">All kinds</option>
                  <option value="detection">Detection</option>
                  <option value="action">Action</option>
                  <option value="verification">Verification</option>
                  <option value="escalation">Escalation</option>
                  <option value="info">Info</option>
                </Select>
              </div>
            }
          />
          <div className="max-h-[640px] overflow-y-auto p-5">
            <EventTimeline events={filtered} />
          </div>
        </Card>

        {/* Fault injection */}
        <Card>
          <SectionTitle icon={FlaskConical} title="Fault injection (demo)" subtitle="Simulated failures to demonstrate recovery" />
          <div className="space-y-4 p-5 text-sm">
            {!overview?.chaos_enabled ? (
              <p className="text-slate-500">Disabled on this site (NEXUS_CHAOS_ENABLED=false).</p>
            ) : (
              <>
                <p className="text-xs text-slate-500">
                  These buttons act on whichever backend pod serves the request. Each call is written to the Activity Log.
                </p>
                <div className="space-y-2">
                  <Button variant="outline" className="w-full justify-start" disabled={busy} onClick={() => runChaos("fail-health")}>
                    Fail health checks on a backend pod
                  </Button>
                  <p className="text-[11px] text-slate-500">
                    Readiness removes it from the Service; liveness restarts the container (~30 s).
                  </p>
                  <Button variant="outline" className="w-full justify-start" disabled={busy} onClick={() => runChaos("crash")}>
                    Crash a backend container
                  </Button>
                  <p className="text-[11px] text-slate-500">Process exits; kubelet restarts it and the restart count rises.</p>
                  <Button variant="ghost" className="w-full justify-start" disabled={busy} onClick={() => runChaos("recover")}>
                    Clear injected health fault
                  </Button>
                </div>
                {chaosMsg && <div className="rounded-lg bg-slate-100 p-2 text-xs text-slate-700">{chaosMsg}</div>}
              </>
            )}
            <div className="border-t border-slate-100 pt-3 text-xs text-slate-600">
              <div className="mb-1 font-semibold">Cluster-level scenarios (run on the VM):</div>
              <ul className="space-y-1 font-mono text-[11px]">
                <li>scripts/chaos/kill-pod.sh site-a</li>
                <li>scripts/chaos/scale-down.sh site-a</li>
                <li>scripts/chaos/bad-release.sh site-a</li>
                <li>scripts/chaos/site-outage.sh site-a</li>
                <li>scripts/chaos/partition.sh</li>
              </ul>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
};

export default SelfHealingPage;
