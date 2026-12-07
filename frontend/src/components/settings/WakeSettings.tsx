"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { Card } from "@/components/ui/Card";
import { useWakeEvents } from "@/hooks/useAccount";
import { useSettings, useUpdateSettings } from "@/hooks/useFood";
import type { SettingsRead } from "@/lib/api/types";

const INPUT_CLASS =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-base";

const TIME_FIELDS = [
  ["earliest_wake_time", "Earliest wake time"],
  ["briefing_fallback_time", "Briefing at the latest"],
  ["quiet_start", "Quiet hours start"],
  ["quiet_end", "Quiet hours end"],
] as const;

type TimeField = (typeof TIME_FIELDS)[number][0];

function WakeForm({ settings }: { settings: SettingsRead }) {
  const [times, setTimes] = useState<Record<TimeField, string>>({
    earliest_wake_time: settings.earliest_wake_time.slice(0, 5),
    briefing_fallback_time: settings.briefing_fallback_time.slice(0, 5),
    quiet_start: settings.quiet_start.slice(0, 5),
    quiet_end: settings.quiet_end.slice(0, 5),
  });
  const [sleepHours, setSleepHours] = useState(String(settings.min_sleep_hours));
  const [isGreetingOn, setIsGreetingOn] = useState(settings.laptop_greeting_enabled);
  const update = useUpdateSettings();

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    update.mutate({
      ...times,
      min_sleep_hours: Number(sleepHours),
      laptop_greeting_enabled: isGreetingOn,
    });
  }

  return (
    <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {TIME_FIELDS.map(([field, label]) => (
        <label key={field} className="text-xs text-muted">
          {label}
          <input
            type="time"
            required
            value={times[field]}
            onChange={(event) => setTimes({ ...times, [field]: event.target.value })}
            className={INPUT_CLASS}
          />
        </label>
      ))}
      <label className="text-xs text-muted">
        Shortest night (hours)
        <input
          type="number"
          required
          min={0}
          max={12}
          step={0.5}
          value={sleepHours}
          onChange={(event) => setSleepHours(event.target.value)}
          className={INPUT_CLASS}
        />
      </label>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={isGreetingOn}
          onChange={(event) => setIsGreetingOn(event.target.checked)}
          className="size-5"
        />
        Laptop greeting
      </label>
      <button
        type="submit"
        disabled={update.isPending}
        className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60 sm:col-span-2"
      >
        Save wake settings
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

export function WakeSettings() {
  const settings = useSettings();
  const wake = useWakeEvents();

  return (
    <Card title="Wake and briefing" titleId="wake-settings-title">
      <p className="mb-3 text-sm text-muted">
        Typical wake time: {wake.data?.typical_wake_time ?? "not known yet"}
      </p>
      {settings.data ? <WakeForm settings={settings.data} /> : null}
      {settings.error ? (
        <p role="alert" className="text-sm text-critical">
          {settings.error.message}
        </p>
      ) : null}
    </Card>
  );
}
