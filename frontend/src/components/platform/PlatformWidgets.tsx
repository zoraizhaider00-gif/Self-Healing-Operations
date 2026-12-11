import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CircleDashed,
  Server,
  ShieldAlert,
  Wrench,
  XCircle,
} from "lucide-react";
import { Badge, Card } from "@/components/ui/Primitives";
import { cn, formatRelativeTime } from "@/lib/utils";
import type { HealingEvent, PeerSite, SiteStatus, SiteSummary } from "@/types/platform";

export function formatDuration(seconds?: number | null): string {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
  return `${Math.floor(seconds / 86400)}d ${Math.floor((seconds % 86400) / 3600)}h`;
}

const STATUS_STYLE: Record<string, { tone: "success" | "warning" | "danger" | "neutral"; label: string }> = {
  healthy: { tone: "success", label: "Healthy" },
  degraded: { tone: "warning", label: "Degraded" },
  critical: { tone: "danger", label: "Critical" },
  unreachable: { tone: "danger", label: "Unreachable" },
  unknown: { tone: "neutral", label: "Unknown" },
};

export const StatusPill: React.FC<{ status?: SiteStatus | string; className?: string }> = ({ status, className }) => {
  const s = STATUS_STYLE[status || "unknown"] || STATUS_STYLE.unknown;
  return (
    <Badge tone={s.tone} className={className}>
      <span
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          s.tone === "success" && "bg-emerald-500",
          s.tone === "warning" && "bg-amber-500",
          s.tone === "danger" && "bg-rose-500",
          s.tone === "neutral" && "bg-slate-400"
        )}
      />
      {s.label}
    </Badge>
  );
};

const Metric: React.FC<{ label: string; value: React.ReactNode; hint?: string }> = ({ label, value, hint }) => (
  <div>
    <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</dt>
    <dd className="mt-0.5 text-sm font-semibold text-slate-900">{value}</dd>
    {hint && <dd className="text-[11px] text-slate-500">{hint}</dd>}
  </div>
);

/** Card for one site. `site` is either the local summary or the peer response. */
export const SiteCard: React.FC<{
  site: SiteSummary | PeerSite;
  label: string;
  isLocal: boolean;
  selected?: boolean;
  onSelect?: () => void;
}> = ({ site, label, isLocal, selected, onSelect }) => {
  const peer = site as PeerSite;
  const reachable = isLocal || peer.reachable;
  const status: SiteStatus = reachable ? (site.status as SiteStatus) || "unknown" : "unreachable";
  const totals = site.cluster?.totals;
  const ctrl = site.controller;

  return (
    <Card
      className={cn(
        "p-5 transition-shadow",
        onSelect && reachable && "cursor-pointer hover:shadow-elevated",
        selected && "ring-2 ring-brand-600/40"
      )}
      onClick={reachable ? onSelect : undefined}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div
            className={cn(
              "flex h-10 w-10 items-center justify-center rounded-lg",
              status === "healthy" ? "bg-emerald-50 text-emerald-600" : status === "degraded" ? "bg-amber-50 text-amber-600" : "bg-rose-50 text-rose-600"
            )}
          >
            <Server className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-slate-900">{site.name || peer.url || "Peer site"}</h3>
              <Badge tone={site.role === "primary" || ctrl?.promoted ? "indigo" : "neutral"}>
                {ctrl?.effective_role || site.role || "—"}
              </Badge>
            </div>
            <p className="text-xs text-slate-500">
              {label} · {site.region || "region unknown"}
            </p>
          </div>
        </div>
        <StatusPill status={status} />
      </div>

      {!reachable ? (
        <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          <div className="flex items-center gap-1.5 font-semibold">
            <XCircle className="h-3.5 w-3.5" /> No response over the inter-site link
          </div>
          <p className="mt-1 break-words">{peer.reason || "Peer did not answer."}</p>
        </div>
      ) : (
        <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
          <Metric
            label="Nodes"
            value={totals ? `${totals.nodes_ready}/${totals.nodes} ready` : "—"}
            hint={site.cluster?.available ? undefined : "K8s API unavailable"}
          />
          <Metric label="Workloads" value={totals ? `${totals.deployments_healthy}/${totals.deployments} healthy` : "—"} />
          <Metric label="Pods" value={totals ? `${totals.pods_ready}/${totals.pods} ready` : "—"} hint={totals ? `${totals.restarts} restarts` : undefined} />
          <Metric
            label="Controller"
            value={ctrl?.available ? (ctrl.dry_run ? "Dry run" : "Active") : "Offline"}
            hint={ctrl?.available ? `loop ${ctrl.last_loop_age_seconds ?? "—"}s ago` : ctrl?.reason}
          />
          <Metric label="API pod" value={site.app?.status || "—"} hint={site.app?.pod} />
          <Metric
            label="Peer link"
            value={ctrl?.peer?.configured ? (ctrl.peer.up === false ? "Down" : ctrl.peer.up ? "Up" : "Checking") : "—"}
            hint={ctrl?.peer?.latency_ms != null ? `${ctrl.peer.latency_ms} ms` : undefined}
          />
          <Metric label="Open incidents" value={ctrl?.open_incidents?.length ?? "—"} />
          <Metric label="Latency" value={isLocal ? "local" : peer.latency_ms != null ? `${peer.latency_ms} ms` : "—"} />
        </dl>
      )}
    </Card>
  );
};

