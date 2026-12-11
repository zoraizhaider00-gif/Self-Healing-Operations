import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getStoredToken, registerUnauthorizedHandler, setStoredToken } from "@/lib/api";
import type { AdminProfile, DirectoryMode } from "@/types";

interface AuthContextValue {
  admin: AdminProfile | null;
  expiresAt: string | null;
  initialized: boolean | null;
  directoryMode: DirectoryMode;
  loading: boolean;
  refreshAuth: () => Promise<void>;
  setSession: (token: string, admin: AdminProfile, expiresAt: string) => void;
  logout: () => Promise<void>;
  setDirectoryMode: (m: DirectoryMode) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [admin, setAdmin] = useState<AdminProfile | null>(null);
  const [expiresAt, setExpiresAt] = useState<string | null>(null);
  const [initialized, setInitialized] = useState<boolean | null>(null);
  const [directoryMode, setDirectoryMode] = useState<DirectoryMode>("live");
  const [loading, setLoading] = useState(true);

  const clearSession = useCallback(() => {
    setStoredToken(null);
    setAdmin(null);
    setExpiresAt(null);
  }, []);

  const refreshAuth = useCallback(async () => {
    setLoading(true);
    try {
      const setup = await apiFetch<{ initialized: boolean; directory_mode: DirectoryMode }>(
        "/api/auth/setup-status",
        { skipAuthRedirect: true }
      );
      setInitialized(setup.initialized);
      setDirectoryMode(setup.directory_mode);

      if (setup.initialized && getStoredToken()) {
        const me = await apiFetch<{ admin: AdminProfile; expires_at: string }>("/api/auth/me", {
          skipAuthRedirect: true,
        });
        setAdmin(me.admin);
        setExpiresAt(me.expires_at);
      } else {
        clearSession();
      }
    } catch {
      clearSession();
    } finally {
      setLoading(false);
    }
  }, [clearSession]);

  useEffect(() => {
    registerUnauthorizedHandler(clearSession);
    refreshAuth();
  }, [clearSession, refreshAuth]);

  // Automatic client-side session expiry timer
  useEffect(() => {
    if (!expiresAt) return;
    const msRemaining = new Date(expiresAt).getTime() - Date.now();
    if (msRemaining <= 0) {
      clearSession();
      return;
    }
    const timer = window.setTimeout(() => {
      clearSession();
    }, msRemaining);
    return () => window.clearTimeout(timer);
  }, [expiresAt, clearSession]);

  const setSession = (token: string, adminProfile: AdminProfile, exp: string) => {
    setStoredToken(token);
    setAdmin(adminProfile);
    setExpiresAt(exp);
    setInitialized(true);
  };

  const logout = async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST", skipAuthRedirect: true });
    } catch {
      // ignore if already expired
    }
    clearSession();
  };

  return (
    <AuthContext.Provider
      value={{
        admin,
        expiresAt,
        initialized,
        directoryMode,
        loading,
        refreshAuth,
        setSession,
        logout,
        setDirectoryMode,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
