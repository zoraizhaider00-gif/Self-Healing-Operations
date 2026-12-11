import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { CiscoLabPage } from "@/pages/CiscoLabPage";
import { ComputersPage } from "@/pages/ComputersPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DepartmentsPage } from "@/pages/DepartmentsPage";
import { GroupsPage } from "@/pages/GroupsPage";
import { LoginPage } from "@/pages/LoginPage";
import { LogsPage } from "@/pages/LogsPage";
import { PasswordsPage } from "@/pages/PasswordsPage";
import { PoliciesPage } from "@/pages/PoliciesPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { UsersPage } from "@/pages/UsersPage";
import { PlatformOverviewPage } from "@/pages/operations/PlatformOverviewPage";
import { SelfHealingPage } from "@/pages/operations/SelfHealingPage";
import { AccessHistory } from "@/pages/zero-trust/AccessHistory";
import { AccessPolicies } from "@/pages/zero-trust/AccessPolicies";
import { IdentityVerification } from "@/pages/zero-trust/IdentityVerification";
import { MFAManagement } from "@/pages/zero-trust/MFAManagement";
import { NetworkSecurity } from "@/pages/zero-trust/NetworkSecurity";
import { SecurityAlerts } from "@/pages/zero-trust/SecurityAlerts";
import { TrustedDevices } from "@/pages/zero-trust/TrustedDevices";
import { ZeroTrustDashboard } from "@/pages/zero-trust/ZeroTrustDashboard";

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { admin, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm font-medium text-slate-500">
        Verifying session...
      </div>
    );
  }
  if (!admin) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppShell />
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="operations" element={<PlatformOverviewPage />} />
            <Route path="operations/self-healing" element={<SelfHealingPage />} />
            <Route path="users" element={<UsersPage />} />
            <Route path="departments" element={<DepartmentsPage />} />
            <Route path="groups" element={<GroupsPage />} />
            <Route path="computers" element={<ComputersPage />} />
            <Route path="passwords" element={<PasswordsPage />} />
            <Route path="policies" element={<PoliciesPage />} />
            <Route path="network-lab" element={<CiscoLabPage />} />
            <Route path="logs" element={<LogsPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="zero-trust" element={<ZeroTrustDashboard />} />
            <Route path="zero-trust/identity" element={<IdentityVerification />} />
            <Route path="zero-trust/mfa" element={<MFAManagement />} />
            <Route path="zero-trust/devices" element={<TrustedDevices />} />
            <Route path="zero-trust/policies" element={<AccessPolicies />} />
            <Route path="zero-trust/network" element={<NetworkSecurity />} />
            <Route path="zero-trust/alerts" element={<SecurityAlerts />} />
            <Route path="zero-trust/history" element={<AccessHistory />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
