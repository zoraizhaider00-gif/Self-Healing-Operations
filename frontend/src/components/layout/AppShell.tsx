import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bell,
  Building2,
  ChevronLeft,
  ChevronRight,
  FileCode2,
  Fingerprint,
  HeartPulse,
  History,
  KeyRound,
  Laptop,
  LayoutDashboard,
  Lock,
  LogOut,
  Monitor,
  Network,
  Search,
  ServerCog,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  UserCheck,
  UserCog,
  Users,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { apiFetch } from "@/lib/api";
import { cn, formatRelativeTime } from "@/lib/utils";
import type { ActivityLogEntry } from "@/types";

interface NavItem {
  to: string;
  label: string;
  icon: React.FC<{ className?: string }>;
  section: "Self-Healing Operations" | "Identity" | "Infrastructure" | "Zero Trust Security" | "Governance";
}

const NAV_ITEMS: NavItem[] = [
  { to: "/operations", label: "Platform Overview", icon: ServerCog, section: "Self-Healing Operations" },
  { to: "/operations/self-healing", label: "Healing Events", icon: HeartPulse, section: "Self-Healing Operations" },
  { to: "/", label: "Dashboard", icon: LayoutDashboard, section: "Identity" },
  { to: "/users", label: "User Management", icon: Users, section: "Identity" },
  { to: "/departments", label: "Departments & OUs", icon: Building2, section: "Identity" },
  { to: "/groups", label: "Groups & Permissions", icon: Shield, section: "Identity" },
  { to: "/computers", label: "Computers", icon: Monitor, section: "Infrastructure" },
  { to: "/passwords", label: "Password & Accounts", icon: KeyRound, section: "Infrastructure" },
  { to: "/policies", label: "Group Policies", icon: FileCode2, section: "Infrastructure" },
  { to: "/network-lab", label: "Cisco Network Lab", icon: Network, section: "Infrastructure" },
  { to: "/zero-trust", label: "Zero Trust Dashboard", icon: Lock, section: "Zero Trust Security" },
  { to: "/zero-trust/identity", label: "Identity Verification", icon: UserCheck, section: "Zero Trust Security" },
  { to: "/zero-trust/mfa", label: "MFA Management", icon: Fingerprint, section: "Zero Trust Security" },
  { to: "/zero-trust/devices", label: "Trusted Devices", icon: Laptop, section: "Zero Trust Security" },
  { to: "/zero-trust/policies", label: "Access Policies", icon: Sliders, section: "Zero Trust Security" },
  { to: "/zero-trust/network", label: "Network Security", icon: Network, section: "Zero Trust Security" },
  { to: "/zero-trust/alerts", label: "Security Alerts", icon: ShieldAlert, section: "Zero Trust Security" },
  { to: "/zero-trust/history", label: "Access Request History", icon: History, section: "Zero Trust Security" },
  { to: "/logs", label: "Activity Logs", icon: Activity, section: "Governance" },
  { to: "/settings", label: "System Settings", icon: Settings, section: "Governance" },
];

