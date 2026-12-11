import React, { useCallback, useEffect, useState } from "react";
import { Building2, Edit3, FolderTree, Plus, RefreshCw, Users } from "lucide-react";
import { AdOfflineBanner } from "@/components/ui/AdOfflineBanner";
import { Badge, Button, Card, FieldLabel, Input, Modal, SlideOver } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import type { ADUser, DepartmentItem } from "@/types";

export const DepartmentsPage: React.FC = () => {
  const { directoryMode } = useAuth();
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [adError, setAdError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    name: "",
    code: "",
    manager: "",
    description: "",
    vlan_id: "",
    subnet: "",
    create_ad_ou: true,
  });

  const [editing, setEditing] = useState<DepartmentItem | null>(null);
  const [selectedDept, setSelectedDept] = useState<DepartmentItem | null>(null);
  const [deptUsers, setDeptUsers] = useState<ADUser[]>([]);

  const loadDepartments = useCallback(async () => {
    setLoading(true);
    setAdError(null);
    try {
      const res = await apiFetch<{ items: DepartmentItem[] }>("/api/departments");
      setDepartments(res.items);
    } catch (err) {
      setAdError(err instanceof ApiError ? err.message : "Failed to load Organizational Units.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDepartments();
  }, [loadDepartments]);

  const openDepartmentUsers = async (dept: DepartmentItem) => {
    setSelectedDept(dept);
    try {
      const res = await apiFetch<{ items: ADUser[] }>(`/api/departments/${encodeURIComponent(dept.name)}/users`);
      setDeptUsers(res.items);
    } catch {
      setDeptUsers([]);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/api/departments", {
        method: "POST",
        body: JSON.stringify({
          name: createForm.name.trim(),
          code: createForm.code.trim(),
          manager: createForm.manager.trim(),
          description: createForm.description.trim(),
          vlan_id: createForm.vlan_id ? Number(createForm.vlan_id) : null,
          subnet: createForm.subnet.trim(),
          create_ad_ou: createForm.create_ad_ou,
        }),
      });
      setShowCreate(false);
      setCreateForm({ name: "", code: "", manager: "", description: "", vlan_id: "", subnet: "", create_ad_ou: true });
      setMsg({ tone: "success", text: `Department & Organizational Unit '${createForm.name}' created.` });
      await loadDepartments();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to create department." });
    }
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setMsg(null);
    try {
      await apiFetch(`/api/departments/${encodeURIComponent(editing.name)}`, {
        method: "PUT",
        body: JSON.stringify({
          code: editing.code,
          manager: editing.manager,
          description: editing.description,
          vlan_id: editing.vlan_id || null,
          subnet: editing.subnet,
        }),
      });
      setEditing(null);
      setMsg({ tone: "success", text: `Department '${editing.name}' metadata updated.` });
      await loadDepartments();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to update department." });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Departments &amp; Organizational Units</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Map enterprise departments to Active Directory Organizational Units and Cisco VLAN segments.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadDepartments} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button onClick={() => setShowCreate(true)} disabled={Boolean(adError)}>
            <Plus className="h-4 w-4" />
            Create Department &amp; OU
          </Button>
        </div>
      </div>

      <AdOfflineBanner mode={directoryMode} error={adError} onRetry={loadDepartments} />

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

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {departments.map((d) => (
          <Card key={d.ou_dn} className="flex flex-col justify-between p-5">
            <div>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                    <Building2 className="h-5 w-5" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-slate-900">{d.name}</h3>
                    <div className="text-xs text-slate-500">Code: {d.code || "—"}</div>
                  </div>
                </div>
                {d.vlan_id && <Badge tone="indigo">VLAN {d.vlan_id}</Badge>}
              </div>

              <p className="mt-3 text-xs text-slate-600">{d.description || "Organizational Unit in Active Directory"}</p>

              <div className="mt-4 space-y-1.5 rounded-lg bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">OU Distinguished Name</span>
                </div>
                <div className="truncate font-mono text-[11px] text-slate-700" title={d.ou_dn}>
                  {d.ou_dn}
                </div>
                <div className="flex items-center justify-between pt-1">
                  <span className="text-slate-500">Manager:</span>
                  <span className="font-medium text-slate-800">{d.manager || "Unassigned"}</span>
                </div>
                {d.subnet && (
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">Subnet:</span>
                    <span className="font-mono text-slate-800">{d.subnet}</span>
                  </div>
                )}
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
              <button
                onClick={() => openDepartmentUsers(d)}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-600 hover:underline"
              >
                <Users className="h-3.5 w-3.5" />
                {d.user_count} {d.user_count === 1 ? "Employee" : "Employees"}
              </button>
              <Button size="sm" variant="outline" onClick={() => setEditing(d)}>
                <Edit3 className="h-3.5 w-3.5" /> Edit
              </Button>
            </div>
          </Card>
        ))}
      </div>

      {/* Create Department & OU Modal */}
      <Modal
        open={showCreate}
        onClose={() => setShowCreate(false)}
        title="Create Department & Active Directory OU"
        subtitle="Creates a corresponding Organizational Unit in the directory."
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel required>Department / OU Name</FieldLabel>
              <Input
                value={createForm.name}
                onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
                placeholder="e.g. Operations"
                required
              />
            </div>
            <div>
              <FieldLabel>Department Code</FieldLabel>
              <Input
                value={createForm.code}
                onChange={(e) => setCreateForm({ ...createForm, code: e.target.value })}
                placeholder="OPS-05"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel>Department Manager</FieldLabel>
              <Input
                value={createForm.manager}
                onChange={(e) => setCreateForm({ ...createForm, manager: e.target.value })}
                placeholder="Manager Name"
              />
            </div>
            <div>
              <FieldLabel>VLAN ID (Optional)</FieldLabel>
              <Input
                type="number"
                value={createForm.vlan_id}
                onChange={(e) => setCreateForm({ ...createForm, vlan_id: e.target.value })}
                placeholder="40"
              />
            </div>
          </div>
          <div>
            <FieldLabel>Subnet (Optional)</FieldLabel>
            <Input
              value={createForm.subnet}
              onChange={(e) => setCreateForm({ ...createForm, subnet: e.target.value })}
              placeholder="192.168.40.0/24"
            />
          </div>
          <div>
            <FieldLabel>Description</FieldLabel>
            <Input
              value={createForm.description}
              onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
            />
          </div>
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={createForm.create_ad_ou}
              onChange={(e) => setCreateForm({ ...createForm, create_ad_ou: e.target.checked })}
            />
            Automatically create Organizational Unit in Active Directory
          </label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit">
              <FolderTree className="h-4 w-4" /> Create Department
            </Button>
          </div>
        </form>
      </Modal>

      {/* Edit Department Metadata */}
      <Modal
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title={`Edit Department: ${editing?.name || ""}`}
      >
        {editing && (
          <form onSubmit={handleEdit} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <FieldLabel>Code</FieldLabel>
                <Input
                  value={editing.code}
                  onChange={(e) => setEditing({ ...editing, code: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>Manager</FieldLabel>
                <Input
                  value={editing.manager}
                  onChange={(e) => setEditing({ ...editing, manager: e.target.value })}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <FieldLabel>VLAN ID</FieldLabel>
                <Input
                  type="number"
                  value={editing.vlan_id || ""}
                  onChange={(e) =>
                    setEditing({ ...editing, vlan_id: e.target.value ? Number(e.target.value) : null })
                  }
                />
              </div>
              <div>
                <FieldLabel>Subnet</FieldLabel>
                <Input
                  value={editing.subnet}
                  onChange={(e) => setEditing({ ...editing, subnet: e.target.value })}
                />
              </div>
            </div>
            <div>
              <FieldLabel>Description</FieldLabel>
              <Input
                value={editing.description}
                onChange={(e) => setEditing({ ...editing, description: e.target.value })}
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setEditing(null)}>
                Cancel
              </Button>
              <Button type="submit">Save Metadata</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Department Users SlideOver */}
      <SlideOver
        open={Boolean(selectedDept)}
        onClose={() => setSelectedDept(null)}
        title={`${selectedDept?.name || ""} Department Users`}
        subtitle={selectedDept?.ou_dn}
      >
        {deptUsers.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-400">No employees assigned to this department.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {deptUsers.map((u) => (
              <div key={u.username} className="flex items-center justify-between py-3">
                <div>
                  <div className="text-sm font-semibold text-slate-900">{u.full_name}</div>
                  <div className="text-xs text-slate-500">
                    @{u.username} · {u.job_title || "Staff"} · {u.email}
                  </div>
                </div>
                <Badge tone={u.status === "Active" ? "success" : u.status === "Locked" ? "danger" : "neutral"}>
                  {u.status}
                </Badge>
              </div>
            ))}
          </div>
        )}
      </SlideOver>
    </div>
  );
};