const KIND_ICON: Record<string, React.FC<{ className?: string }>> = {
  detection: AlertTriangle,
  action: Wrench,
  verification: CheckCircle2,
  escalation: ShieldAlert,
  info: CircleDashed,
};

function eventTone(e: HealingEvent): string {
  if (e.kind === "escalation" || e.status === "failed") return "text-rose-600 bg-rose-50 ring-rose-200";
  if (e.kind === "detection") return "text-amber-700 bg-amber-50 ring-amber-200";
  if (e.kind === "verification" && e.status === "succeeded") return "text-emerald-700 bg-emerald-50 ring-emerald-200";
  if (e.kind === "action") return "text-sky-700 bg-sky-50 ring-sky-200";
  return "text-slate-600 bg-slate-50 ring-slate-200";
}

export const EventTimeline: React.FC<{ events: HealingEvent[]; empty?: string; compact?: boolean }> = ({
  events,
  empty = "No self-healing events recorded yet.",
  compact,
}) => {
  if (!events.length) {
    return <p className="py-6 text-center text-sm text-slate-500">{empty}</p>;
  }
  return (
    <ol className="relative space-y-3 border-l border-slate-200 pl-5">
      {events.map((e, i) => {
        const Icon = KIND_ICON[e.kind] || CircleDashed;
        return (
          <li key={`${e.id ?? i}-${e.timestamp}-${e.kind}`} className="relative">
            <span className={cn("absolute -left-[30px] flex h-5 w-5 items-center justify-center rounded-full ring-1", eventTone(e))}>
              <Icon className="h-3 w-3" />
            </span>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
              <span className="font-semibold capitalize text-slate-900">{e.kind}</span>
              <Badge tone="neutral" className="font-mono">{e.condition}</Badge>
              <Badge tone={e.site === "site-a" ? "indigo" : "info"}>{e.site}</Badge>
              {e.status && e.status !== "info" && (
                <span className={cn("font-medium", e.status === "failed" ? "text-rose-600" : e.status === "succeeded" ? "text-emerald-600" : "text-slate-500")}>
                  {e.status}
                </span>
              )}
              <span className="text-slate-400">· {formatRelativeTime(e.timestamp)}</span>
            </div>
            <p className="mt-0.5 text-sm text-slate-700">
              <span className="font-mono text-xs text-slate-500">{e.target}</span>
              {e.action && e.action !== "observe" && <span className="text-slate-500"> → {e.action}</span>}
            </p>
            {!compact && e.message && <p className="text-xs text-slate-500">{e.message}</p>}
          </li>
        );
      })}
    </ol>
  );
};

export const SectionTitle: React.FC<{ icon: React.FC<{ className?: string }>; title: string; subtitle?: string; right?: React.ReactNode }> = ({
  icon: Icon,
  title,
  subtitle,
  right,
}) => (
  <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
    <div className="flex items-center gap-2.5">
      <Icon className="h-4 w-4 text-slate-500" />
      <div>
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
      </div>
    </div>
    {right}
  </div>
);
