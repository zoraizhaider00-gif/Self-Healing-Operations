import React, { useState } from "react";
import { Eye, EyeOff, Lock, ShieldCheck, UserPlus } from "lucide-react";
import { Navigate, useNavigate } from "react-router-dom";
import { Button, Card, FieldLabel, Input } from "@/components/ui/Primitives";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import type { AdminProfile } from "@/types";

interface LoginResult {
  access_token: string;
  expires_at: string;
  admin: AdminProfile;
}

export const LoginPage: React.FC = () => {
  const { admin, initialized, setSession, loading } = useAuth();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (!loading && admin) {
    return <Navigate to="/" replace />;
  }

  const isSetup = initialized === false;

  const passwordChecks = [
    { label: "At least 10 characters", ok: password.length >= 10 },
    { label: "Uppercase & lowercase letters", ok: /[A-Z]/.test(password) && /[a-z]/.test(password) },
    { label: "At least one number", ok: /\d/.test(password) },
    { label: "At least one special character", ok: /[^A-Za-z0-9]/.test(password) },
  ];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (isSetup) {
      if (password !== confirmPassword) {
        setError("Passwords do not match.");
        return;
      }
      if (passwordChecks.some((c) => !c.ok)) {
        setError("Password does not meet enterprise complexity requirements.");
        return;
      }
    }

    setSubmitting(true);
    try {
      const endpoint = isSetup ? "/api/auth/setup" : "/api/auth/login";
      const body = isSetup
        ? { username: username.trim(), full_name: fullName.trim(), email: email.trim(), password }
        : { username: username.trim(), password };
      const res = await apiFetch<LoginResult>(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
        skipAuthRedirect: true,
      });
      setSession(res.access_token, res.admin, res.expires_at);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-slate-950">
      {/* Left Enterprise Brand Panel */}
      <div className="hidden w-1/2 flex-col justify-between bg-gradient-to-br from-navy-900 via-navy-950 to-slate-900 p-12 text-white lg:flex">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 shadow-lg">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <div className="text-lg font-bold tracking-tight">NEXUS AD MANAGER</div>
            <div className="text-xs text-slate-400">Enterprise Identity &amp; Network Operations</div>
          </div>
        </div>

        <div className="max-w-lg space-y-6">
          <span className="inline-flex items-center gap-2 rounded-full border border-indigo-400/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
            Samba AD DC · LDAPS · Cisco VLAN Architecture
          </span>
          <h1 className="text-3xl font-bold leading-tight tracking-tight">
            Centralized Active Directory &amp; Network Infrastructure Control
          </h1>
          <p className="text-sm leading-relaxed text-slate-300">
            Provision domain employees, manage Organizational Units and security groups, enforce domain password
            policies over LDAPS, audit administrative actions, and reference your segmented Cisco Packet Tracer lab.
          </p>
          <div className="grid grid-cols-2 gap-4 pt-2 text-xs text-slate-300">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="font-semibold text-white">Real Samba AD DC</div>
              <div className="mt-1 text-slate-400">Live LDAP/LDAPS directory bindings to Ubuntu VM</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="font-semibold text-white">Zero Default Passwords</div>
              <div className="mt-1 text-slate-400">PBKDF2-HMAC-SHA256 &amp; revocable JWT sessions</div>
            </div>
          </div>
        </div>

        <div className="text-xs text-slate-500">
          Windows 10 Pro Host · FastAPI + SQLite · Ubuntu Samba AD DC · Cisco Packet Tracer
        </div>
      </div>

      {/* Right Auth Card */}
      <div className="flex flex-1 items-center justify-center bg-slate-50 p-6">
        <Card className="w-full max-w-md p-8 shadow-elevated">
          <div className="mb-6">
            <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600 lg:hidden">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <h2 className="text-xl font-bold text-slate-900">
              {isSetup ? "First-Time Administrator Setup" : "Administrator Sign In"}
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              {isSetup
                ? "Create the initial root administrator account for NEXUS AD MANAGER. No default credentials are preconfigured."
                : "Authenticate to access directory operations and network management."}
            </p>
          </div>

          {error && (
            <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-800">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <FieldLabel required>Administrator Username</FieldLabel>
              <Input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={isSetup ? "e.g. nexusadmin" : "Enter username"}
                autoComplete="username"
                required
              />
            </div>

            {isSetup && (
              <>
                <div>
                  <FieldLabel required>Full Name</FieldLabel>
                  <Input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Ayesha Rahman"
                    required
                  />
                </div>
                <div>
                  <FieldLabel required>Administrator Email</FieldLabel>
                  <Input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="admin@corp.example.test"
                    required
                  />
                </div>
              </>
            )}

            <div>
              <FieldLabel required>Password</FieldLabel>
              <div className="relative">
                <Input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  autoComplete={isSetup ? "new-password" : "current-password"}
                  className="pr-10"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {isSetup && (
              <>
                <div>
                  <FieldLabel required>Confirm Password</FieldLabel>
                  <Input
                    type={showPassword ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter password"
                    autoComplete="new-password"
                    required
                  />
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Password Requirements
                  </div>
                  <ul className="space-y-1 text-xs">
                    {passwordChecks.map((c) => (
                      <li key={c.label} className={c.ok ? "text-emerald-700" : "text-slate-500"}>
                        {c.ok ? "✓" : "•"} {c.label}
                      </li>
                    ))}
                  </ul>
                </div>
              </>
            )}

            <Button type="submit" className="mt-2 h-10 w-full" disabled={submitting || loading}>
              {isSetup ? <UserPlus className="h-4 w-4" /> : <Lock className="h-4 w-4" />}
              {submitting ? "Processing..." : isSetup ? "Initialize Administrator" : "Sign In to Console"}
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
};
