"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { useAuth } from "@/components/auth/AuthProvider";
import { Card } from "@/components/ui/Card";
import { useDeleteAccount, useExportData } from "@/hooks/useAccount";

function downloadJson(data: unknown): void {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "jr-sanzy-data.json";
  link.click();
  URL.revokeObjectURL(url);
}

export function DataSection() {
  const [confirmation, setConfirmation] = useState("");
  const exportData = useExportData();
  const deleteAccount = useDeleteAccount();
  const { signOut } = useAuth();

  function handleDelete(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    deleteAccount.mutate(undefined, { onSuccess: () => void signOut() });
  }

  const error = exportData.error ?? deleteAccount.error;

  return (
    <Card title="Your data" titleId="your-data-title">
      <button
        type="button"
        disabled={exportData.isPending}
        onClick={() => exportData.mutate(undefined, { onSuccess: downloadJson })}
        className="min-h-11 rounded-md border border-border px-4 text-sm font-medium disabled:opacity-60"
      >
        Export my data
      </button>
      <form onSubmit={handleDelete} className="mt-4 flex flex-wrap items-end gap-2">
        <label className="min-w-40 flex-1 text-xs text-muted">
          Type DELETE to erase everything. This cannot be undone.
          <input
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
            autoComplete="off"
            className="min-h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-base"
          />
        </label>
        <button
          type="submit"
          disabled={confirmation !== "DELETE" || deleteAccount.isPending}
          className="min-h-11 rounded-md border border-critical px-4 text-sm font-semibold text-critical disabled:opacity-60"
        >
          Delete my data
        </button>
      </form>
      {error ? (
        <p role="alert" className="mt-2 text-sm text-critical">
          {error.message}
        </p>
      ) : null}
    </Card>
  );
}
