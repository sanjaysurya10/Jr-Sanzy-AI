"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { Card } from "@/components/ui/Card";
import { useSettings, useUpdateSettings } from "@/hooks/useFood";
import type { SettingsRead } from "@/lib/api/types";

const INPUT_CLASS =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-base";

function TargetsForm({ settings }: { settings: SettingsRead }) {
  const [calories, setCalories] = useState(String(settings.calorie_target ?? ""));
  const [protein, setProtein] = useState(String(settings.protein_target_g ?? ""));
  const update = useUpdateSettings();

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    update.mutate({
      calorie_target: calories === "" ? null : Number(calories),
      protein_target_g: protein === "" ? null : Number(protein),
    });
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-wrap items-end gap-2">
      <label className="min-w-32 flex-1 text-xs text-muted">
        Calories per day
        <input
          type="number"
          min={500}
          max={10000}
          value={calories}
          onChange={(event) => setCalories(event.target.value)}
          className={INPUT_CLASS}
        />
      </label>
      <label className="min-w-32 flex-1 text-xs text-muted">
        Protein per day (g)
        <input
          type="number"
          min={10}
          max={500}
          value={protein}
          onChange={(event) => setProtein(event.target.value)}
          className={INPUT_CLASS}
        />
      </label>
      <button
        type="submit"
        disabled={update.isPending}
        className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
      >
        Save targets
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

export function NutritionTargets() {
  const settings = useSettings();

  return (
    <Card title="Nutrition targets" titleId="nutrition-targets-title">
      {settings.data ? <TargetsForm settings={settings.data} /> : null}
      {settings.error ? (
        <p role="alert" className="text-sm text-critical">
          {settings.error.message}
        </p>
      ) : null}
    </Card>
  );
}
