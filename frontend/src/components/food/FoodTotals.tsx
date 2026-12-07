import type { FoodDaySummary } from "@/lib/api/types";

interface MeterProps {
  label: string;
  value: number;
  target: number | null;
  unit: string;
}

function Meter({ label, value, target, unit }: MeterProps) {
  const amount = Math.round(value).toLocaleString("en-IE");
  return (
    <div>
      <p className="flex justify-between gap-3 text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-muted">
          {amount}
          {target === null ? "" : ` / ${target.toLocaleString("en-IE")}`} {unit}
        </span>
      </p>
      {target === null ? null : (
        <progress
          aria-label={`${label} towards target`}
          value={Math.min(value, target)}
          max={target}
          className="mt-1 block h-2 w-full overflow-hidden rounded-full accent-accent"
        />
      )}
    </div>
  );
}

export function FoodTotals({ summary }: { summary: FoodDaySummary }) {
  return (
    <div className="flex flex-col gap-3">
      <Meter
        label="Calories"
        value={summary.totals.calories_kcal}
        target={summary.calorie_target}
        unit="kcal"
      />
      <Meter
        label="Protein"
        value={summary.totals.protein_g}
        target={summary.protein_target_g}
        unit="g"
      />
      <p className="text-xs text-muted">
        Carbs {Math.round(summary.totals.carbs_g)} g · Fat {Math.round(summary.totals.fat_g)} g ·
        All numbers are estimates.
      </p>
    </div>
  );
}
