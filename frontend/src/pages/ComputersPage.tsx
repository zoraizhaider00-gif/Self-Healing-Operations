import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRightLeft, Monitor, Plus, Power, PowerOff, RefreshCw, Search } from "lucide-react";
import { AdOfflineBanner } from "@/components/ui/AdOfflineBanner";
import { Badge, Button, Card, FieldLabel, Input, Modal, Select } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import type { DepartmentItem, DomainComputer } from "@/types";

export const ComputersPage: React.FC = () => {
  const { directoryMode } = useAuth();
  const [computers, setComputers] = useState<DomainComputer[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [adError, setAdError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [search, setSearch] = useState("");

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: "",
    os_name: "Windows 10 Pro",
    os_version: "10.0 (19045)",
    department: "IT",
  });

  const [movingComp, setMovingComp] = useState<DomainComputer | null>(null);
  const [targetOU, setTargetOU] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setAdError(null);
    try {
      const [cRes, dRes] = await Promise.all([
        apiFetch<{ items: DomainComputer[] }>("/api/computers"),
        apiFetch<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      setComputers(cRes.items);
      setDepartments(dRes.items);
    } catch (err) {
      setAdError(err instanceof ApiError ? err.message : "Failed to load domain computers.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return computers;
    return computers.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.dns_hostname.toLowerCase().includes(q) ||
        c.os_name.toLowerCase().includes(q) ||
        c.department.toLowerCase().includes(q)
    );
  }, [computers, search]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      const dept = departments.find((d) => d.name.toLowerCase() === form.department.toLowerCase());
      await apiFetch("/api/computers", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          ou_dn: dept?.ou_dn || undefined,
        }),
      });
      setShowCreate(false);
      setForm({ name: "", os_name: "Windows 10 Pro", os_version: "10.0 (19045)", department: "IT" });
      setMsg({ tone: "success", text: `Pre-staged domain computer '${form.name.toUpperCase()}'.` });
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to create computer." });
    }
  };

  const toggleStatus = async (c: DomainComputer) => {
    setMsg(null);
    const action = c.enabled ? "disable" : "enable";
    try {
      await apiFetch(`/api/computers/${encodeURIComponent(c.name)}/${action}`, { method: "POST" });
      setMsg({ tone: "success", text: `Computer '${c.name}' ${action}d.` });
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to update computer." });
    }
  };

  const handleMove = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!movingComp || !targetOU) return;
    setMsg(null);
    const matchedDept = departments.find((d) => d.ou_dn === targetOU);
    try {
      await apiFetch(`/api/computers/${encodeURIComponent(movingComp.name)}/move`, {
        method: "POST",
        body: JSON.stringify({ ou_dn: targetOU, department: matchedDept?.name }),
      });
      setMovingComp(null);
      setMsg({ tone: "success", text: `Moved '${movingComp.name}' to ${targetOU}.` });
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to move computer." });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Domain Computers</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Inventory, OU assignment, and account control for domain-joined workstations and controllers.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadData} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button onClick={() => setShowCreate(true)} disabled={Boolean(adError)}>
            <Plus className="h-4 w-4" />
            Pre-stage Computer
          </Button>
        </div>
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

      <Card className="p-4">
        <div className="relative max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by hostname, DNS name, OS, or department..."
            className="pl-9"
          />
        </div>
      </Card>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Computer Name</th>
                <th className="px-4 py-3">DNS Hostname</th>
                <th className="px-4 py-3">Operating System</th>
                <th className="px-4 py-3">OU / Department</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                    {loading ? "Loading domain computers..." : "No computer objects found."}
                  </td>
                </tr>
              ) : (
                filtered.map((c) => (
                  <tr key={c.dn} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2 font-semibold text-slate-900">
                        <Monitor className="h-4 w-4 text-slate-500" />
                        {c.name}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{c.dns_hostname || "—"}</td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {c.os_name} {c.os_version ? <span className="text-slate-400">({c.os_version})</span> : null}
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone="indigo">{c.department || "Computers"}</Badge>
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={c.enabled ? "success" : "neutral"}>{c.enabled ? "Enabled" : "Disabled"}</Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setMovingComp(c);
                            setTargetOU(departments[0]?.ou_dn || c.ou_dn);
                          }}
                          title="Move to Organizational Unit"
                        >
                          <ArrowRightLeft className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => toggleStatus(c)}
                          title={c.enabled ? "Disable Computer" : "Enable Computer"}
                        >
                          {c.enabled ? (
                            <PowerOff className="h-3.5 w-3.5 text-rose-600" />
                          ) : (
                            <Power className="h-3.5 w-3.5 text-emerald-600" />
                          )}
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

      {/* Pre-stage Computer Modal */}
      <Modal
        open={showCreate}
        onClose={() => setShowCreate(false)}
        title="Pre-stage Domain Computer Account"
        subtitle="Registers a workstation trust account (NetBIOS max 15 chars)."
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <FieldLabel required>Computer Hostname (NetBIOS)</FieldLabel>
            <Input
              value={form.name}
              maxLength={15}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. HR-WS02"
              required
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel>Operating System</FieldLabel>
              <Input
                value={form.os_name}
                onChange={(e) => setForm({ ...form, os_name: e.target.value })}
              />
            </div>
            <div>
              <FieldLabel>OS Version</FieldLabel>
              <Input
                value={form.os_version}
                onChange={(e) => setForm({ ...form, os_version: e.target.value })}
              />
            </div>
          </div>
          <div>
            <FieldLabel>Department OU</FieldLabel>
            <Select
              value={form.department}
              onChange={(e) => setForm({ ...form, department: e.target.value })}
            >
              {departments.map((d) => (
                <option key={d.name} value={d.name}>
                  {d.name} ({d.ou_dn})
                </option>
              ))}
            </Select>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit">Create Computer Account</Button>
          </div>
        </form>
      </Modal>

      {/* Move OU Modal */}
      <Modal
        open={Boolean(movingComp)}
        onClose={() => setMovingComp(null)}
        title={`Move Computer: ${movingComp?.name || ""}`}
      >
        <form onSubmit={handleMove} className="space-y-4">
          <div>
            <FieldLabel required>Destination Organizational Unit</FieldLabel>
            <Select value={targetOU} onChange={(e) => setTargetOU(e.target.value)}>
              {departments.map((d) => (
                <option key={d.ou_dn} value={d.ou_dn}>
                  {d.name} ({d.ou_dn})
                </option>
              ))}
            </Select>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setMovingComp(null)}>
              Cancel
            </Button>
            <Button type="submit">Move Computer</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
