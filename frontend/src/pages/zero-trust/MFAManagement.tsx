import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Info, KeyRound, RefreshCw, ShieldAlert, ShieldOff } from "lucide-react";
import { Badge, Button, Card, FieldLabel, Input } from "@/components/ui/Primitives";
import { apiFetch, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { MFASettingsItem } from "@/types";

export const MFAManagement: React.FC = () => {
  const [items, setItems] = useState<MFASettingsItem[]>([]);
  const [mfaNote, setMfaNote] = useState("");
  const [username, setUsername] = useState("");
  const [enrollment, setEnrollment] = useState<{
    username: string;
    secret_b32: string;
    otpauth_uri: string;
    backup_codes: string[];
  } | null>(null);
  const [verifyUsername, setVerifyUsername] = useState("");
  const [verifyCode, setVerifyCode] = useState("");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const loadList = useCallback(async () => {
    const res = await apiFetch<{ items: MFASettingsItem[]; mfa_note: string }>("/api/zero-trust/mfa/list");
    setItems(res.items);
    setMfaNote(res.mfa_note);
  }, []);

  useEffect(() => {
    loadList();
  }, [loadList]);

  const handleSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      const res = await apiFetch<typeof enrollment & { note: string }>("/api/zero-trust/mfa/setup", {
        method: "POST",
        body: JSON.stringify({ username: username.trim() }),
      });
      setEnrollment(res);
      setVerifyUsername(username.trim());
      setMsg({ tone: "success", text: `Generated TOTP secret for '${username.trim()}'. Verify a 6-digit code to activate.` });
      await loadList();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "MFA setup failed." });
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      const res = await apiFetch<{ verified: boolean; reason?: string }>("/api/zero-trust/mfa/verify", {
        method: "POST",
        body: JSON.stringify({ username: verifyUsername.trim(), code: verifyCode.trim() }),
      });
      if (res.verified) {
        setMsg({ tone: "success", text: `TOTP verified & MFA enabled for '${verifyUsername.trim()}'.` });
        setVerifyCode("");
      } else {
        setMsg({ tone: "error", text: res.reason || "Invalid TOTP code." });
      }
      await loadList();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Verification error." });
    }
  };

  const handleDisable = async (uname: string) => {
    await apiFetch("/api/zero-trust/mfa/disable", {
      method: "POST",
      body: JSON.stringify({ username: uname }),
    });
    setMsg({ tone: "success", text: `Disabled MFA for '${uname}'.` });
    await loadList();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">MFA Management (Application TOTP)</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            RFC 6238 Time-based One-Time Password enrollment, verification, and backup codes.
          </p>
        </div>
        <Button variant="outline" onClick={loadList}>
          <RefreshCw className="h-4 w-4" /> Refresh
        </Button>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />
        <div>
          <span className="font-semibold">Architecture Note:</span>{" "}
          {mfaNote ||
            "Application-level TOTP is implemented independently inside NEXUS AD MANAGER with Fernet-encrypted secrets. Samba AD DC does not provide built-in MFA."}
        </div>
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Enroll User TOTP */}
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-brand-600" />
            <h2 className="text-base font-semibold text-slate-900">1. Enroll Employee TOTP</h2>
          </div>
          <form onSubmit={handleSetup} className="flex gap-2">
            <Input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter AD username (e.g. smalik)"
              required
            />
            <Button type="submit">Generate Secret</Button>
          </form>

          {enrollment && (
            <div className="mt-5 space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
              <div>
                <div className="font-semibold text-slate-800">Base32 Secret Key (Add to Google / Microsoft Authenticator)</div>
                <div className="mt-1 select-all rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-sm font-bold tracking-wider text-brand-700">
                  {enrollment.secret_b32}
                </div>
              </div>
              <div>
                <div className="font-semibold text-slate-800">Provisioning URI (otpauth://)</div>
                <div className="mt-1 break-all rounded-lg border border-slate-200 bg-white p-2 font-mono text-[11px] text-slate-600">
                  {enrollment.otpauth_uri}
                </div>
              </div>
              <div>
                <div className="font-semibold text-slate-800">One-Time Backup Codes (Hashed at Rest)</div>
                <div className="mt-1.5 grid grid-cols-3 gap-2">
                  {enrollment.backup_codes.map((c) => (
                    <div key={c} className="rounded border border-slate-200 bg-white px-2 py-1 text-center font-mono text-[11px]">
                      {c}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </Card>

        {/* Verify TOTP */}
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            <h2 className="text-base font-semibold text-slate-900">2. Verify 6-Digit TOTP Code</h2>
          </div>
          <form onSubmit={handleVerify} className="space-y-4">
            <div>
              <FieldLabel required>Username</FieldLabel>
              <Input
                value={verifyUsername}
                onChange={(e) => setVerifyUsername(e.target.value)}
                placeholder="e.g. smalik"
                required
              />
            </div>
            <div>
              <FieldLabel required>6-Digit TOTP or Backup Code</FieldLabel>
              <Input
                value={verifyCode}
                onChange={(e) => setVerifyCode(e.target.value)}
                placeholder="123456"
                required
              />
            </div>
            <Button type="submit" variant="secondary">
              Verify &amp; Activate MFA
            </Button>
          </form>
        </Card>
      </div>

      {/* Enrolled Users Table */}
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-900">MFA Enrollment Status</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Username</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Failed Attempts</th>
                <th className="px-4 py-3">Backup Codes</th>
                <th className="px-4 py-3">Last Verified</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                    No users enrolled in TOTP MFA yet.
                  </td>
                </tr>
              ) : (
                items.map((m) => (
                  <tr key={m.username}>
                    <td className="px-4 py-3 font-semibold text-slate-900">@{m.username}</td>
                    <td className="px-4 py-3">
                      {m.is_enabled ? (
                        <Badge tone="success">Active &amp; Verified</Badge>
                      ) : (
                        <Badge tone="warning">Pending Verification</Badge>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {m.failed_attempts > 0 ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-rose-600">
                          <ShieldAlert className="h-3.5 w-3.5" /> {m.failed_attempts}
                        </span>
                      ) : (
                        "0"
                      )}
                    </td>
                    <td className="px-4 py-3">{m.backup_codes_remaining} remaining</td>
                    <td className="px-4 py-3 text-slate-500">{formatDateTime(m.last_verified_at)}</td>
                    <td className="px-4 py-3 text-right">
                      {m.is_enabled && (
                        <Button size="sm" variant="ghost" onClick={() => handleDisable(m.username)}>
                          <ShieldOff className="h-3.5 w-3.5 text-rose-600" /> Disable
                        </Button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
