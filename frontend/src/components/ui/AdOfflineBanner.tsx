import React from "react";
import { AlertTriangle, FlaskConical, Settings } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/Primitives";
import type { DirectoryMode } from "@/types";

export const AdOfflineBanner: React.FC<{
  mode: DirectoryMode;
  error: string | null;
  onRetry?: () => void;
}> = ({ mode, error, onRetry }) => {
  if (mode === "sandbox") {
    return (
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/90 px-4 py-3 text-sm text-amber-900">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-100 text-amber-700">
            <FlaskConical className="h-4 w-4" />
          </div>
          <div>
            <p className="font-semibold">Offline Sandbox Directory Mode Active</p>
            <p className="text-xs text-amber-800">
              Operations are running against local SQLite simulation tables. Switch to{" "}
              <span className="font-semibold">Live Samba AD DC</span> in System Settings to manage your Ubuntu VM directory.
            </p>
          </div>
        </div>
        <Link to="/settings">
          <Button variant="outline" size="sm" className="border-amber-300 bg-white text-amber-900 hover:bg-amber-100">
            <Settings className="h-3.5 w-3.5" />
            Configure Live AD
          </Button>
        </Link>
      </div>
    );
  }

  if (!error) return null;

  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3.5 text-sm text-rose-900">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-rose-100 text-rose-700">
          <AlertTriangle className="h-4 w-4" />
        </div>
        <div>
          <p className="font-semibold">Active Directory Server Unavailable (Live Mode)</p>
          <p className="mt-0.5 text-xs text-rose-800">{error}</p>
          <p className="mt-1 text-xs text-rose-700">
            Live statistics are withheld to prevent fabricated data. Verify your Ubuntu Samba AD VM is running and configured in System Settings.
          </p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        {onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry} className="border-rose-300 bg-white text-rose-800 hover:bg-rose-100">
            Retry Connection
          </Button>
        )}
        <Link to="/settings">
          <Button variant="danger" size="sm">
            <Settings className="h-3.5 w-3.5" />
            AD Settings
          </Button>
        </Link>
      </div>
    </div>
  );
};
