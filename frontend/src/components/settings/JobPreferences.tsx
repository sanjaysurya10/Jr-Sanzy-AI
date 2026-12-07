"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { Card } from "@/components/ui/Card";
import { useSettings, useUpdateSettings } from "@/hooks/useFood";
import type { SettingsRead } from "@/lib/api/types";

const INPUT_CLASS =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-base";

const PROFILE_FIELDS = [
  { key: "target_roles", label: "Target roles" },
  { key: "skills", label: "Skills" },
  { key: "locations", label: "Locations" },
  { key: "avoid_keywords", label: "Words to avoid" },
] as const;

const FILTER_FIELDS = [
  { key: "job_alert_senders", label: "Job-alert addresses (may be read by the free AI)" },
  { key: "allowed_senders", label: "Always include these senders or domains" },
  { key: "blocked_senders", label: "Never include these senders or domains" },
  { key: "keywords", label: "Keywords to look for" },
] as const;

type FieldKey =
  | (typeof PROFILE_FIELDS)[number]["key"]
  | (typeof FILTER_FIELDS)[number]["key"];

function toList(value: string): string[] {
  return value
    .split(",")
    .map((entry) => entry.trim())
    .filter(Boolean);
}

function PreferencesForm({ settings }: { settings: SettingsRead }) {
  const [values, setValues] = useState<Record<FieldKey, string>>(() => {
    const profile = settings.career_profile;
    const filters = settings.email_filters;
    const join = (entries?: string[]): string => (entries ?? []).join(", ");
    return {
      target_roles: join(profile.target_roles),
      skills: join(profile.skills),
      locations: join(profile.locations),
      avoid_keywords: join(profile.avoid_keywords),
      job_alert_senders: join(filters.job_alert_senders),
      allowed_senders: join(filters.allowed_senders),
      blocked_senders: join(filters.blocked_senders),
      keywords: join(filters.keywords),
    };
  });
  const [seniority, setSeniority] = useState(settings.career_profile.seniority ?? "");
  const [threshold, setThreshold] = useState(String(settings.relevance_threshold));
  const update = useUpdateSettings();

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    update.mutate({
      career_profile: {
        target_roles: toList(values.target_roles),
        skills: toList(values.skills),
        locations: toList(values.locations),
        avoid_keywords: toList(values.avoid_keywords),
        seniority,
      },
      email_filters: {
        job_alert_senders: toList(values.job_alert_senders),
        allowed_senders: toList(values.allowed_senders),
        blocked_senders: toList(values.blocked_senders),
        keywords: toList(values.keywords),
      },
      relevance_threshold: Number(threshold),
    });
  }

  function field({ key, label }: { key: FieldKey; label: string }) {
    return (
      <label key={key} className="text-xs text-muted">
        {label}
        <input
          value={values[key]}
          onChange={(event) => setValues({ ...values, [key]: event.target.value })}
          className={INPUT_CLASS}
        />
      </label>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3">
      <p className="text-sm text-muted">Separate several entries with commas.</p>
      {PROFILE_FIELDS.map(field)}
      <label className="text-xs text-muted">
        Seniority
        <input
          value={seniority}
          onChange={(event) => setSeniority(event.target.value)}
          maxLength={100}
          className={INPUT_CLASS}
        />
      </label>
      {FILTER_FIELDS.map(field)}
      <label className="text-xs text-muted">
        Ask me about emails scoring at least (0–100)
        <input
          type="number"
          min={0}
          max={100}
          required
          value={threshold}
          onChange={(event) => setThreshold(event.target.value)}
          className={INPUT_CLASS}
        />
      </label>
      <button
        type="submit"
        disabled={update.isPending}
        className="min-h-11 self-start rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
      >
        Save preferences
      </button>
      {update.isSuccess ? (
        <p role="status" className="text-sm text-ok">
          Saved.
        </p>
      ) : null}
      {update.error ? (
        <p role="alert" className="text-sm text-critical">
          {update.error.message}
        </p>
      ) : null}
    </form>
  );
}

export function JobPreferences() {
  const settings = useSettings();

  return (
    <Card title="Job search" titleId="job-preferences-title">
      {settings.data ? <PreferencesForm settings={settings.data} /> : null}
      {settings.error ? (
        <p role="alert" className="text-sm text-critical">
          {settings.error.message}
        </p>
      ) : null}
    </Card>
  );
}
