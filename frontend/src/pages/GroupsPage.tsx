import React, { useCallback, useEffect, useState } from "react";
import { Plus, RefreshCw, Shield, Trash2, UserMinus, UserPlus } from "lucide-react";
import { AdOfflineBanner } from "@/components/ui/AdOfflineBanner";
import { Badge, Button, Card, FieldLabel, Input, Modal, Select, SlideOver } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import type { ADUser, DepartmentItem, SecurityGroup } from "@/types";

export const GroupsPage: React.FC = () => {
  const { directoryMode } = useAuth();
  const [groups, setGroups] = useState<SecurityGroup[]>([]);
  const [users, setUsers] = useState<ADUser[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [adError, setAdError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    name: "",
    description: "",
    scope: "Global",
    group_type: "Security",
    ou_dn: "",
  });

  const [activeGroup, setActiveGroup] = useState<SecurityGroup | null>(null);
  const [selectedMemberToAdd, setSelectedMemberToAdd] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setAdError(null);
    try {
      const [gRes, uRes, dRes] = await Promise.all([
        apiFetch<{ items: SecurityGroup[] }>("/api/groups"),
        apiFetch<{ items: ADUser[] }>("/api/users"),
        apiFetch<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      setGroups(gRes.items);
      setUsers(uRes.items);
      setDepartments(dRes.items);
    } catch (err) {
      setAdError(err instanceof ApiError ? err.message : "Failed to load security groups.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const inspectGroup = async (groupName: string) => {
    try {
      const res = await apiFetch<{ group: SecurityGroup }>(`/api/groups/${encodeURIComponent(groupName)}`);
      setActiveGroup(res.group);
      setSelectedMemberToAdd("");
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to load group details." });
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/api/groups", {
        method: "POST",
        body: JSON.stringify({
          ...createForm,
          ou_dn: createForm.ou_dn || undefined,
        }),
      });
      setShowCreate(false);
      setCreateForm({ name: "", description: "", scope: "Global", group_type: "Security", ou_dn: "" });
      setMsg({ tone: "success", text: `Security group '${createForm.name}' created.` });
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to create group." });
    }
  };

  const handleAddMember = async () => {
    if (!activeGroup || !selectedMemberToAdd) return;
    setMsg(null);
    try {
      const res = await apiFetch<{ group: SecurityGroup }>(
        `/api/groups/${encodeURIComponent(activeGroup.name)}/members`,
        {
          method: "POST",
          body: JSON.stringify({ username: selectedMemberToAdd }),
        }
      );
      setActiveGroup(res.group);
      setSelectedMemberToAdd("");
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to add member." });
    }
  };

  const handleRemoveMember = async (username: string) => {
    if (!activeGroup) return;
    setMsg(null);
    try {
      const res = await apiFetch<{ group: SecurityGroup }>(
        `/api/groups/${encodeURIComponent(activeGroup.name)}/members/${encodeURIComponent(username)}`,
        { method: "DELETE" }
      );
      setActiveGroup(res.group);
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to remove member." });
    }
  };

  const handleDeleteGroup = async (name: string) => {
    setMsg(null);
    try {
      await apiFetch(`/api/groups/${encodeURIComponent(name)}`, { method: "DELETE" });
      if (activeGroup?.name === name) setActiveGroup(null);
      setMsg({ tone: "success", text: `Group '${name}' deleted.` });
      await loadData();
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to delete group." });
    }
  };

  const availableUsersToAdd = users.filter(
    (u) => !(activeGroup?.members || []).some((m) => m.username.toLowerCase() === u.username.toLowerCase())
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Groups &amp; Permissions</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Manage Active Directory security groups, scopes, and employee group memberships.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadData} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button onClick={() => setShowCreate(true)} disabled={Boolean(adError)}>
            <Plus className="h-4 w-4" />
            Create Security Group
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

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Group Name</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Scope</th>
                <th className="px-4 py-3">Members</th>
                <th className="px-4 py-3">Description</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {groups.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                    {loading ? "Loading security groups..." : "No groups found."}
                  </td>
                </tr>
              ) : (
                groups.map((g) => (
                  <tr key={g.dn} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <button
                        onClick={() => inspectGroup(g.name)}
                        className="flex items-center gap-2 font-semibold text-slate-900 hover:text-brand-600"
                      >
                        <Shield className="h-4 w-4 text-brand-600" />
                        {g.name}
                      </button>
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={g.group_type === "Security" ? "indigo" : "neutral"}>{g.group_type}</Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{g.scope}</td>
                    <td className="px-4 py-3">
                      <Badge tone="info">{g.member_count} members</Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{g.description || "—"}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button size="sm" variant="outline" onClick={() => inspectGroup(g.name)}>
                          Manage Members
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => handleDeleteGroup(g.name)}
                          title="Delete Group"
                        >
                          <Trash2 className="h-3.5 w-3.5 text-rose-600" />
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

      {/* Create Group Modal */}
      <Modal
        open={showCreate}
        onClose={() => setShowCreate(false)}
        title="Create Active Directory Group"
        subtitle="Creates a Security or Distribution group in the chosen container."
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <FieldLabel required>Group Name</FieldLabel>
            <Input
              value={createForm.name}
              onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
              placeholder="e.g. Finance-Approvers"
              required
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel>Group Type</FieldLabel>
              <Select
                value={createForm.group_type}
                onChange={(e) => setCreateForm({ ...createForm, group_type: e.target.value })}
              >
                <option value="Security">Security</option>
                <option value="Distribution">Distribution</option>
              </Select>
            </div>
            <div>
              <FieldLabel>Scope</FieldLabel>
              <Select
                value={createForm.scope}
                onChange={(e) => setCreateForm({ ...createForm, scope: e.target.value })}
              >
                <option value="Global">Global</option>
                <option value="DomainLocal">Domain Local</option>
                <option value="Universal">Universal</option>
              </Select>
            </div>
          </div>
          <div>
            <FieldLabel>Target Container / OU (Optional)</FieldLabel>
            <Select
              value={createForm.ou_dn}
              onChange={(e) => setCreateForm({ ...createForm, ou_dn: e.target.value })}
            >
              <option value="">Default Users Container</option>
              {departments.map((d) => (
                <option key={d.ou_dn} value={d.ou_dn}>
                  {d.name} ({d.ou_dn})
                </option>
              ))}
            </Select>
          </div>
          <div>
            <FieldLabel>Description</FieldLabel>
            <Input
              value={createForm.description}
              onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
              placeholder="Role-based permissions description"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit">Create Group</Button>
          </div>
        </form>
      </Modal>

      {/* Group Members SlideOver */}
      <SlideOver
        open={Boolean(activeGroup)}
        onClose={() => setActiveGroup(null)}
        title={activeGroup?.name || "Group"}
        subtitle={activeGroup?.dn}
      >
        {activeGroup && (
          <div className="space-y-6">
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-700">
                  {activeGroup.group_type} · {activeGroup.scope}
                </span>
                <Badge tone="info">{activeGroup.member_count} Members</Badge>
              </div>
              {activeGroup.description && <p className="mt-2 text-slate-600">{activeGroup.description}</p>}
            </div>

            {/* Add Member */}
            <div className="space-y-2">
              <FieldLabel>Add Directory User to Group</FieldLabel>
              <div className="flex gap-2">
                <Select
                  value={selectedMemberToAdd}
                  onChange={(e) => setSelectedMemberToAdd(e.target.value)}
                >
                  <option value="">Select user...</option>
                  {availableUsersToAdd.map((u) => (
                    <option key={u.username} value={u.username}>
                      {u.full_name} (@{u.username}) — {u.department}
                    </option>
                  ))}
                </Select>
                <Button onClick={handleAddMember} disabled={!selectedMemberToAdd}>
                  <UserPlus className="h-4 w-4" /> Add
                </Button>
              </div>
            </div>

            {/* Current Members */}
            <div>
              <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-600">
                Current Members
              </div>
              {!activeGroup.members || activeGroup.members.length === 0 ? (
                <p className="rounded-lg border border-dashed border-slate-200 py-6 text-center text-xs text-slate-400">
                  No members in this group.
                </p>
              ) : (
                <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                  {activeGroup.members.map((m) => (
                    <div key={m.dn} className="flex items-center justify-between px-4 py-2.5 text-sm">
                      <div>
                        <div className="font-medium text-slate-900">{m.full_name}</div>
                        <div className="text-xs text-slate-500">
                          @{m.username} {m.department ? `· ${m.department}` : ""}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleRemoveMember(m.username)}
                        title="Remove from group"
                      >
                        <UserMinus className="h-4 w-4 text-rose-600" />
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </SlideOver>
    </div>
  );
};
