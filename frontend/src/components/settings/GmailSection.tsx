"use client";

import { useState } from "react";

import { Card } from "@/components/ui/Card";
import { useConnectGmail, useDisconnectGmail, useGmailStatus } from "@/hooks/useEmail";
import type { GmailStatus } from "@/lib/api/types";
import { formatDue } from "@/lib/format";

const STATUS_TEXT: Record<GmailStatus["status"], string> = {
  not_configured: "Gmail is not set up on the server yet. See the README.",
  disconnected: "Not connected. Jr Sanzy can only read email, never send or change it.",
  connected: "Connected (read-only).",
  needs_reconnect: "Google no longer allows access. Connect again.",
};

function returnedFromGoogle(): string | null {
  return typeof window === "undefined"
    ? null
    : new URLSearchParams(window.location.search).get("gmail");
}

export function GmailSection() {
  const [outcome] = useState(returnedFromGoogle);
  const status = useGmailStatus();
  const connect = useConnectGmail();
  const disconnect = useDisconnectGmail();
  const state = status.data?.status;
  const errorMessage =
    status.error?.message ?? connect.error?.message ?? disconnect.error?.message ?? null;

  return (
    <Card title="Gmail" titleId="gmail-title">
      {outcome === "failed" ? (
        <p role="alert" className="mb-2 text-sm text-critical">
          Connecting Gmail did not work. Try again and allow read access.
        </p>
      ) : null}
      {status.data ? (
        <p className="text-sm text-muted">
          {STATUS_TEXT[status.data.status]}
          {status.data.last_sync_at ? ` Last checked ${formatDue(status.data.last_sync_at)}.` : ""}
        </p>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2">
        {state === "disconnected" || state === "needs_reconnect" ? (
          <button
            type="button"
            onClick={() => connect.mutate()}
            disabled={connect.isPending}
            className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
          >
            Connect Gmail
          </button>
        ) : null}
        {state === "connected" || state === "needs_reconnect" ? (
          <button
            type="button"
            onClick={() => disconnect.mutate()}
            disabled={disconnect.isPending}
            className="min-h-11 rounded-md border border-border px-4 text-sm font-medium text-critical"
          >
            Disconnect
          </button>
        ) : null}
      </div>
      {errorMessage !== null ? (
        <p role="alert" className="mt-2 text-sm text-critical">
          {errorMessage}
        </p>
      ) : null}
    </Card>
  );
}
