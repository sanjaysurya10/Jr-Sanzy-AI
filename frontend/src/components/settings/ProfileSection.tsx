"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { Card } from "@/components/ui/Card";
import { useMe, useUpdateMe } from "@/hooks/useAccount";
import type { MeRead } from "@/lib/api/types";

const INPUT_CLASS =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-base";

function ProfileForm({ me }: { me: MeRead }) {
  const [displayName, setDisplayName] = useState(me.display_name ?? "");
  const [timezone, setTimezone] = useState(me.timezone);
  const update = useUpdateMe();

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    update.mutate({ display_name: displayName.trim() || null, timezone: timezone.trim() });
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-wrap items-end gap-2">
      <label className="min-w-40 flex-1 text-xs text-muted">
        Display name
        <input
          maxLength={80}
          value={displayName}
          onChange={(event) => setDisplayName(event.target.value)}
          className={INPUT_CLASS}
        />
      </label>
      <label className="min-w-40 flex-1 text-xs text-muted">
        Time zone
        <input
          required
          value={timezone}
          onChange={(event) => setTimezone(event.target.value)}
          placeholder="Europe/Dublin"
          className={INPUT_CLASS}
        />
      </label>
      <button
        type="submit"
        disabled={update.isPending}
        className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
      >
        Save profile
      </button>
      {update.isSuccess ? (
        <p role="status" className="w-full text-sm text-ok">
          Saved.
        </p>
      ) : null}
      {update.error ? (
        <p role="alert" className="w-full text-sm text-critical">
          {update.error.message}
        </p>
      ) : null}
    </form>
  );
}

export function ProfileSection() {
  const me = useMe();

  return (
    <Card title="Profile" titleId="profile-title">
      {me.data ? <ProfileForm me={me.data} /> : null}
      {me.error ? (
        <p role="alert" className="text-sm text-critical">
          {me.error.message}
        </p>
      ) : null}
    </Card>
  );
}
