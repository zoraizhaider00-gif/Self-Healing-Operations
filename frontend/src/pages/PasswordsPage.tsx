import React, { useCallback, useEffect, useState } from "react";
import { KeyRound, LockOpen, Power, RefreshCw, Save, ShieldAlert } from "lucide-react";
import { AdOfflineBanner } from "@/components/ui/AdOfflineBanner";
import { Badge, Button, Card, FieldLabel, Input, Modal } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import type { ADUser, PasswordPolicy } from "@/types";

export const PasswordsPage: React.FC = () => {
  const { directoryMode } = useAuth();
  const [policy, setPolicy] = useState<PasswordPolicy | null>(null);
  const [flagged, setFlagged] = useState<ADUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [adError, setAdError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const [resetTarget, setResetTarget] = useState<ADUser | null>(null);
  const [newPwd, setNewPwd] = useState("");
  const [mustChange, setMustChange] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setAdError(null);
    try {
      const res = await apiFetch<{ policy: PasswordPolicy; attention_accounts: ADUser[] }>(
        "/api/security/password-policy"
      );
      setPolicy(res.policy);
      setFlagged(res.attention_accounts);
    } catch (err) {
      setAdError(err instanceof ApiError ? err.message : "Failed to load domain password policy.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSavePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!policy) return;
    setMsg(null);
    try {
      const res = await apiFetch<{ policy: PasswordPolicy }>("/api/security/password-policy", {
        method: "PUT",
        body: JSON.stringify(policy),
      });
      setPolicy(res.policy);
      setMsg({ tone: "success", text: "Domain password and lockout policy updated." });
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to update policy." });
    }
  };

  const handleAccountAction = async (username: string, action: "unlock" | "enable") => {
    setMsg(null);
    try {
      await apiFetch(`/api/users/${encodeURIComponent(username)}/${action}`, { method: "POST" });
      setMsg({ tone: "success", text: `Account '${username}' ${action}ed successfully.` });
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : `Failed to ${action} account.` });
    }
  };

  const handleResetPwd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTarget) return;
    setMsg(null);
    try {
      await apiFetch(`/api/users/${encodeURIComponent(resetTarget.username)}/reset-password`, {
        method: "POST",
        body: JSON.stringify({ new_password: newPwd, must_change_password: mustChange }),
      });
      setMsg({ tone: "success", text: `Password reset completed for '${resetTarget.username}'.` });
      setResetTarget(null);
      setNewPwd("");
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to reset password." });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Password &amp; Account Controls</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Configure domain-wide password complexity, lockout thresholds, and remediate locked or disabled accounts.
          </p>
        </div>
        <Button variant="outline" onClick={loadData} disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      <AdOfflineBanner mode={directoryMode} error={adError} onRetry={loadData} />

      {msg && (
        <div
          className={`rounded-xl border px-4 py-3 text-sm ${
            msg.tone === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          {msg.text}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Domain Password & Lockout Policy */}
        <Card className="p-6 lg:col-span-6">
          <div className="mb-4 flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <KeyRound className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">Domain Password &amp; Lockout Policy</h2>
              <p className="text-xs text-slate-500">Mapped directly to Samba AD root domain attributes</p>
            </div>
          </div>

          {policy ? (
            <form onSubmit={handleSavePolicy} className="grid grid-cols-2 gap-4">
              <div>
                <FieldLabel>Min Password Length</FieldLabel>
                <Input
                  type="number"
                  min={4}
                  max={24}
                  value={policy.min_pwd_length}
                  onChange={(e) => setPolicy({ ...policy, min_pwd_length: Number(e.target.value) })}
                />
              </div>
              <div>
                <FieldLabel>Password History Count</FieldLabel>
                <Input
                  type="number"
                  min={0}
                  max={24}
                  value={policy.pwd_history_length}
                  onChange={(e) => setPolicy({ ...policy, pwd_history_length: Number(e.target.value) })}
                />
              </div>
              <div>
                <FieldLabel>Max Password Age (Days)</FieldLabel>
                <Input
                  type="number"
                  min={1}
                  max={365}
                  value={policy.max_pwd_age_days}
                  onChange={(e) => setPolicy({ ...policy, max_pwd_age_days: Number(e.target.value) })}
                />
              </div>
              <div>
                <FieldLabel>Min Password Age (Days)</FieldLabel>
                <Input
                  type="number"
                  min={0}
                  max={90}
                  value={policy.min_pwd_age_days}
                  onChange={(e) => setPolicy({ ...policy, min_pwd_age_days: Number(e.target.value) })}
                />
              </div>
              <div>
                <FieldLabel>Lockout Threshold (Attempts)</FieldLabel>
                <Input
                  type="number"
                  min={0}
                  max={50}
                  value={policy.lockout_threshold}
                  onChange={(e) => setPolicy({ ...policy, lockout_threshold: Number(e.target.value) })}
                />
              </div>
              <div>
                <FieldLabel>Lockout Duration (Minutes)</FieldLabel>
                <Input
                  type="number"
                  min={1}
                  max={1440}
                  value={policy.lockout_duration_mins}
                  onChange={(e) => setPolicy({ ...policy, lockout_duration_mins: Number(e.target.value) })}
                />
              </div>
              <div className="col-span-2">
                <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={policy.complexity_enabled}
                    onChange={(e) => setPolicy({ ...policy, complexity_enabled: e.target.checked })}
                  />
                  Enforce Password Complexity (upper, lower, digits, symbols)
                </label>
              </div>
              <div className="col-span-2 flex justify-end pt-2">
                <Button type="submit">
                  <Save className="h-4 w-4" /> Save Domain Policy
                </Button>
              </div>
            </form>
          ) : (
            <p className="py-10 text-center text-xs text-slate-400">
              Policy parameters unavailable while AD server is unreachable.
            </p>
          )}
        </Card>

        {/* Accounts Needing Attention */}
        <Card className="p-6 lg:col-span-6">
          <div className="mb-4 flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-50 text-amber-600">
              <ShieldAlert className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">Account Remediation Queue</h2>
              <p className="text-xs text-slate-500">Locked, disabled, or password-expired accounts</p>
            </div>
          </div>

          {flagged.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 py-12 text-center text-xs text-slate-400">
              {adError ? "Connect AD DC to inspect account lockouts." : "All directory accounts are healthy."}
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {flagged.map((u) => (
                <div key={u.username} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <div className="text-sm font-semibold text-slate-900">{u.full_name}</div>
                    <div className="text-xs text-slate-500">
                      @{u.username} · {u.department}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={u.locked ? "danger" : !u.enabled ? "neutral" : "warning"}>
                      {u.locked ? "Locked" : !u.enabled ? "Disabled" : "Must Change Pwd"}
                    </Badge>
                    {u.locked && (
                      <Button size="sm" variant="outline" onClick={() => handleAccountAction(u.username, "unlock")}>
                        <LockOpen className="h-3.5 w-3.5" /> Unlock
                      </Button>
                    )}
                    {!u.enabled && (
                      <Button size="sm" variant="outline" onClick={() => handleAccountAction(u.username, "enable")}>
                        <Power className="h-3.5 w-3.5" /> Enable
                      </Button>
                    )}
                    <Button size="sm" variant="ghost" onClick={() => setResetTarget(u)}>
                      Reset Pwd
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Modal
        open={Boolean(resetTarget)}
        onClose={() => setResetTarget(null)}
        title={`Reset Password: @${resetTarget?.username || ""}`}
      >
        <form onSubmit={handleResetPwd} className="space-y-4">
          <div>
            <FieldLabel required>New Password</FieldLabel>
            <Input
              type="password"
              value={newPwd}
              onChange={(e) => setNewPwd(e.target.value)}
              minLength={8}
              required
            />
          </div>
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input type="checkbox" checked={mustChange} onChange={(e) => setMustChange(e.target.checked)} />
            Force password change at next logon
          </label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setResetTarget(null)}>
              Cancel
            </Button>
            <Button type="submit">Apply Reset</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
