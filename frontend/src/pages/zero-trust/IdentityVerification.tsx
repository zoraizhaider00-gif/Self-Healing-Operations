import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Lock, RefreshCw, ShieldCheck, UserCheck, XCircle } from "lucide-react";
import { Badge, Button, Card, FieldLabel, Input } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { ADUser, AuthEventItem } from "@/types";

export const IdentityVerification: React.FC = () => {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<{
    authenticated: boolean;
    reason?: string;
    mode?: string;
    mfa_enrolled?: boolean;
    user?: ADUser;
  } | null>(null);
  const [events, setEvents] = useState<AuthEventItem[]>([]);

  const loadEvents = useCallback(async () => {
    try {
      const res = await apiFetch<{ items: AuthEventItem[] }>("/api/zero-trust/identity/events");
      setEvents(res.items);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadEvents();
  }, [loadEvents]);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setChecking(true);
    setResult(null);
    try {
      const res = await apiFetch<typeof result>("/api/zero-trust/identity/authenticate", {
        method: "POST",
        body: JSON.stringify({ username: username.trim(), password }),
      });
      setResult(res);
      setPassword("");
      await loadEvents();
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Identity Verification &amp; Least Privilege</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Verify employee AD credentials directly against Samba AD / Sandbox without storing user passwords in SQLite.
          </p>
        </div>
        <Button variant="outline" onClick={loadEvents}>
          <RefreshCw className="h-4 w-4" /> Refresh Events
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="p-6 lg:col-span-5">
          <div className="mb-4 flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <UserCheck className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">Verify AD Employee Identity</h2>
              <p className="text-xs text-slate-500">Checks enabled status, lockout state, role, and group membership</p>
            </div>
          </div>

          <form onSubmit={handleVerify} className="space-y-4">
            <div>
              <FieldLabel required>Employee Username</FieldLabel>
              <Input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. smalik or arahman"
                required
              />
            </div>
            <div>
              <FieldLabel required>AD Password</FieldLabel>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Verified via LDAP bind (never saved)"
                required
              />
            </div>
            <Button type="submit" disabled={checking} className="w-full">
              <Lock className="h-4 w-4" />
              {checking ? "Verifying Directory Identity..." : "Authenticate & Inspect Claims"}
            </Button>
          </form>

          {result && (
            <div
              className={`mt-5 rounded-xl border p-4 text-xs ${
                result.authenticated
                  ? "border-emerald-200 bg-emerald-50/80 text-emerald-900"
                  : "border-rose-200 bg-rose-50/80 text-rose-900"
              }`}
            >
              <div className="flex items-center gap-2 font-semibold">
                {result.authenticated ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <XCircle className="h-4 w-4 text-rose-600" />
                )}
                {result.authenticated ? "Identity Verified" : "Authentication Denied"}
              </div>
              {result.reason && <p className="mt-1">{result.reason}</p>}
              {result.user && (
                <div className="mt-3 space-y-1.5 border-t border-slate-200/70 pt-2.5 text-slate-700">
                  <div>
                    <span className="font-semibold">Full Name:</span> {result.user.full_name}
                  </div>
                  <div>
                    <span className="font-semibold">Department / Role:</span> {result.user.department} ·{" "}
                    {result.user.job_title || "Staff"}
                  </div>
                  <div className="flex flex-wrap items-center gap-1">
                    <span className="font-semibold">AD Groups:</span>
                    {result.user.groups.length === 0 ? (
                      <span>None</span>
                    ) : (
                      result.user.groups.map((g) => (
                        <Badge key={g} tone="indigo">
                          {g}
                        </Badge>
                      ))
                    )}
                  </div>
                  <div className="flex items-center gap-2 pt-1">
                    <KeyRound className="h-3.5 w-3.5" />
                    <span>App-level TOTP MFA Enrolled:</span>
                    <Badge tone={result.mfa_enrolled ? "success" : "warning"}>
                      {result.mfa_enrolled ? "Enabled" : "Not Enrolled"}
                    </Badge>
                  </div>
                </div>
              )}
            </div>
          )}
        </Card>

        <Card className="overflow-hidden lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-slate-900">Authentication Event Stream</h2>
            </div>
            <span className="text-xs text-slate-500">Login &amp; MFA attempts</span>
          </div>
          <div className="max-h-[460px] overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Timestamp</th>
                  <th className="px-4 py-2.5">Username</th>
                  <th className="px-4 py-2.5">Method</th>
                  <th className="px-4 py-2.5">Outcome</th>
                  <th className="px-4 py-2.5">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-slate-400">
                      No authentication events recorded yet.
                    </td>
                  </tr>
                ) : (
                  events.map((ev) => (
                    <tr key={ev.id}>
                      <td className="whitespace-nowrap px-4 py-2.5 text-slate-500">{formatDateTime(ev.created_at)}</td>
                      <td className="px-4 py-2.5 font-semibold text-slate-900">@{ev.username}</td>
                      <td className="px-4 py-2.5 font-mono text-slate-600">{ev.auth_method}</td>
                      <td className="px-4 py-2.5">
                        <Badge tone={ev.outcome === "success" ? "success" : "danger"}>{ev.outcome}</Badge>
                      </td>
                      <td className="px-4 py-2.5 text-slate-500">{ev.failure_reason || "Verified"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
};
