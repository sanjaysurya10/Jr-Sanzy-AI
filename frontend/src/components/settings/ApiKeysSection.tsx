"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { Card } from "@/components/ui/Card";
import { useApiKeys, useCreateApiKey, useRevokeApiKey } from "@/hooks/useApiKeys";
import type { ApiKeyCreate } from "@/lib/api/types";
import { formatDue } from "@/lib/format";

type Scope = ApiKeyCreate["scopes"][number];

export function ApiKeysSection() {
  const [name, setName] = useState("");
  const [scope, setScope] = useState<Scope>("assistant:write");
  const keys = useApiKeys();
  const createKey = useCreateApiKey();
  const revokeKey = useRevokeApiKey();

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    createKey.mutate(
      { name: name.trim(), scopes: [scope] },
      { onSuccess: () => setName("") },
    );
  }

  const errorMessage =
    keys.error?.message ?? createKey.error?.message ?? revokeKey.error?.message ?? null;

  return (
    <Card title="API keys" titleId="api-keys-title">
      <p className="text-sm text-muted">
        For the iPhone Shortcuts. A key lets whoever has it act for you, so keep it private.
      </p>
      <form onSubmit={handleSubmit} className="mt-3 flex flex-wrap gap-2">
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          aria-label="Key name"
          placeholder="iPhone Siri"
          maxLength={60}
          required
          className="min-h-11 min-w-0 flex-1 rounded-md border border-border bg-background px-3 text-base"
        />
        <select
          value={scope}
          onChange={(event) => setScope(event.target.value as Scope)}
          aria-label="Key can"
          className="min-h-11 rounded-md border border-border bg-background px-3 text-base"
        >
          <option value="assistant:write">Siri commands</option>
          <option value="food:write">Food photos</option>
          <option value="wake:write">Wake signals</option>
        </select>
        <button
          type="submit"
          disabled={createKey.isPending || name.trim() === ""}
          className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
        >
          Create key
        </button>
      </form>

      {createKey.data !== undefined ? (
        <div className="mt-3 rounded-md border border-accent bg-accent-soft p-3 text-sm">
          <p className="font-medium">Copy this key now. It won&apos;t be shown again.</p>
          <code className="mt-1 block select-all break-all font-mono">{createKey.data.key}</code>
        </div>
      ) : null}

      <ul className="mt-3 divide-y divide-border">
        {keys.data?.items.map((key) => (
          <li key={key.id} className="flex items-center justify-between gap-3 py-2 text-sm">
            <div className="min-w-0">
              <p className="break-words font-medium">{key.name}</p>
              <p className="text-xs text-muted">
                {key.key_prefix}… ·{" "}
                {key.last_used_at === null
                  ? "never used"
                  : `last used ${formatDue(key.last_used_at)}`}
              </p>
            </div>
            <button
              type="button"
              onClick={() => revokeKey.mutate(key.id)}
              disabled={revokeKey.isPending}
              aria-label={`Revoke ${key.name}`}
              className="min-h-11 px-3 text-sm font-medium text-critical hover:underline"
            >
              Revoke
            </button>
          </li>
        ))}
      </ul>

      {errorMessage !== null ? (
        <p role="alert" className="mt-2 text-sm text-critical">
          {errorMessage}
        </p>
      ) : null}
    </Card>
  );
}
