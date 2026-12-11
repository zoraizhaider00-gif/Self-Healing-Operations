import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Edit3, Play, Plus, Power, PowerOff, RefreshCw, ShieldAlert, Sliders } from "lucide-react";
import { Badge, Button, Card, FieldLabel, Input, Modal, Select } from "@/components/ui/Primitives";
import { apiFetch, ApiError } from "@/lib/api";
import type { AccessEvaluationResult, AccessPolicyItem, RegisteredDeviceItem } from "@/types";

export const AccessPolicies: React.FC = () => {
  const [policies, setPolicies] = useState<AccessPolicyItem[]>([]);
  const [devices, setDevices] = useState<RegisteredDeviceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState({
    name: "",
    description: "",
    resource: "HR_PORTAL",
    department_scope: "All",
    allowed_roles: "HR, IT",
    allowed_groups: "HR-Staff",
    allowed_vlans: "10, 20",
    require_trusted_device: true,
    require_mfa: true,
    require_admin_approval_on_untrusted: true,
    effect: "ALLOW" as "ALLOW" | "DENY",
    priority: 50,
    is_active: true,
  });

  // Live Zero Trust Policy Evaluator State
  const [evalReq, setEvalReq] = useState({
    username: "smalik",
    resource: "HR_PORTAL",
    device_uid: "",
    source_vlan: "20",
    source_ip: "192.168.20.11",
    mfa_verified: true,
    simulate_mfa_failure: false,
  });
  const [evalResult, setEvalResult] = useState<AccessEvaluationResult | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [pRes, dRes] = await Promise.all([
        apiFetch<{ items: AccessPolicyItem[] }>("/api/zero-trust/policies"),
        apiFetch<{ items: RegisteredDeviceItem[] }>("/api/zero-trust/devices"),
      ]);
      setPolicies(pRes.items);
      setDevices(dRes.items);
      if (dRes.items.length > 0 && !evalReq.device_uid) {
        setEvalReq((prev) => ({ ...prev, device_uid: dRes.items[0].device_uid }));
      }
    } finally {
      setLoading(false);
    }
  }, [evalReq.device_uid]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openCreate = () => {
    setEditingId(null);
    setForm({
      name: "",
      description: "",
      resource: "HR_PORTAL",
      department_scope: "All",
      allowed_roles: "HR",
      allowed_groups: "HR-Staff",
      allowed_vlans: "20",
      require_trusted_device: true,
      require_mfa: true,
      require_admin_approval_on_untrusted: true,
      effect: "ALLOW",
      priority: 50,
      is_active: true,
    });
    setShowModal(true);
  };

  const openEdit = (p: AccessPolicyItem) => {
    setEditingId(p.id);
    setForm({
      name: p.name,
      description: p.description,
      resource: p.resource,
      department_scope: p.department_scope,
      allowed_roles: p.allowed_roles.join(", "),
      allowed_groups: p.allowed_groups.join(", "),
      allowed_vlans: p.allowed_vlans.join(", "),
      require_trusted_device: p.require_trusted_device,
      require_mfa: p.require_mfa,
      require_admin_approval_on_untrusted: p.require_admin_approval_on_untrusted,
      effect: p.effect,
      priority: p.priority,
      is_active: p.is_active,
    });
    setShowModal(true);
  };

  const handleSavePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    const payload = {
      name: form.name.trim(),
      description: form.description.trim(),
      resource: form.resource.trim(),
      department_scope: form.department_scope,
      allowed_roles: form.allowed_roles.split(",").map((s) => s.trim()).filter(Boolean),
      allowed_groups: form.allowed_groups.split(",").map((s) => s.trim()).filter(Boolean),
      allowed_vlans: form.allowed_vlans
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => !Number.isNaN(n) && n > 0),
      require_trusted_device: form.require_trusted_device,
      require_mfa: form.require_mfa,
      require_admin_approval_on_untrusted: form.require_admin_approval_on_untrusted,
      effect: form.effect,
      priority: Number(form.priority),
      is_active: form.is_active,
    };
    try {
      if (editingId) {
        await apiFetch(`/api/zero-trust/policies/${editingId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        setMsg({ tone: "success", text: `Updated Zero Trust policy '${payload.name}'.` });
      } else {
        await apiFetch("/api/zero-trust/policies", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setMsg({ tone: "success", text: `Created Zero Trust policy '${payload.name}'.` });
      }
      setShowModal(false);
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to save policy." });
    }
  };

  const toggleActive = async (p: AccessPolicyItem) => {
    await apiFetch(`/api/zero-trust/policies/${p.id}/toggle`, { method: "POST" });
    await loadData();
  };

  const handleEvaluate = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiFetch<AccessEvaluationResult>("/api/zero-trust/access/evaluate", {
      method: "POST",
      body: JSON.stringify({
        username: evalReq.username.trim(),
        resource: evalReq.resource,
        device_uid: evalReq.device_uid || null,
        source_vlan: evalReq.source_vlan ? Number(evalReq.source_vlan) : null,
        source_ip: evalReq.source_ip,
        mfa_verified: evalReq.mfa_verified,
        simulate_mfa_failure: evalReq.simulate_mfa_failure,
      }),
    });
    setEvalResult(res);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Access Policies &amp; Policy Engine</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Configure predefined Zero Trust rules and test real-time backend access decisions.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadData} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Button onClick={openCreate}>
            <Plus className="h-4 w-4" /> New Access Policy
          </Button>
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

      {/* Policy Engine Evaluator */}
      <Card className="p-6">
        <div className="mb-4 flex items-center gap-2">
          <Sliders className="h-4 w-4 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">Live Zero Trust Policy Evaluation Console</h2>
        </div>

        <form onSubmit={handleEvaluate} className="grid grid-cols-1 gap-4 md:grid-cols-6">
          <div>
            <FieldLabel required>Username</FieldLabel>
            <Input
              value={evalReq.username}
              onChange={(e) => setEvalReq({ ...evalReq, username: e.target.value })}
              placeholder="smalik / arahman"
              required
            />
          </div>
          <div>
            <FieldLabel required>Target Resource</FieldLabel>
            <Select
              value={evalReq.resource}
              onChange={(e) => setEvalReq({ ...evalReq, resource: e.target.value })}
            >
              <option value="HR_PORTAL">HR_PORTAL</option>
              <option value="FINANCE_ERP">FINANCE_ERP</option>
              <option value="IT_MGMT_CONSOLE">IT_MGMT_CONSOLE</option>
              <option value="EMPLOYEE_RECORDS">EMPLOYEE_RECORDS</option>
            </Select>
          </div>
          <div>
            <FieldLabel>Device</FieldLabel>
            <Select
              value={evalReq.device_uid}
              onChange={(e) => setEvalReq({ ...evalReq, device_uid: e.target.value })}
            >
              <option value="">Unregistered Device (None)</option>
              {devices.map((d) => (
                <option key={d.device_uid} value={d.device_uid}>
                  {d.device_name} ({d.trust_status})
                </option>
              ))}
            </Select>
          </div>
          <div>
            <FieldLabel>Source VLAN</FieldLabel>
            <Select
              value={evalReq.source_vlan}
              onChange={(e) => setEvalReq({ ...evalReq, source_vlan: e.target.value })}
            >
              <option value="10">VLAN 10 (IT)</option>
              <option value="20">VLAN 20 (HR)</option>
              <option value="30">VLAN 30 (Finance)</option>
              <option value="99">VLAN 99 (Mgmt)</option>
            </Select>
          </div>
          <div className="flex flex-col justify-end gap-2 pb-1">
            <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={evalReq.mfa_verified}
                onChange={(e) => setEvalReq({ ...evalReq, mfa_verified: e.target.checked })}
              />
              MFA Verified
            </label>
            <label className="flex items-center gap-1.5 text-xs font-medium text-rose-700">
              <input
                type="checkbox"
                checked={evalReq.simulate_mfa_failure}
                onChange={(e) => setEvalReq({ ...evalReq, simulate_mfa_failure: e.target.checked })}
              />
              Simulate MFA Fail
            </label>
          </div>
          <div className="flex items-end">
            <Button type="submit" className="w-full">
              <Play className="h-4 w-4" /> Evaluate
            </Button>
          </div>
        </form>

        {evalResult && (
          <div
            className={`mt-4 rounded-xl border p-4 text-xs ${
              evalResult.decision === "ALLOW"
                ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                : evalResult.decision === "DENY"
                  ? "border-rose-200 bg-rose-50 text-rose-900"
                  : "border-amber-200 bg-amber-50 text-amber-900"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-bold">
                {evalResult.decision === "ALLOW" ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <ShieldAlert className="h-4 w-4" />
                )}
                Decision: {evalResult.decision}
              </div>
              <span className="font-mono text-[11px]">
                {evalResult.request_id} · Policy: {evalResult.policy_name}
              </span>
            </div>
            <p className="mt-1">{evalResult.reason}</p>
          </div>
        )}
      </Card>

      {/* Policies Table */}
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-900">Configured Zero Trust Access Policies</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Priority</th>
                <th className="px-4 py-3">Policy Name</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">Allowed Roles / VLANs</th>
                <th className="px-4 py-3">Requirements</th>
                <th className="px-4 py-3">Effect</th>
                <th className="px-4 py-3">State</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {policies.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-mono font-semibold text-slate-600">#{p.priority}</td>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{p.name}</div>
                    <div className="text-slate-500">{p.description}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-800">{p.resource}</td>
                  <td className="px-4 py-3">
                    <div>Roles: {p.allowed_roles.join(", ") || "All"}</div>
                    <div className="text-slate-400">VLANs: {p.allowed_vlans.join(", ") || "Any"}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {p.require_trusted_device && <Badge tone="indigo">Trusted Device</Badge>}
                      {p.require_mfa && <Badge tone="info">TOTP MFA</Badge>}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={p.effect === "ALLOW" ? "success" : "danger"}>{p.effect}</Badge>
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={p.is_active ? "success" : "neutral"}>{p.is_active ? "Active" : "Disabled"}</Badge>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-1">
                      <Button size="sm" variant="ghost" onClick={() => openEdit(p)}>
                        <Edit3 className="h-3.5 w-3.5" />
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => toggleActive(p)}>
                        {p.is_active ? (
                          <PowerOff className="h-3.5 w-3.5 text-rose-600" />
                        ) : (
                          <Power className="h-3.5 w-3.5 text-emerald-600" />
                        )}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Policy Modal */}
      <Modal
        open={showModal}
        onClose={() => setShowModal(false)}
        title={editingId ? "Edit Zero Trust Policy" : "Create Zero Trust Policy"}
        subtitle="Uses safe predefined attributes (no executable code expressions)."
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handleSavePolicy} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <FieldLabel required>Policy Name</FieldLabel>
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          </div>
          <div>
            <FieldLabel required>Resource Identifier</FieldLabel>
            <Input value={form.resource} onChange={(e) => setForm({ ...form, resource: e.target.value })} required />
          </div>
          <div>
            <FieldLabel>Department Scope</FieldLabel>
            <Select
              value={form.department_scope}
              onChange={(e) => setForm({ ...form, department_scope: e.target.value })}
            >
              <option value="All">All</option>
              <option value="IT">IT</option>
              <option value="HR">HR</option>
              <option value="Finance">Finance</option>
              <option value="Management">Management</option>
            </Select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <FieldLabel>Effect</FieldLabel>
              <Select
                value={form.effect}
                onChange={(e) => setForm({ ...form, effect: e.target.value as "ALLOW" | "DENY" })}
              >
                <option value="ALLOW">ALLOW</option>
                <option value="DENY">DENY</option>
              </Select>
            </div>
            <div>
              <FieldLabel>Priority</FieldLabel>
              <Input
                type="number"
                min={1}
                max={1000}
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}
              />
            </div>
          </div>
          <div>
            <FieldLabel>Allowed Roles / Departments (comma-separated)</FieldLabel>
            <Input value={form.allowed_roles} onChange={(e) => setForm({ ...form, allowed_roles: e.target.value })} />
          </div>
          <div>
            <FieldLabel>Allowed AD Groups (comma-separated)</FieldLabel>
            <Input value={form.allowed_groups} onChange={(e) => setForm({ ...form, allowed_groups: e.target.value })} />
          </div>
          <div>
            <FieldLabel>Allowed VLAN IDs (comma-separated)</FieldLabel>
            <Input value={form.allowed_vlans} onChange={(e) => setForm({ ...form, allowed_vlans: e.target.value })} />
          </div>
          <div>
            <FieldLabel>Description</FieldLabel>
            <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>
          <div className="flex flex-wrap gap-5 sm:col-span-2">
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={form.require_trusted_device}
                onChange={(e) => setForm({ ...form, require_trusted_device: e.target.checked })}
              />
              Require Trusted Device
            </label>
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={form.require_mfa}
                onChange={(e) => setForm({ ...form, require_mfa: e.target.checked })}
              />
              Require TOTP MFA
            </label>
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
              Policy Active
            </label>
          </div>
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={() => setShowModal(false)}>
              Cancel
            </Button>
            <Button type="submit">Save Policy</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