export const AppShell: React.FC = () => {
  const { admin, expiresAt, directoryMode, logout } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [globalQuery, setGlobalQuery] = useState("");
  const [showNotifs, setShowNotifs] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [recentAlerts, setRecentAlerts] = useState<ActivityLogEntry[]>([]);
  const [remainingMins, setRemainingMins] = useState<number | null>(null);

  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    const updateRemaining = () => {
      if (!expiresAt) return setRemainingMins(null);
      const mins = Math.max(0, Math.round((new Date(expiresAt).getTime() - Date.now()) / 60000));
      setRemainingMins(mins);
    };
    updateRemaining();
    const id = window.setInterval(updateRemaining, 30000);
    return () => window.clearInterval(id);
  }, [expiresAt]);

  useEffect(() => {
    if (!showNotifs) return;
    apiFetch<{ items: ActivityLogEntry[] }>("/api/logs?limit=6")
      .then((res) => setRecentAlerts(res.items))
      .catch(() => {});
  }, [showNotifs]);

  const currentNav = useMemo(() => {
    return NAV_ITEMS.find((item) => item.to === location.pathname) || NAV_ITEMS[0];
  }, [location.pathname]);

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = globalQuery.trim();
    if (!q) return;
    navigate(`/users?q=${encodeURIComponent(q)}`);
    setGlobalQuery("");
  };

  const sections: NavItem["section"][] = ["Self-Healing Operations", "Identity", "Infrastructure", "Zero Trust Security", "Governance"];

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Dark Navy Collapsible Sidebar */}
      <aside
        className={cn(
          "sticky top-0 flex h-screen shrink-0 flex-col bg-navy-900 text-slate-200 transition-all duration-200",
          collapsed ? "w-[72px]" : "w-64"
        )}
      >
        {/* Brand Header */}
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <Link to="/" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="truncate text-sm font-bold tracking-tight text-white">NEXUS AD</div>
                <div className="truncate text-[10px] font-medium uppercase tracking-wider text-slate-400">
                  Self-Healing Ops
                </div>
              </div>
            )}
          </Link>
          <button
            onClick={() => setCollapsed((v) => !v)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-navy-800 hover:text-white"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {sections.map((section) => (
            <div key={section}>
              {!collapsed && (
                <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  {section}
                </div>
              )}
              <div className="space-y-1">
                {NAV_ITEMS.filter((i) => i.section === section).map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === "/" || item.to === "/zero-trust" || item.to === "/operations"}
                      title={collapsed ? item.label : undefined}
                      className={({ isActive }) =>
                        cn(
                          "flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
                          isActive
                            ? "bg-brand-600 text-white shadow-sm"
                            : "text-slate-300 hover:bg-navy-800 hover:text-white",
                          collapsed && "justify-center px-0"
                        )
                      }
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Sidebar Footer Mode Pill */}
        <div className="border-t border-slate-800 p-3">
          <Link
            to="/settings"
            className={cn(
              "flex items-center gap-2.5 rounded-lg border px-2.5 py-2 text-xs transition-colors",
              directoryMode === "live"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20",
              collapsed && "justify-center px-0"
            )}
          >
            <span
              className={cn(
                "h-2 w-2 shrink-0 rounded-full",
                directoryMode === "live" ? "bg-emerald-400" : "bg-amber-400"
              )}
            />
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <div className="truncate font-semibold">
                  {directoryMode === "live" ? "Live Samba AD" : "Offline Sandbox"}
                </div>
                <div className="truncate text-[10px] opacity-80">Click to configure</div>
              </div>
            )}
          </Link>
        </div>
      </aside>

      {/* Main Content Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-6 backdrop-blur">
          {/* Breadcrumbs */}
          <div className="flex items-center gap-2 text-sm">
            <span className="font-medium text-slate-400">Nexus AD</span>
            <span className="text-slate-300">/</span>
            <span className="font-semibold text-slate-900">{currentNav.label}</span>
          </div>

          {/* Global Search */}
          <form onSubmit={handleGlobalSearch} className="hidden max-w-md flex-1 md:block">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="search"
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
                placeholder="Search directory users by name, username, email..."
                className="h-9 w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-4 text-sm text-slate-800 placeholder:text-slate-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-600/20"
              />
            </div>
          </form>

          {/* Right Utilities */}
          <div className="flex items-center gap-3">
            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => {
                  setShowNotifs((v) => !v);
                  setShowProfileMenu(false);
                }}
                className="relative rounded-lg border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                title="Recent Activity & Alerts"
              >
                <Bell className="h-4 w-4" />
              </button>
              {showNotifs && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-elevated">
                  <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2">
                    <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                      Recent Audit Events
                    </span>
                    <Link
                      to="/logs"
                      onClick={() => setShowNotifs(false)}
                      className="text-xs font-medium text-brand-600 hover:underline"
                    >
                      View all
                    </Link>
                  </div>
                  <div className="max-h-64 space-y-2 overflow-y-auto">
                    {recentAlerts.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-500">No recent events recorded.</p>
                    ) : (
                      recentAlerts.map((item) => (
                        <div key={item.id} className="rounded-lg bg-slate-50 p-2 text-xs">
                          <div className="flex items-center justify-between font-medium text-slate-800">
                            <span>{item.action}</span>
                            <span
                              className={cn(
                                "rounded px-1.5 py-0.5 text-[10px]",
                                item.status === "success"
                                  ? "bg-emerald-100 text-emerald-700"
                                  : "bg-rose-100 text-rose-700"
                              )}
                            >
                              {item.status}
                            </span>
                          </div>
                          <div className="mt-0.5 text-slate-500">
                            {item.target_name} · {formatRelativeTime(item.timestamp)}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Admin Profile Menu */}
            <div className="relative">
              <button
                onClick={() => {
                  setShowProfileMenu((v) => !v);
                  setShowNotifs(false);
                }}
                className="flex items-center gap-2.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-left hover:bg-slate-50"
              >
                <div className="flex h-7 w-7 items-center justify-center rounded-full bg-brand-600 text-xs font-semibold text-white">
                  {admin?.full_name?.slice(0, 2).toUpperCase() || "AD"}
                </div>
                <div className="hidden sm:block">
                  <div className="text-xs font-semibold text-slate-900">{admin?.full_name}</div>
                  <div className="text-[11px] text-slate-500">@{admin?.username}</div>
                </div>
              </button>

              {showProfileMenu && (
                <div className="absolute right-0 mt-2 w-64 rounded-xl border border-slate-200 bg-white p-2 shadow-elevated">
                  <div className="border-b border-slate-100 px-3 py-2">
                    <div className="text-xs font-semibold text-slate-900">{admin?.full_name}</div>
                    <div className="text-xs text-slate-500">{admin?.email}</div>
                    {remainingMins !== null && (
                      <div className="mt-1 text-[11px] text-slate-400">
                        Session expires in {remainingMins} min
                      </div>
                    )}
                  </div>
                  <div className="mt-1 space-y-1">
                    <Link
                      to="/settings"
                      onClick={() => setShowProfileMenu(false)}
                      className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <UserCog className="h-4 w-4 text-slate-500" />
                      Directory &amp; Security Settings
                    </Link>
                    <button
                      onClick={logout}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium text-rose-600 hover:bg-rose-50"
                    >
                      <LogOut className="h-4 w-4" />
                      Sign out
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Main View Area */}
        <main className="mx-auto w-full max-w-[1440px] flex-1 p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
