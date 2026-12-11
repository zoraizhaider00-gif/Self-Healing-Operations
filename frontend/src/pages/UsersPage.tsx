import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  type SortingState,
  useReactTable,
} from "@tanstack/react-table";
import {
  ArrowUpDown,
  Edit3,
  KeyRound,
  LockOpen,
  Power,
  PowerOff,
  RefreshCw,
  Search,
  Shield,
  UserPlus,
} from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { AdOfflineBanner } from "@/components/ui/AdOfflineBanner";
import { Badge, Button, Card, FieldLabel, Input, Modal, Select, SlideOver } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { ADUser, DepartmentItem } from "@/types";

const columnHelper = createColumnHelper<ADUser>();

export const UsersPage: React.FC = () => {
  const { directoryMode } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();

  const [users, setUsers] = useState<ADUser[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [adError, setAdError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const [search, setSearch] = useState(searchParams.get("q") || "");
  const [deptFilter, setDeptFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sorting, setSorting] = useState<SortingState>([]);

  const [selectedUser, setSelectedUser] = useState<ADUser | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(searchParams.get("new") === "1");
  const [editingUser, setEditingUser] = useState<ADUser | null>(null);
  const [resetPwdUser, setResetPwdUser] = useState<ADUser | null>(null);

  // Create form state
  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    full_name: "",
    employee_id: "",
    username: "",
    email: "",
    department: "IT",
    job_title: "",
    ou_dn: "",
    password: "",
    enabled: true,
    must_change_password: false,
  });

  // Reset password state
  const [newPassword, setNewPassword] = useState("");
  const [mustChangePwd, setMustChangePwd] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setAdError(null);
    try {
      const [usersRes, deptsRes] = await Promise.all([
        apiFetch<{ items: ADUser[] }>("/api/users"),
        apiFetch<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      setUsers(usersRes.items);
      setDepartments(deptsRes.items);
    } catch (err) {
      setAdError(err instanceof ApiError ? err.message : "Failed to load Active Directory users.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const q = searchParams.get("q");
    if (q) setSearch(q);
    if (searchParams.get("new") === "1") {
      setShowCreateModal(true);
      searchParams.delete("new");
      setSearchParams(searchParams, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  const filteredUsers = useMemo(() => {
    return users.filter((u) => {
      const q = search.trim().toLowerCase();
      const matchesQ =
        !q ||
        u.full_name.toLowerCase().includes(q) ||
        u.username.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        u.employee_id.toLowerCase().includes(q) ||
        u.department.toLowerCase().includes(q);
      const matchesDept = deptFilter === "all" || u.department.toLowerCase() === deptFilter.toLowerCase();
      const matchesStatus = statusFilter === "all" || u.status.toLowerCase() === statusFilter.toLowerCase();
      return matchesQ && matchesDept && matchesStatus;
    });
  }, [users, search, deptFilter, statusFilter]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionMsg(null);
    try {
      const matchedDept = departments.find((d) => d.name.toLowerCase() === form.department.toLowerCase());
      const payload = {
        ...form,
        full_name: form.full_name.trim() || `${form.first_name.trim()} ${form.last_name.trim()}`,
        ou_dn: form.ou_dn || matchedDept?.ou_dn || undefined,
      };
      const res = await apiFetch<{ user: ADUser }>("/api/users", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setShowCreateModal(false);
      setForm({
        first_name: "",
        last_name: "",
        full_name: "",
        employee_id: "",
        username: "",
        email: "",
        department: departments[0]?.name || "IT",
        job_title: "",
        ou_dn: "",
        password: "",
        enabled: true,
        must_change_password: false,
      });
      setActionMsg({ tone: "success", text: `Created user '${res.user.username}' in directory.` });
      await loadData();
    } catch (err) {
      setActionMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to create user." });
    }
  };

  const handleUpdateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingUser) return;
    setActionMsg(null);
    try {
      const matchedDept = departments.find((d) => d.name.toLowerCase() === editingUser.department.toLowerCase());
      const res = await apiFetch<{ user: ADUser }>(`/api/users/${encodeURIComponent(editingUser.username)}`, {
        method: "PUT",
        body: JSON.stringify({
          first_name: editingUser.first_name,
          last_name: editingUser.last_name,
          full_name: editingUser.full_name,
          employee_id: editingUser.employee_id,
          email: editingUser.email,
          department: editingUser.department,
          job_title: editingUser.job_title,
          ou_dn: matchedDept?.ou_dn || editingUser.ou_dn,
        }),
      });
      setEditingUser(null);
      if (selectedUser?.username === res.user.username) setSelectedUser(res.user);
      setActionMsg({ tone: "success", text: `Updated profile for '${res.user.username}'.` });
      await loadData();
    } catch (err) {
      setActionMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Failed to update user." });
    }
  };

  const handleStatusAction = async (username: string, action: "enable" | "disable" | "unlock") => {
    setActionMsg(null);
    try {
      const res = await apiFetch<{ user: ADUser }>(`/api/users/${encodeURIComponent(username)}/${action}`, {
        method: "POST",
      });
      if (selectedUser?.username === username) setSelectedUser(res.user);
      setActionMsg({ tone: "success", text: `Account '${username}' ${action}d successfully.` });
      await loadData();
    } catch (err) {
      setActionMsg({ tone: "error", text: err instanceof ApiError ? err.message : `Failed to ${action} user.` });
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetPwdUser) return;
    setActionMsg(null);
    try {
      await apiFetch(`/api/users/${encodeURIComponent(resetPwdUser.username)}/reset-password`, {
        method: "POST",
        body: JSON.stringify({ new_password: newPassword, must_change_password: mustChangePwd }),
      });
      setActionMsg({ tone: "success", text: `Password reset for '${resetPwdUser.username}'.` });
      setResetPwdUser(null);
      setNewPassword("");
      setMustChangePwd(false);
      await loadData();
    } catch (err) {
      setActionMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Password reset failed." });
    }
  };

  const columns = useMemo(
    () => [
      columnHelper.accessor("full_name", {
        header: "Employee",
        cell: (info) => {
          const u = info.row.original;
          return (
            <button onClick={() => setSelectedUser(u)} className="text-left hover:underline">
              <div className="font-semibold text-slate-900">{u.full_name}</div>
              <div className="text-xs text-slate-500">
                @{u.username} {u.employee_id ? `· ${u.employee_id}` : ""}
              </div>
            </button>
          );
        },
      }),
      columnHelper.accessor("email", {
        header: "Email",
        cell: (info) => <span className="text-xs text-slate-600">{info.getValue()}</span>,
      }),
      columnHelper.accessor("department", {
        header: "Department",
        cell: (info) => <Badge tone="indigo">{info.getValue() || "Unassigned"}</Badge>,
      }),
      columnHelper.accessor("job_title", {
        header: "Job Title",
        cell: (info) => <span className="text-xs text-slate-600">{info.getValue() || "—"}</span>,
      }),
      columnHelper.accessor("status", {
        header: "Status",
        cell: (info) => {
          const st = info.getValue();
          return (
            <Badge tone={st === "Active" ? "success" : st === "Locked" ? "danger" : "neutral"}>{st}</Badge>
          );
        },
      }),
      columnHelper.display({
        id: "actions",
        header: "Actions",
        cell: (info) => {
          const u = info.row.original;
          return (
            <div className="flex items-center gap-1">
              <Button size="sm" variant="ghost" onClick={() => setSelectedUser(u)} title="View Profile">
                View
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setEditingUser(u)} title="Edit User">
                <Edit3 className="h-3.5 w-3.5" />
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setResetPwdUser(u)} title="Reset Password">
                <KeyRound className="h-3.5 w-3.5" />
              </Button>
              {u.locked ? (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => handleStatusAction(u.username, "unlock")}
                  title="Unlock Account"
                >
                  <LockOpen className="h-3.5 w-3.5 text-amber-600" />
                </Button>
              ) : u.enabled ? (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => handleStatusAction(u.username, "disable")}
                  title="Disable Account"
                >
                  <PowerOff className="h-3.5 w-3.5 text-rose-600" />
                </Button>
              ) : (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => handleStatusAction(u.username, "enable")}
                  title="Enable Account"
                >
                  <Power className="h-3.5 w-3.5 text-emerald-600" />
                </Button>
              )}
            </div>
          );
        },
      }),
    ],
    []
  );

  const table = useReactTable({
    data: filteredUsers,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">User Management</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Provision, modify, enable/disable, unlock, and manage employee directory accounts.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" onClick={loadData} disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button onClick={() => setShowCreateModal(true)} disabled={Boolean(adError)}>
            <UserPlus className="h-4 w-4" />
            Create User
          </Button>
        </div>
      </div>

      <AdOfflineBanner mode={directoryMode} error={adError} onRetry={loadData} />

      {actionMsg && (
        <div
          className={`rounded-xl border px-4 py-3 text-sm ${
            actionMsg.tone === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          {actionMsg.text}
        </div>
      )}

      {/* Filter Bar */}
      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="relative md:col-span-6">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by full name, username, employee ID, or email..."
              className="pl-9"
            />
          </div>
          <div className="md:col-span-3">
            <Select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)}>
              <option value="all">All Departments</option>
              {departments.map((d) => (
                <option key={d.name} value={d.name}>
                  {d.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="md:col-span-3">
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All Statuses</option>
              <option value="Active">Active</option>
              <option value="Disabled">Disabled</option>
              <option value="Locked">Locked</option>
            </Select>
          </div>
        </div>
      </Card>

      {/* Users Table */}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50/90 text-xs font-semibold uppercase tracking-wide text-slate-500">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((header) => (
                    <th key={header.id} className="px-4 py-3">
                      {header.isPlaceholder ? null : (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className="inline-flex items-center gap-1 hover:text-slate-800"
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          {header.column.getCanSort() && <ArrowUpDown className="h-3 w-3 opacity-50" />}
                        </button>
                      )}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-slate-100">
              {table.getRowModel().rows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                    {loading ? "Querying directory..." : "No matching users found."}
                  </td>
                </tr>
              ) : (
                table.getRowModel().rows.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50/70">
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-4 py-3">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* User Profile Slide-Over */}
      <SlideOver
        open={Boolean(selectedUser)}
        onClose={() => setSelectedUser(null)}
        title={selectedUser?.full_name || "User Profile"}
        subtitle={selectedUser?.upn || selectedUser?.username}
      >
        {selectedUser && (
          <div className="space-y-6">
            <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div>
                <div className="text-xs font-semibold uppercase text-slate-500">Account State</div>
                <div className="mt-1 flex items-center gap-2">
                  <Badge
                    tone={
                      selectedUser.status === "Active"
                        ? "success"
                        : selectedUser.status === "Locked"
                          ? "danger"
                          : "neutral"
                    }
                  >
                    {selectedUser.status}
                  </Badge>
                  {selectedUser.must_change_password && <Badge tone="warning">Must Change Password</Badge>}
                </div>
              </div>
              <div className="flex gap-2">
                {selectedUser.locked && (
                  <Button size="sm" variant="outline" onClick={() => handleStatusAction(selectedUser.username, "unlock")}>
                    <LockOpen className="h-3.5 w-3.5" /> Unlock
                  </Button>
                )}
                <Button
                  size="sm"
                  variant={selectedUser.enabled ? "danger" : "primary"}
                  onClick={() =>
                    handleStatusAction(selectedUser.username, selectedUser.enabled ? "disable" : "enable")
                  }
                >
                  {selectedUser.enabled ? "Disable" : "Enable"}
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <div className="text-xs text-slate-500">Username (sAMAccountName)</div>
                <div className="font-mono font-medium text-slate-900">{selectedUser.username}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Employee ID</div>
                <div className="font-medium text-slate-900">{selectedUser.employee_id || "—"}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Department</div>
                <div className="font-medium text-slate-900">{selectedUser.department || "—"}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Job Title</div>
                <div className="font-medium text-slate-900">{selectedUser.job_title || "—"}</div>
              </div>
              <div className="col-span-2">
                <div className="text-xs text-slate-500">Email</div>
                <div className="font-medium text-slate-900">{selectedUser.email}</div>
              </div>
              <div className="col-span-2">
                <div className="text-xs text-slate-500">Distinguished Name (DN)</div>
                <div className="mt-0.5 break-all rounded-lg bg-slate-100 p-2 font-mono text-xs text-slate-700">
                  {selectedUser.dn}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Created</div>
                <div className="text-xs text-slate-700">{formatDateTime(selectedUser.created_at)}</div>
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-600">
                <Shield className="h-3.5 w-3.5" /> Group Memberships ({selectedUser.groups.length})
              </div>
              {selectedUser.groups.length === 0 ? (
                <p className="rounded-lg border border-dashed border-slate-200 p-3 text-xs text-slate-400">
                  Not a member of any custom security groups.
                </p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {selectedUser.groups.map((g) => (
                    <Badge key={g} tone="info">
                      {g}
                    </Badge>
                  ))}
                </div>
              )}
            </div>

            <div className="flex gap-2 border-t border-slate-100 pt-4">
              <Button variant="outline" onClick={() => setEditingUser(selectedUser)}>
                <Edit3 className="h-4 w-4" /> Edit Attributes
              </Button>
              <Button variant="outline" onClick={() => setResetPwdUser(selectedUser)}>
                <KeyRound className="h-4 w-4" /> Reset Password
              </Button>
            </div>
          </div>
        )}
      </SlideOver>

      {/* Create User Modal */}
      <Modal
        open={showCreateModal}
        onClose={() => setShowCreateModal(false)}
        title="Provision Employee Directory Account"
        subtitle="Creates a user object in the configured Organizational Unit."
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handleCreateUser} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <FieldLabel required>First Name</FieldLabel>
            <Input
              value={form.first_name}
              onChange={(e) => setForm({ ...form, first_name: e.target.value })}
              required
            />
          </div>
          <div>
            <FieldLabel required>Last Name</FieldLabel>
            <Input
              value={form.last_name}
              onChange={(e) => setForm({ ...form, last_name: e.target.value })}
              required
            />
          </div>
          <div>
            <FieldLabel>Full Name (Display Name)</FieldLabel>
            <Input
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              placeholder="Auto-filled from First + Last if empty"
            />
          </div>
          <div>
            <FieldLabel>Employee ID</FieldLabel>
            <Input
              value={form.employee_id}
              onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
              placeholder="EMP-1024"
            />
          </div>
          <div>
            <FieldLabel required>Username (max 20 chars)</FieldLabel>
            <Input
              value={form.username}
              maxLength={20}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              placeholder="jdoe"
              required
            />
          </div>
          <div>
            <FieldLabel required>Corporate Email</FieldLabel>
            <Input
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="jdoe@corp.example.test"
              required
            />
          </div>
          <div>
            <FieldLabel required>Department / OU</FieldLabel>
            <Select
              value={form.department}
              onChange={(e) => setForm({ ...form, department: e.target.value })}
            >
              {departments.length === 0 ? (
                <>
                  <option value="IT">IT</option>
                  <option value="HR">HR</option>
                  <option value="Finance">Finance</option>
                  <option value="Management">Management</option>
                </>
              ) : (
                departments.map((d) => (
                  <option key={d.name} value={d.name}>
                    {d.name} ({d.ou_dn})
                  </option>
                ))
              )}
            </Select>
          </div>
          <div>
            <FieldLabel>Job Title</FieldLabel>
            <Input
              value={form.job_title}
              onChange={(e) => setForm({ ...form, job_title: e.target.value })}
              placeholder="Systems Analyst"
            />
          </div>
          <div className="sm:col-span-2">
            <FieldLabel required>Initial Password</FieldLabel>
            <Input
              type="password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              placeholder="Minimum 8 chars, mixed case, number & symbol"
              required
            />
          </div>
          <div className="flex items-center gap-6 sm:col-span-2">
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
              />
              Enable account immediately
            </label>
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={form.must_change_password}
                onChange={(e) => setForm({ ...form, must_change_password: e.target.checked })}
              />
              User must change password at next logon
            </label>
          </div>
          <div className="flex justify-end gap-2 pt-2 sm:col-span-2">
            <Button type="button" variant="outline" onClick={() => setShowCreateModal(false)}>
              Cancel
            </Button>
            <Button type="submit">Create Directory User</Button>
          </div>
        </form>
      </Modal>

      {/* Edit User Modal */}
      <Modal
        open={Boolean(editingUser)}
        onClose={() => setEditingUser(null)}
        title={`Edit User: ${editingUser?.username || ""}`}
        maxWidth="max-w-xl"
      >
        {editingUser && (
          <form onSubmit={handleUpdateUser} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel required>First Name</FieldLabel>
              <Input
                value={editingUser.first_name}
                onChange={(e) => setEditingUser({ ...editingUser, first_name: e.target.value })}
                required
              />
            </div>
            <div>
              <FieldLabel required>Last Name</FieldLabel>
              <Input
                value={editingUser.last_name}
                onChange={(e) => setEditingUser({ ...editingUser, last_name: e.target.value })}
                required
              />
            </div>
            <div className="sm:col-span-2">
              <FieldLabel required>Full Name</FieldLabel>
              <Input
                value={editingUser.full_name}
                onChange={(e) => setEditingUser({ ...editingUser, full_name: e.target.value })}
                required
              />
            </div>
            <div>
              <FieldLabel>Employee ID</FieldLabel>
              <Input
                value={editingUser.employee_id}
                onChange={(e) => setEditingUser({ ...editingUser, employee_id: e.target.value })}
              />
            </div>
            <div>
              <FieldLabel required>Email</FieldLabel>
              <Input
                type="email"
                value={editingUser.email}
                onChange={(e) => setEditingUser({ ...editingUser, email: e.target.value })}
                required
              />
            </div>
            <div>
              <FieldLabel>Department</FieldLabel>
              <Select
                value={editingUser.department}
                onChange={(e) => setEditingUser({ ...editingUser, department: e.target.value })}
              >
                {departments.map((d) => (
                  <option key={d.name} value={d.name}>
                    {d.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <FieldLabel>Job Title</FieldLabel>
              <Input
                value={editingUser.job_title}
                onChange={(e) => setEditingUser({ ...editingUser, job_title: e.target.value })}
              />
            </div>
            <div className="flex justify-end gap-2 pt-2 sm:col-span-2">
              <Button type="button" variant="outline" onClick={() => setEditingUser(null)}>
                Cancel
              </Button>
              <Button type="submit">Save Changes</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Reset Password Modal */}
      <Modal
        open={Boolean(resetPwdUser)}
        onClose={() => setResetPwdUser(null)}
        title={`Reset Password: @${resetPwdUser?.username || ""}`}
        subtitle="Requires LDAPS or StartTLS when connected to Live Samba AD DC."
      >
        <form onSubmit={handleResetPassword} className="space-y-4">
          <div>
            <FieldLabel required>New Password</FieldLabel>
            <Input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              minLength={8}
              required
            />
          </div>
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={mustChangePwd}
              onChange={(e) => setMustChangePwd(e.target.checked)}
            />
            Require user to change password on next sign-in
          </label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setResetPwdUser(null)}>
              Cancel
            </Button>
            <Button type="submit">Apply Password Reset</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
