"use client";

import { useState } from "react";

import { FoodForm } from "@/components/food/FoodForm";
import { FoodTotals } from "@/components/food/FoodTotals";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import {
  useCreateFood,
  useDeleteFood,
  useFoodDay,
  useFoodSummary,
  useUpdateFood,
} from "@/hooks/useFood";
import type { FoodItem, FoodLogRead } from "@/lib/api/types";

const SOURCE_LABELS: Record<FoodLogRead["source"], string> = {
  photo: "Photo",
  manual: "Typed",
  voice: "Voice",
};

/** The device's own date as YYYY-MM-DD. */
function localDay(): string {
  return new Date().toLocaleDateString("en-CA");
}

function timeOf(value: string): string {
  return new Date(value).toLocaleTimeString("en-IE", { hour: "2-digit", minute: "2-digit" });
}

function FoodEntry({ entry }: { entry: FoodLogRead }) {
  const [isEditing, setIsEditing] = useState(false);
  const updateFood = useUpdateFood();
  const deleteFood = useDeleteFood();
  const title = entry.items.map((item) => item.name).join(", ");
  const errorMessage = updateFood.error?.message ?? deleteFood.error?.message ?? null;

  function handleSave(items: FoodItem[]): void {
    updateFood.mutate(
      { id: entry.id, data: { items } },
      { onSuccess: () => setIsEditing(false) },
    );
  }

  return (
    <li className="py-3">
      {isEditing ? (
        <FoodForm
          initialItems={entry.items}
          submitLabel="Save"
          isSaving={updateFood.isPending}
          onSubmit={handleSave}
          onCancel={() => setIsEditing(false)}
        />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="break-words font-medium">{title}</p>
            <p className="text-xs text-muted">
              {timeOf(entry.eaten_at)} · {SOURCE_LABELS[entry.source]} · about{" "}
              {Math.round(entry.totals.calories_kcal)} kcal,{" "}
              {Math.round(entry.totals.protein_g)} g protein
            </p>
          </div>
          <div className="flex">
            <button
              type="button"
              onClick={() => setIsEditing(true)}
              aria-label={`Edit ${title}`}
              className="min-h-11 px-3 text-sm font-medium hover:underline"
            >
              Edit
            </button>
            <button
              type="button"
              onClick={() => deleteFood.mutate(entry.id)}
              disabled={deleteFood.isPending}
              aria-label={`Delete ${title}`}
              className="min-h-11 px-3 text-sm font-medium text-critical hover:underline"
            >
              Delete
            </button>
          </div>
        </div>
      )}
      {errorMessage !== null ? (
        <p role="alert" className="mt-1 text-sm text-critical">
          {errorMessage}
        </p>
      ) : null}
    </li>
  );
}

export function FoodView() {
  const [day, setDay] = useState(localDay);
  const [isAdding, setIsAdding] = useState(false);
  const entries = useFoodDay(day);
  const summary = useFoodSummary(day);
  const createFood = useCreateFood();
  const errorMessage = entries.error?.message ?? createFood.error?.message ?? null;

  function handleAdd(items: FoodItem[]): void {
    // An entry for an earlier day is filed at midday; today's is filed now.
    const eatenAt = day === localDay() ? null : new Date(`${day}T12:00`).toISOString();
    createFood.mutate({ items, eaten_at: eatenAt }, { onSuccess: () => setIsAdding(false) });
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Food</h1>
        <input
          type="date"
          aria-label="Day"
          value={day}
          max={localDay()}
          onChange={(event) => setDay(event.target.value || localDay())}
          className="min-h-11 rounded-md border border-border bg-surface px-3 text-base"
        />
      </div>

      {summary.data ? (
        <Card title="Totals" titleId="food-totals-title">
          <FoodTotals summary={summary.data} />
        </Card>
      ) : null}

      <Card
        title="Meals"
        titleId="food-meals-title"
        action={
          isAdding ? null : (
            <button
              type="button"
              onClick={() => setIsAdding(true)}
              className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background"
            >
              Add food
            </button>
          )
        }
      >
        {isAdding ? (
          <FoodForm
            submitLabel="Save"
            isSaving={createFood.isPending}
            onSubmit={handleAdd}
            onCancel={() => setIsAdding(false)}
          />
        ) : null}
        {errorMessage !== null ? (
          <p role="alert" className="mt-2 text-sm text-critical">
            {errorMessage}
          </p>
        ) : null}
        {entries.isPending ? (
          <p role="status" className="text-sm text-muted">
            Loading…
          </p>
        ) : null}
        {entries.data?.items.length === 0 && !isAdding ? (
          <EmptyState message="Nothing logged for this day." />
        ) : null}
        <ul className="divide-y divide-border">
          {entries.data?.items.map((entry) => <FoodEntry key={entry.id} entry={entry} />)}
        </ul>
      </Card>
    </div>
  );
}
