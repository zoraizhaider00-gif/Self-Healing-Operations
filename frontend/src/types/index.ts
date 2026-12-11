export type DirectoryMode = "live" | "sandbox";

export interface AdminProfile {
  id: number;
  username: string;
  full_name: string;
  email: string;
  role: string;
  last_login?: string | null;
}

export interface DirectoryHealth {
  connected: boolean;
  mode: DirectoryMode;
  latency_ms?: number;
  protocol?: string;
  dc_host?: string;
  port?: number;
  default_naming_context?: string;
  dns_hostname?: string;
  domain_functionality?: string;
  tls_secured?: boolean;
  domain_name?: string;
}

export interface DashboardSummary {
  directory_mode: DirectoryMode;
  connected: boolean;
  error: string | null;
  health: DirectoryHealth;
  stats: {
    total_users: number;
    active_users: number;
    disabled_users: number;
    locked_users: number;
    total_departments: number;
    security_groups: number;
    domain_computers: number;
  } | null;
  department_chart: { department: string; users: number }[];
  status_chart: { name: string; value: number; color: string }[];
  recent_users: ADUser[];
  recent_activities: ActivityLogEntry[];
}

export interface ADUser {
  dn: string;
  username: string;
  upn: string;
  first_name: string;
  last_name: string;
  full_name: string;
  employee_id: string;
  email: string;
  department: string;
  job_title: string;
  ou_dn: string;
  enabled: boolean;
  locked: boolean;
  status: "Active" | "Disabled" | "Locked";
  must_change_password: boolean;
  groups: string[];
  member_of_dns: string[];
  created_at?: string | null;
  last_logon?: string | null;
}

export interface DepartmentItem {
  name: string;
  ou_dn: string;
  code: string;
  manager: string;
  description: string;
  vlan_id?: number | null;
  subnet: string;
  user_count: number;
  created_at?: string | null;
}

export interface GroupMember {
  username: string;
  full_name: string;
  dn: string;
  department: string;
}

export interface SecurityGroup {
  name: string;
  dn: string;
  description: string;
  scope: "Global" | "DomainLocal" | "Universal";
  group_type: "Security" | "Distribution";
  ou_dn?: string;
  member_count: number;
  members?: GroupMember[];
  member_dns: string[];
  created_at?: string | null;
}

export interface DomainComputer {
  name: string;
  dn: string;
  dns_hostname: string;
  os_name: string;
  os_version: string;
  ou_dn: string;
  department: string;
  enabled: boolean;
  created_at?: string | null;
}

export interface PasswordPolicy {
  min_pwd_length: number;
  pwd_history_length: number;
  max_pwd_age_days: number;
  min_pwd_age_days: number;
  lockout_threshold: number;
  lockout_duration_mins: number;
  lockout_window_mins: number;
  complexity_enabled: boolean;
}

export interface GPOItem {
  guid: string;
  name: string;
  linked_ou: string;
  sysvol_path: string;
  version: number;
  status: string;
  description?: string;
  updated_at?: string | null;
}

export interface ActivityLogEntry {
  id: number;
  timestamp: string;
  actor_username: string;
  action: string;
  target_type: string;
  target_name: string;
  target_dn?: string;
  status: "success" | "failure";
  mode: DirectoryMode;
  details: string;
  ip_address?: string;
}

export interface ADSettings {
  directory_mode: DirectoryMode;
  dc_host: string;
  ldap_port: number;
  ldaps_port: number;
  use_ldaps: boolean;
  use_starttls: boolean;
  verify_tls: boolean;
  domain_name: string;
  netbios_name: string;
  base_dn: string;
  bind_dn: string;
  has_bind_password: boolean;
  timeout_seconds: number;
  updated_at?: string | null;
  samba_compatibility_notes: string[];
}

export interface CiscoLabBlueprint {
  title: string;
  simulation_notice: string;
  devices: { id: string; name: string; model: string; role: string }[];
  vlans: {
    vlan_id: number;
    name: string;
    department: string;
    subnet: string;
    gateway: string;
    dhcp_pool: string;
    switch_ports: string;
  }[];
  ip_table: {
    device: string;
    interface: string;
    ip: string;
    mask: string;
    vlan: number;
    notes: string;
  }[];
  acl_rules: {
    acl_name: string;
    applied_on: string;
    rule: string;
    effect: string;
  }[];
  router_ios: string;
  switch_ios: string;
  server_pt_services: { service: string; status: string; details: string }[];
  verification_tests: { id: string; test: string; command: string; expected: string }[];
}

