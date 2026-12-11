// Types for the Self-Healing Operations API (/api/platform/*).

export type SiteStatus = "healthy" | "degraded" | "critical" | "unknown" | "unreachable";

export interface NodeInfo {
  name: string;
  ready: boolean;
  roles: string[];
  kubelet_version: string;
  os_image: string;
  cpu_capacity: string;
  memory_capacity: string;
  cpu_usage?: string | null;
  memory_usage?: string | null;
  pressure: string[];
  internal_ip: string;
  age_seconds: number | null;
}

export interface DeploymentInfo {
  name: string;
  desired: number;
  ready: number;
  available: number;
  updated: number;
  min_replicas: number;
  managed: boolean;
  image: string;
  healthy: boolean;
  strategy: string;
}

export interface PodInfo {
  name: string;
  app: string;
  phase: string;
  ready: boolean;
  restarts: number;
  reason: string;
  last_termination: string;
  node: string;
  pod_ip: string;
  age_seconds: number | null;
}

export interface ClusterSummary {
  available: boolean;
  reason?: string;
  namespace?: string;
  metrics_server?: boolean;
  nodes?: NodeInfo[];
  deployments?: DeploymentInfo[];
  pods?: PodInfo[];
  totals?: {
    nodes: number;
    nodes_ready: number;
    deployments: number;
    deployments_healthy: number;
    pods: number;
    pods_ready: number;
    restarts: number;
  };
}

export interface HealingEvent {
  id?: number;
  timestamp: string;
  site: string;
  source: string;
  kind: "detection" | "action" | "verification" | "escalation" | "info";
  condition: string;
  target: string;
  action: string;
  status: string;
  incident_id: string;
  message: string;
  details: string;
}

export interface ControllerStatus {
  available: boolean;
  reason?: string;
  site?: string;
  role?: string;
  promoted?: boolean;
  effective_role?: string;
  dry_run?: boolean;
  interval_seconds?: number;
  last_loop_age_seconds?: number | null;
  last_error?: string;
  latency_ms?: number;
  peer?: {
    name: string;
    configured: boolean;
    up: boolean | null;
    consecutive_failures: number;
    latency_ms: number | null;
    last_error: string;
  };
  deployments?: { name: string; desired: number; ready: number; floor: number }[];
  open_incidents?: {
    id: string;
    condition: string;
    target: string;
    open_seconds: number;
    actions: number;
    escalated: boolean;
    message: string;
  }[];
  action_budget?: { max_per_hour: number; cooldown_seconds: number; used: Record<string, number> };
  unreported_events?: number;
  recent_events?: HealingEvent[];
}

export interface AppHealth {
  status: string;
  pod: string;
  database: string;
  fault_injected: boolean;
  fault_reason: string;
  uptime_seconds: number;
}

export interface SiteSummary {
  name: string;
  role: string;
  region: string;
  generated_at: string;
  status: SiteStatus;
  app: AppHealth;
  cluster: ClusterSummary;
  controller: ControllerStatus;
  recent_events?: HealingEvent[];
}

export interface PeerSite extends Partial<SiteSummary> {
  configured: boolean;
  reachable: boolean;
  latency_ms?: number;
  url?: string;
  reason?: string;
}

export interface ActiveAlert {
  alertname: string;
  severity: string;
  site: string;
  state: string;
  summary: string;
  active_at: string;
}

export interface StoredAlert {
  alertname: string;
  severity: string;
  status: string;
  site: string;
  summary: string;
  starts_at: string;
  ends_at: string;
  received_at: string;
}

export interface PlatformOverview {
  generated_at: string;
  overall_status: SiteStatus;
  local_site: SiteSummary;
  peer_site: PeerSite;
  alerts: { available: boolean; reason?: string; alerts: ActiveAlert[] };
  alert_history: StoredAlert[];
  events: HealingEvent[];
  monitoring: {
    prometheus_url_configured: boolean;
    grafana_url: string;
    targets: {
      available: boolean;
      reason?: string;
      total?: number;
      up?: number;
      targets?: { job: string; instance: string; health: string; last_error: string }[];
    };
  };
  chaos_enabled: boolean;
}
