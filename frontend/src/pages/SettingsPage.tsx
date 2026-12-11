import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Info, KeyRound, PlugZap, Save, Server, XCircle } from "lucide-react";
import { Badge, Button, Card, FieldLabel, Input, Select } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import type { ADSettings, DirectoryHealth } from "@/types";

export const SettingsPage: React.FC = () => {
  const { setDirectoryMode } = useAuth();
  const [settings, setSettings] = useState<ADSettings | null>(null);
  const [bindPassword, setBindPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<(DirectoryHealth & { error?: string }) | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const [pwdForm, setPwdForm] = useState({ current_password: "", new_password: "" });
  const [pwdMsg, setPwdMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const loadSettings = useCallback(async () => {
    const res = await apiFetch<ADSettings>("/api/settings");
    setSettings(res);
    setDirectoryMode(res.directory_mode);
  }, [setDirectoryMode]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setMsg(null);
    try {
      await apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          directory_mode: settings.directory_mode,
          dc_host: settings.dc_host,
          ldap_port: settings.ldap_port,
          ldaps_port: settings.ldaps_port,
          use_ldaps: settings.use_ldaps,
          use_starttls: settings.use_starttls,
          verify_tls: settings.verify_tls,
          domain_name: settings.domain_name,
          netbios_name: settings.netbios_name,
          base_dn: settings.base_dn,
          bind_dn: settings.bind_dn,
          bind_password: bindPassword || undefined,
          timeout_seconds: settings.timeout_seconds,
        }),
      });
      setDirectoryMode(settings.directory_mode);
      setBindPassword("");
      setMsg({ tone: "success", text: "Active Directory configuration saved." });
      await loadSettings();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to save settings." });
    } finally {
      setSaving(false);
    }
  };

  const handleTestConnection = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await apiFetch<DirectoryHealth & { error?: string }>("/api/settings/test-connection", {
        method: "POST",
      });
      setTestResult(res);
    } catch (err) {
      setTestResult({
        connected: false,
        mode: settings?.directory_mode || "live",
        error: err instanceof ApiError ? err.message : "Connection test failed.",
      });
    } finally {
      setTesting(false);
    }
  };

  const handleChangeAdminPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdMsg(null);
    try {
      await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify(pwdForm),
      });
      setPwdForm({ current_password: "", new_password: "" });
      setPwdMsg({ tone: "success", text: "Console administrator password updated." });
    } catch (err) {
      setPwdMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to update password." });
    }
  };

  if (!settings) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading settings...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">System Settings</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Configure Samba Active Directory DC connection, security transport, and console credentials.
          </p>
        </div>
        <Button variant="outline" onClick={handleTestConnection} disabled={testing}>
          <PlugZap className="h-4 w-4" />
          {testing ? "Testing Bind..." : "Test AD Connection"}
        </Button>
      </div>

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

      {testResult && (
        <Card
          className={`p-4 ${
            testResult.connected ? "border-emerald-200 bg-emerald-50/70" : "border-rose-200 bg-rose-50/70"
          }`}
        >
          <div className="flex items-start gap-3">
            {testResult.connected ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-600" />
            ) : (
              <XCircle className="mt-0.5 h-5 w-5 text-rose-600" />
            )}
            <div className="flex-1 text-xs">
              <div className="font-semibold text-slate-900">
                {testResult.connected ? "Directory Bind Successful" : "Directory Connection Failed"}
              </div>
              {testResult.connected ? (
                <div className="mt-1 grid grid-cols-2 gap-2 text-slate-700 sm:grid-cols-4">
                  <span>Protocol: {testResult.protocol}</span>
                  <span>Latency: {testResult.latency_ms}ms</span>
                  <span>Naming Context: {testResult.default_naming_context}</span>
                  <span>TLS Secured: {testResult.tls_secured ? "Yes" : "No"}</span>
                </div>
              ) : (
                <p className="mt-1 text-rose-800">{testResult.error}</p>
              )}
            </div>
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* AD Connection Form */}
        <Card className="p-6 lg:col-span-7">
          <div className="mb-5 flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <Server className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">Samba Active Directory Connection</h2>
              <p className="text-xs text-slate-500">Configurable IP/hostname for your VMware Ubuntu Samba AD DC</p>
            </div>
          </div>

          <form onSubmit={handleSave} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <FieldLabel required>Directory Operation Mode</FieldLabel>
              <Select
                value={settings.directory_mode}
                onChange={(e) =>
                  setSettings({ ...settings, directory_mode: e.target.value as "live" | "sandbox" })
                }
              >
                <option value="live">Live Samba AD DC (Real LDAP/LDAPS against Ubuntu VM)</option>
                <option value="sandbox">Offline Sandbox Mode (Local SQLite Simulation Only)</option>
              </Select>
            </div>

            <div>
              <FieldLabel required>DC Host / IP Address</FieldLabel>
              <Input
                value={settings.dc_host}
                onChange={(e) => setSettings({ ...settings, dc_host: e.target.value })}
                placeholder="e.g. 192.168.180.10 or dc1.corp.example.test"
                required
              />
            </div>
            <div>
              <FieldLabel required>AD Domain Name</FieldLabel>
              <Input
                value={settings.domain_name}
                onChange={(e) => setSettings({ ...settings, domain_name: e.target.value })}
                placeholder="corp.example.test"
                required
              />
            </div>

            <div>
              <FieldLabel required>Base DN</FieldLabel>
              <Input
                value={settings.base_dn}
                onChange={(e) => setSettings({ ...settings, base_dn: e.target.value })}
                placeholder="DC=corp,DC=example,DC=test"
                required
              />
            </div>
            <div>
              <FieldLabel required>NetBIOS Domain</FieldLabel>
              <Input
                value={settings.netbios_name}
                onChange={(e) => setSettings({ ...settings, netbios_name: e.target.value })}
                placeholder="CORP"
                required
              />
            </div>

            <div>
              <FieldLabel required>Bind DN / UPN</FieldLabel>
              <Input
                value={settings.bind_dn}
                onChange={(e) => setSettings({ ...settings, bind_dn: e.target.value })}
                placeholder="Administrator@corp.example.test"
                required
              />
            </div>
            <div>
              <FieldLabel>
                Bind Password {settings.has_bind_password ? "(Stored — leave blank to keep)" : "(Required for Live AD)"}
              </FieldLabel>
              <Input
                type="password"
                value={bindPassword}
                onChange={(e) => setBindPassword(e.target.value)}
                placeholder={settings.has_bind_password ? "••••••••••••" : "Enter Samba AD Administrator password"}
              />
            </div>

            <div>
              <FieldLabel>LDAP Port</FieldLabel>
              <Input
                type="number"
                value={settings.ldap_port}
                onChange={(e) => setSettings({ ...settings, ldap_port: Number(e.target.value) })}
              />
            </div>
            <div>
              <FieldLabel>LDAPS Port</FieldLabel>
              <Input
                type="number"
                value={settings.ldaps_port}
                onChange={(e) => setSettings({ ...settings, ldaps_port: Number(e.target.value) })}
              />
            </div>

            <div className="space-y-2 sm:col-span-2">
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={settings.use_ldaps}
                  onChange={(e) => setSettings({ ...settings, use_ldaps: e.target.checked })}
                />
                Use LDAPS (SSL/TLS on port 636 — recommended for Samba AD password operations)
              </label>
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={settings.use_starttls}
                  disabled={settings.use_ldaps}
                  onChange={(e) => setSettings({ ...settings, use_starttls: e.target.checked })}
                />
                Use StartTLS on LDAP port 389 (when LDAPS is off)
              </label>
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={settings.verify_tls}
                  onChange={(e) => setSettings({ ...settings, verify_tls: e.target.checked })}
                />
                Verify DC TLS Certificate (disable if using Samba auto-generated self-signed cert)
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-2 sm:col-span-2">
              <Button type="submit" disabled={saving}>
                <Save className="h-4 w-4" />
                {saving ? "Saving..." : "Save Configuration"}
              </Button>
            </div>
          </form>
        </Card>

        {/* Right Column: Samba Notes & Console Admin Security */}
        <div className="space-y-6 lg:col-span-5">
          <Card className="p-5">
            <div className="mb-3 flex items-center gap-2">
              <Info className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-slate-900">Samba AD Compatibility Notes</h2>
            </div>
            <ul className="space-y-2 text-xs leading-relaxed text-slate-600">
              {settings.samba_compatibility_notes.map((n) => (
                <li key={n} className="rounded-lg bg-slate-50 p-2.5">
                  {n}
                </li>
              ))}
            </ul>
          </Card>

          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-slate-700" />
                <h2 className="text-sm font-semibold text-slate-900">Console Administrator Password</h2>
              </div>
              <Badge tone="neutral">Local SQLite Auth</Badge>
            </div>
            {pwdMsg && (
              <div
                className={`mb-3 rounded-lg border px-3 py-2 text-xs ${
                  pwdMsg.tone === "success"
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-rose-200 bg-rose-50 text-rose-800"
                }`}
              >
                {pwdMsg.text}
              </div>
            )}
            <form onSubmit={handleChangeAdminPassword} className="space-y-3">
              <div>
                <FieldLabel required>Current Password</FieldLabel>
                <Input
                  type="password"
                  value={pwdForm.current_password}
                  onChange={(e) => setPwdForm({ ...pwdForm, current_password: e.target.value })}
                  required
                />
              </div>
              <div>
                <FieldLabel required>New Password (min 10 chars, complex)</FieldLabel>
                <Input
                  type="password"
                  value={pwdForm.new_password}
                  onChange={(e) => setPwdForm({ ...pwdForm, new_password: e.target.value })}
                  required
                />
              </div>
              <Button type="submit" variant="secondary" size="sm">
                Update Console Password
              </Button>
            </form>
          </Card>
        </div>
      </div>
    </div>
  );
};