// --- Zero Trust Security Module (Part 2) ---

export type PolicyDecision = "ALLOW" | "DENY" | "REQUIRE_MFA" | "REQUIRE_ADMIN_APPROVAL";

export interface ZeroTrustDashboardData {
  directory_mode: DirectoryMode;
  overall_status: string;
  metrics: {
    total_devices: number;
    trusted_devices: number;
    untrusted_devices: number;
    total_access_requests: number;
    allowed_requests: number;
    denied_requests: number;
    open_security_alerts: number;
    total_security_alerts: number;
    failed_auth_attempts: number;
    mfa_enabled_users: number;
    active_policies: number;
  };
  device_trust_chart: { name: string; value: number; color: string }[];
  access_decision_chart: { name: string; value: number; color: string }[];
  department_security_stats: { department: string; allowed: number; denied: number; challenged: number }[];
  recent_access_events: {
    id: number;
    request_id: string;
    username: string;
    user_department: string;
    device_name: string;
    resource: string;
    decision: PolicyDecision;
    policy_name: string;
    is_simulated: boolean;
    created_at: string;
  }[];
  recent_alerts: {
    id: number;
    title: string;
    severity: string;
    status: string;
    is_simulated: boolean;
    created_at: string;
  }[];
}

export interface RegisteredDeviceItem {
  id: number;
  device_uid: string;
  device_name: string;
  owner_username: string;
  department: string;
  operating_system: string;
  os_version: string;
  device_fingerprint: string;
  trust_status: "trusted" | "untrusted" | "revoked";
  registration_status: "pending_approval" | "approved" | "revoked";
  approved_by?: string | null;
  approved_at?: string | null;
  last_seen_at?: string | null;
  notes: string;
  created_at?: string | null;
}

export interface MFASettingsItem {
  username: string;
  is_enabled: boolean;
  is_verified: boolean;
  failed_attempts: number;
  last_verified_at?: string | null;
  backup_codes_remaining: number;
}

export interface AccessPolicyItem {
  id: number;
  name: string;
  description: string;
  resource: string;
  department_scope: string;
  allowed_roles: string[];
  allowed_groups: string[];
  allowed_vlans: number[];
  require_trusted_device: boolean;
  require_mfa: boolean;
  require_admin_approval_on_untrusted: boolean;
  effect: "ALLOW" | "DENY";
  priority: number;
  is_active: boolean;
  created_by: string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AccessEvaluationResult {
  request_id: string;
  decision: PolicyDecision;
  reason: string;
  username: string;
  user_department: string;
  user_role: string;
  resource: string;
  device_uid?: string | null;
  device_trust_status: string;
  policy_name: string;
  checks: Record<string, unknown>;
  alert_triggered: boolean;
  is_simulated: boolean;
}

export interface AccessLogItem {
  id: number;
  request_id: string;
  username: string;
  user_role: string;
  user_department: string;
  device_id?: number | null;
  device_name: string;
  device_trust_status: string;
  resource: string;
  action: string;
  source_vlan?: number | null;
  source_ip: string;
  mfa_verified: boolean;
  policy_name: string;
  decision: PolicyDecision;
  reason: string;
  is_simulated: boolean;
  created_at: string;
}

export interface SecurityAlertItem {
  id: number;
  alert_type: string;
  severity: "low" | "medium" | "high" | "critical";
  title: string;
  description: string;
  username: string;
  device_id?: number | null;
  resource: string;
  status: "open" | "acknowledged" | "resolved";
  is_simulated: boolean;
  acknowledged_by?: string | null;
  acknowledged_at?: string | null;
  created_at: string;
}

export interface AuthEventItem {
  id: number;
  username: string;
  auth_method: string;
  outcome: "success" | "failure";
  failure_reason: string;
  source_ip: string;
  device_uid: string;
  is_simulated: boolean;
  created_at: string;
}

export interface NetworkSecurityData {
  simulation_disclaimer: string;
  vlans: CiscoLabBlueprint["vlans"];
  acl_rules: CiscoLabBlueprint["acl_rules"];
  segmentation_policies: { source: string; destination: string; policy: string; enforcement: string }[];
  simulated_blocked_connections: {
    id: string;
    source_vlan: number;
    source_ip: string;
    dest_ip: string;
    protocol: string;
    acl: string;
    action: string;
  }[];
  network_security_events: {
    id: number;
    request_id: string;
    username: string;
    source_vlan?: number | null;
    source_ip: string;
    resource: string;
    decision: string;
    reason: string;
    is_simulated: boolean;
    created_at: string;
  }[];
}
