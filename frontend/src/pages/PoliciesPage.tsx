import React, { useCallback, useEffect, useState } from "react";
import { FileCode2, Info, RefreshCw, ShieldCheck } from "lucide-react";
import { AdOfflineBanner } from "@/components/ui/AdOfflineBanner";
import { Badge, Button, Card } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { GPOItem } from "@/types";

const BASELINE_CONTROLS = [
  { control: "Password Complexity & History", scope: "Default Domain Policy", status: "Enforced via LDAP Policy", target: "All Domain Users" },
  { control: "Account Lockout Threshold & Duration", scope: "Default Domain Policy", status: "Enforced via LDAP Policy", target: "All Domain Users" },
  { control: "Kerberos Ticket Lifetime (10h TGT)", scope: "Samba AD KDC Default", status: "Active", target: "corp.example.test" },
  { control: "LDAPS Encrypted Credential Transport", scope: "DC Port 636 / StartTLS", status: "Required for unicodePwd", target: "dc1.corp.example.test" },
];

export const PoliciesPage: React.FC = () => {
  const { directoryMode } = useAuth();
  const [gpos, setGpos] = useState<GPOItem[]>([]);
  const [notes, setNotes] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [adError, setAdError] = useState<string | null>(null);

  const loadGpos = useCallback(async () => {
    setLoading(true);
    setAdError(null);
    try {
      const res = await apiFetch<{ items: GPOItem[]; samba_notes: string[] }>("/api/security/gpos");
      setGpos(res.items);
      setNotes(res.samba_notes);
    } catch (err) {
      setAdError(err instanceof ApiError ? err.message : "Failed to query Group Policy Objects.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadGpos();
  }, [loadGpos]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Group Policies &amp; Security Baseline</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Centralized visibility into Samba AD Group Policy Containers (CN=Policies,CN=System) and baseline controls.
          </p>
        </div>
        <Button variant="outline" onClick={loadGpos} disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh GPOs
        </Button>
      </div>

      <AdOfflineBanner mode={directoryMode} error={adError} onRetry={loadGpos} />

      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-900">Active Directory Group Policy Objects (GPOs)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">GPO Name</th>
                <th className="px-4 py-3">GUID</th>
                <th className="px-4 py-3">SYSVOL Path</th>
                <th className="px-4 py-3">Version</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Modified</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {gpos.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-xs text-slate-400">
                    {loading ? "Querying CN=Policies,CN=System..." : "No Group Policy Objects returned."}
                  </td>
                </tr>
              ) : (
                gpos.map((g) => (
                  <tr key={g.guid} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2 font-semibold text-slate-900">
                        <FileCode2 className="h-4 w-4 text-brand-600" />
                        {g.name}
                      </div>
                      {g.description && <div className="mt-0.5 text-xs text-slate-500">{g.description}</div>}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{g.guid}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-500">{g.sysvol_path}</td>
                    <td className="px-4 py-3 text-xs text-slate-700">v{g.version}</td>
                    <td className="px-4 py-3">
                      <Badge tone={g.status === "Enabled" ? "success" : "warning"}>{g.status}</Badge>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(g.updated_at)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            <h2 className="text-sm font-semibold text-slate-900">Centralized Security Policy Baseline</h2>
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            {BASELINE_CONTROLS.map((c) => (
              <div key={c.control} className="flex items-center justify-between py-3">
                <div>
                  <div className="font-semibold text-slate-800">{c.control}</div>
                  <div className="text-slate-500">
                    {c.scope} · Target: {c.target}
                  </div>
                </div>
                <Badge tone="success">{c.status}</Badge>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center gap-2">
            <Info className="h-4 w-4 text-sky-600" />
            <h2 className="text-sm font-semibold text-slate-900">Samba AD DC GPO Compatibility Notes</h2>
          </div>
          <ul className="space-y-2.5 text-xs leading-relaxed text-slate-600">
            {(notes.length
              ? notes
              : [
                  "Samba AD DC stores GPO container metadata in LDAP and policy files in the SYSVOL share.",
                  "SYSVOL replication between multiple Samba DCs is not automatic and requires rsync or osync.",
                  "Windows Group Policy Management Console (RSAT GPMC) is used to author complex .admx Registry policies.",
                ]
            ).map((n) => (
              <li key={n} className="rounded-lg bg-slate-50 p-3">
                {n}
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
};
