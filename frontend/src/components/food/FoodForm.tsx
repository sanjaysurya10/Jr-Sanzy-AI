"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import type { FoodItem } from "@/lib/api/types";

const NUMBER_FIELDS = [
  { key: "estimated_quantity_g", label: "Grams" },
  { key: "calories_kcal", label: "Calories" },
  { key: "protein_g", label: "Protein (g)" },
  { key: "carbs_g", label: "Carbs (g)" },
  { key: "fat_g", label: "Fat (g)" },
] as const;

type NumberKey = (typeof NUMBER_FIELDS)[number]["key"];

type DraftItem = Record<NumberKey, string> & { name: string; confidence: number };

function toDraft(item?: FoodItem): DraftItem {
  return {
    name: item?.name ?? "",
    confidence: item?.confidence ?? 1,
    estimated_quantity_g: String(item?.estimated_quantity_g ?? ""),
    calories_kcal: String(item?.calories_kcal ?? ""),
    protein_g: String(item?.protein_g ?? ""),
    carbs_g: String(item?.carbs_g ?? ""),
    fat_g: String(item?.fat_g ?? ""),
  };
}

function toItem(draft: DraftItem): FoodItem {
  return {
    name: draft.name.trim(),
    confidence: draft.confidence,
    estimated_quantity_g: Number(draft.estimated_quantity_g),
    calories_kcal: Number(draft.calories_kcal),
    protein_g: Number(draft.protein_g),
    carbs_g: Number(draft.carbs_g),
    fat_g: Number(draft.fat_g),
  };
}

const INPUT_CLASS =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-background px-3 text-base";

interface FoodFormProps {
  initialItems?: FoodItem[];
  submitLabel: string;
  isSaving: boolean;
  onSubmit: (items: FoodItem[]) => void;
  onCancel: () => void;
}

export function FoodForm({
  initialItems,
  submitLabel,
  isSaving,
  onSubmit,
  onCancel,
}: FoodFormProps) {
  const [drafts, setDrafts] = useState<DraftItem[]>(() =>
    initialItems ? initialItems.map(toDraft) : [toDraft()],
  );

  function changeDraft(index: number, field: "name" | NumberKey, value: string): void {
    setDrafts((current) =>
      current.map((draft, position) =>
        position === index ? { ...draft, [field]: value } : draft,
      ),
    );
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    onSubmit(drafts.map(toItem));
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3">
      {drafts.map((draft, index) => (
        <fieldset key={index} className="grid grid-cols-2 gap-2 sm:grid-cols-5">
          <legend className="sr-only">Item {index + 1}</legend>
          <label className="col-span-2 text-xs text-muted sm:col-span-5">
            Food
            <input
              value={draft.name}
              onChange={(event) => changeDraft(index, "name", event.target.value)}
              maxLength={100}
              required
              className={INPUT_CLASS}
            />
          </label>
          {NUMBER_FIELDS.map((field) => (
            <label key={field.key} className="text-xs text-muted">
              {field.label}
              <input
                type="number"
                inputMode="decimal"
                min={0}
                max={20000}
                step="any"
                value={draft[field.key]}
                onChange={(event) => changeDraft(index, field.key, event.target.value)}
                required={field.key === "calories_kcal"}
                className={INPUT_CLASS}
              />
            </label>
          ))}
          {drafts.length > 1 ? (
            <button
              type="button"
              onClick={() => setDrafts(drafts.filter((_, position) => position !== index))}
              className="min-h-11 self-end text-sm font-medium text-critical hover:underline"
            >
              Remove item
            </button>
          ) : null}
        </fieldset>
      ))}
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          disabled={isSaving}
          className="min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
        >
          {submitLabel}
        </button>
        <button
          type="button"
          onClick={() => setDrafts([...drafts, toDraft()])}
          disabled={drafts.length >= 30}
          className="min-h-11 rounded-md border border-border px-4 text-sm font-medium"
        >
          Add item
        </button>
        <button type="button" onClick={onCancel} className="min-h-11 px-3 text-sm text-muted">
          Cancel
        </button>
      </div>
    </form>
  );
}
