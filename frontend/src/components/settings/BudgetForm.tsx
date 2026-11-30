"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { useUpdateBudget } from "@/hooks/useUsage";

const FIELD_CLASSES =
  "mt-1 min-h-11 w-full rounded-md border border-border bg-background px-3 text-base text-foreground";

interface BudgetFormProps {
  dailyLimitEur: number;
  monthlyLimitEur: number;
}

export function BudgetForm({
  dailyLimitEur,
  monthlyLimitEur,
}: BudgetFormProps) {
  const updateBudget = useUpdateBudget();
  const [daily, setDaily] = useState(String(dailyLimitEur));
  const [monthly, setMonthly] = useState(String(monthlyLimitEur));

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    updateBudget.mutate({
      daily_limit_eur: daily.trim(),
      monthly_limit_eur: monthly.trim(),
    });
  }

  const isUnchanged =
    Number(daily) === dailyLimitEur && Number(monthly) === monthlyLimitEur;

  return (
    <form onSubmit={handleSubmit} className="mt-4 border-t border-border pt-4">
      <h3 className="text-sm font-semibold">Spending limits (EUR)</h3>
      <p className="mt-1 text-sm text-muted">
        0 means only free-tier AI runs. Raising a limit lets paid AI calls run
        up to that amount. Set a hard spending limit in the provider&apos;s own
        billing console first.
      </p>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block text-sm font-medium">
          Daily limit
          <input
            type="number"
            inputMode="decimal"
            min="0"
            step="0.01"
            required
            value={daily}
            onChange={(event) => setDaily(event.target.value)}
            className={FIELD_CLASSES}
          />
        </label>
        <label className="block text-sm font-medium">
          Monthly limit
          <input
            type="number"
            inputMode="decimal"
            min="0"
            step="0.01"
            required
            value={monthly}
            onChange={(event) => setMonthly(event.target.value)}
            className={FIELD_CLASSES}
          />
        </label>
      </div>
      <button
        type="submit"
        disabled={updateBudget.isPending || isUnchanged}
        className="mt-3 min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60"
      >
        Save limits
      </button>
      {updateBudget.isSuccess ? (
        <p role="status" className="mt-3 text-sm">
          Limits saved.
        </p>
      ) : null}
      {updateBudget.isError ? (
        <p role="alert" className="mt-3 text-sm text-red-700 dark:text-red-300">
          {updateBudget.error.message}
        </p>
      ) : null}
    </form>
  );
}
