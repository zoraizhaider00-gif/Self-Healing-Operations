import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, History, Info, Laptop, Plus, RefreshCw, ShieldCheck, ShieldOff, XCircle } from "lucide-react";
import { Badge, Button, Card, FieldLabel, Input, Modal, Select, SlideOver } from "@/components/ui/Primitives";
import { apiFetch, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { RegisteredDeviceItem } from "@/types";

interface DeviceHistoryEntry {
  id: number;
  username: string;
  resource: string;
  decision: string;
  source_ip: string;
  source_vlan?: number | null;
  details: string;
  created_at: string;
}

export const TrustedDevices: React.FC = () => {
  const [devices, setDevices] = useState<RegisteredDeviceItem[]>([]);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const [showRegister, setShowRegister] = useState(false);
  const [form, setForm] = useState({
    device_name: "",
    owner_username: "",
    department: "IT",
    operating_system: "Windows 10 Pro",
    os_version: "22H2",
    notes: "",
    auto_trust: false,
  });
  const [issuedCred, setIssuedCred] = useState<{
    device_uid: string;
    key_id: string;
    signed_signature: string;
    enrollment_secret: string;
  } | null>(null);

  const [historyDevice, setHistoryDevice] = useState<RegisteredDeviceItem | null>(null);
  const [historyRows, setHistoryRows] = useState<DeviceHistoryEntry[]>([]);

  const loadDevices = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ items: RegisteredDeviceItem[]; prototype_notice: string }>("/api/zero-trust/devices");
      setDevices(res.items);
      setNotice(res.prototype_notice);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDevices();
  }, [loadDevices]);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      const res = await apiFetch<{
        device: RegisteredDeviceItem;
        credential: { device_uid: string; key_id: string; signed_signature: string; enrollment_secret: string };
      }>("/api/zero-trust/devices/register", {
        method: "POST",
        body: JSON.stringify(form),
      });
      setIssuedCred(res.credential);
      setShowRegister(false);
      setForm({ device_name: "", owner_username: "", department: "IT", operating_system: "Windows 10 Pro", os_version: "22H2", notes: "", auto_trust: false });
      setMsg({ tone: "success", text: `Registered device '${res.device.device_name}' (${res.device.device_uid}).` });
      await loadDevices();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Registration failed." });
    }
  };

  const handleAction = async (device: RegisteredDeviceItem, action: "approve" | "revoke") => {
    setMsg(null);
    await apiFetch(`/api/zero-trust/devices/${device.id}/${action}`, { method: "POST" });
    setMsg({
      tone: "success",
      text: action === "approve" ? `Approved & trusted '${device.device_name}'.` : `Revoked trust for '${device.device_name}'.`,
    });
    await loadDevices();
  };

  const handleToggleTrust = async (device: RegisteredDeviceItem) => {
    const nextTrust = device.trust_status !== "trusted";
    await apiFetch(`/api/zero-trust/devices/${device.id}/trust`, {
      method: "POST",
      body: JSON.stringify({ trusted: nextTrust }),
    });
    await loadDevices();
  };

  const openHistory = async (device: RegisteredDeviceItem) => {
    setHistoryDevice(device);
    const res = await apiFetch<{ items: DeviceHistoryEntry[] }>(`/api/zero-trust/devices/${device.id}/history`);
    setHistoryRows(res.items);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Trusted Devices &amp; Enrollment</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Manage device registration, approval, signed enrollment credentials, and trust revocation.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadDevices} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Button onClick={() => setShowRegister(true)}>
            <Plus className="h-4 w-4" /> Register Device
          </Button>
        </div>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/90 px-4 py-3 text-xs text-amber-900">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
        <div>
          <span className="font-semibold">Prototype Security Boundary:</span>{" "}
          {notice ||
            "Application-level device enrollment and HMAC-signed credentials demonstrate device identity in a university lab and do not equal TPM hardware attestation or MDM compliance."}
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

      {issuedCred && (
        <Card className="border-brand-200 bg-brand-50/50 p-5 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-900">
              Signed Device Credential Issued (Shown Once — {issuedCred.device_uid})
            </span>
            <Button size="sm" variant="ghost" onClick={() => setIssuedCred(null)}>
              Dismiss
            </Button>
          </div>
          <div className="mt-2 grid grid-cols-1 gap-2 font-mono text-[11px] text-slate-700 sm:grid-cols-2">
            <div>Key ID: {issuedCred.key_id}</div>
            <div className="truncate">Signature: {issuedCred.signed_signature}</div>
            <div className="sm:col-span-2">Enrollment Secret: {issuedCred.enrollment_secret}</div>
          </div>
        </Card>
      )}

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Device Name / UID</th>
                <th className="px-4 py-3">Owner</th>
                <th className="px-4 py-3">Operating System</th>
                <th className="px-4 py-3">Registration</th>
                <th className="px-4 py-3">Trust Status</th>
                <th className="px-4 py-3">Last Seen</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {devices.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                    No devices registered yet. Click &ldquo;Register Device&rdquo; to enroll one.
                  </td>
                </tr>
              ) : (
                devices.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2 font-semibold text-slate-900">
                        <Laptop className="h-4 w-4 text-slate-500" />
                        {d.device_name}
                      </div>
                      <div className="font-mono text-[11px] text-slate-500">{d.device_uid}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-800">@{d.owner_username}</div>
                      <div className="text-slate-400">{d.department || "—"}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {d.operating_system} {d.os_version && `(${d.os_version})`}
                    </td>
                    <td className="px-4 py-3">
                      <Badge
                        tone={
                          d.registration_status === "approved"
                            ? "success"
                            : d.registration_status === "revoked"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {d.registration_status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3">
                      <Badge
                        tone={
                          d.trust_status === "trusted"
                            ? "success"
                            : d.trust_status === "revoked"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {d.trust_status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-slate-500">{formatDateTime(d.last_seen_at)}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        {d.registration_status !== "approved" && (
                          <Button size="sm" variant="outline" onClick={() => handleAction(d, "approve")}>
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Approve
                          </Button>
                        )}
                        {d.trust_status !== "revoked" && (
                          <Button size="sm" variant="ghost" onClick={() => handleToggleTrust(d)} title="Toggle Trust">
                            {d.trust_status === "trusted" ? (
                              <ShieldOff className="h-3.5 w-3.5 text-amber-600" />
                            ) : (
                              <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                            )}
                          </Button>
                        )}
                        {d.trust_status !== "revoked" && (
                          <Button size="sm" variant="ghost" onClick={() => handleAction(d, "revoke")} title="Revoke Trust">
                            <XCircle className="h-3.5 w-3.5 text-rose-600" />
                          </Button>
                        )}
                        <Button size="sm" variant="ghost" onClick={() => openHistory(d)} title="Access History">
                          <History className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Register Device Modal */}
      <Modal
        open={showRegister}
        onClose={() => setShowRegister(false)}
        title="Register Enterprise Device"
        subtitle="Issues a signed HMAC-SHA256 enrollment credential."
      >
        <form onSubmit={handleRegister} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel required>Device Name</FieldLabel>
              <Input
                value={form.device_name}
                onChange={(e) => setForm({ ...form, device_name: e.target.value })}
                placeholder="e.g. HR-LAPTOP-01"
                required
              />
            </div>
            <div>
              <FieldLabel required>Owner Username</FieldLabel>
              <Input
                value={form.owner_username}
                onChange={(e) => setForm({ ...form, owner_username: e.target.value })}
                placeholder="e.g. smalik"
                required
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel>Department</FieldLabel>
              <Select value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })}>
                <option value="IT">IT</option>
                <option value="HR">HR</option>
                <option value="Finance">Finance</option>
                <option value="Management">Management</option>
              </Select>
            </div>
            <div>
              <FieldLabel>Operating System</FieldLabel>
              <Input
                value={form.operating_system}
                onChange={(e) => setForm({ ...form, operating_system: e.target.value })}
              />
            </div>
          </div>
          <div>
            <FieldLabel>OS Version</FieldLabel>
            <Input value={form.os_version} onChange={(e) => setForm({ ...form, os_version: e.target.value })} />
          </div>
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={form.auto_trust}
              onChange={(e) => setForm({ ...form, auto_trust: e.target.checked })}
            />
            Approve &amp; mark device as Trusted immediately
          </label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowRegister(false)}>
              Cancel
            </Button>
            <Button type="submit">Register Device</Button>
          </div>
        </form>
      </Modal>

      {/* Device Access History SlideOver */}
      <SlideOver
        open={Boolean(historyDevice)}
        onClose={() => setHistoryDevice(null)}
        title={`Device History: ${historyDevice?.device_name || ""}`}
        subtitle={historyDevice?.device_uid}
      >
        {historyRows.length === 0 ? (
          <p className="py-10 text-center text-xs text-slate-400">No access requests recorded for this device.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {historyRows.map((h) => (
              <div key={h.id} className="py-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">
                    @{h.username} → {h.resource}
                  </span>
                  <Badge tone={h.decision === "ALLOW" ? "success" : h.decision === "DENY" ? "danger" : "warning"}>
                    {h.decision}
                  </Badge>
                </div>
                <p className="mt-1 text-slate-600">{h.details}</p>
                <div className="mt-1 text-slate-400">
                  {formatDateTime(h.created_at)} · IP {h.source_ip}
                  {h.source_vlan ? ` · VLAN ${h.source_vlan}` : ""}
                </div>
              </div>
            ))}
          </div>
        )}
      </SlideOver>
    </div>
  );
};
