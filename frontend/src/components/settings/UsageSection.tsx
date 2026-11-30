"use client";

import { BudgetForm } from "@/components/settings/BudgetForm";
import { UsageTable } from "@/components/settings/UsageTable";
import { Card } from "@/components/ui/Card";
import { useUsageSummary } from "@/hooks/useUsage";
import type { UsageSummaryRead } from "@/lib/api/types";
import { formatEuro, formatTaskName } from "@/lib/format";

function Figure({
  label,
  value,
  detail,
}: {
  label: string;
  value: string;
  detail?: string;
}) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-muted">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
      {detail !== undefined ? (
        <dd className="text-xs text-muted">{detail}</dd>
      ) : null}
    </div>
  );
}

function SummaryFigures({ summary }: { summary: UsageSummaryRead }) {
  return (
    <>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Figure
          label="Spent today"
          value={formatEuro(summary.spent_today_eur)}
          detail={`limit ${formatEuro(summary.daily_limit_eur)}`}
        />
        <Figure
          label="Spent this month"
          value={formatEuro(summary.spent_month_eur)}
          detail={`limit ${formatEuro(summary.monthly_limit_eur)}`}
        />
        <Figure label="Calls today" value={String(summary.calls_today)} />
        <Figure label="Calls this month" value={String(summary.calls_month)} />
      </dl>
      {summary.free_tier_only ? (
        <p className="mt-3 text-sm text-muted">
          Both limits are 0, so only free-tier AI runs. Free-tier calls cost
          nothing but still count as calls.
        </p>
      ) : null}
      {summary.calls_by_task.length > 0 ? (
        <p className="mt-3 text-sm text-muted">
          This month:{" "}
          {summary.calls_by_task
            .map((entry) => `${formatTaskName(entry.name)} ${entry.calls}`)
            .join(", ")}
          . By provider:{" "}
          {summary.calls_by_provider
            .map((entry) => `${entry.name} ${entry.calls}`)
            .join(", ")}
          .
        </p>
      ) : null}
      {summary.pricing_is_stale ? (
        <p
          role="alert"
          className="mt-3 rounded-md border border-border px-3 py-2 text-sm text-red-700 dark:text-red-300"
        >
          Model prices were last checked on {summary.pricing_last_verified}.
          Check the provider&apos;s pricing page and update the prices before
          raising a limit.
        </p>
      ) : (
        <p className="mt-3 text-xs text-muted">
          Model prices last checked on {summary.pricing_last_verified}.
        </p>
      )}
    </>
  );
}

export function UsageSection() {
  const summaryQuery = useUsageSummary();

  return (
    <Card title="AI usage and budget" titleId="usage-title">
      {summaryQuery.isPending ? (
        <p role="status" className="text-sm text-muted">
          Loading usage…
        </p>
      ) : summaryQuery.isError ? (
        <div role="alert" className="text-sm">
          <p>Could not load AI usage.</p>
          <button
            type="button"
            onClick={() => void summaryQuery.refetch()}
            className="mt-2 min-h-11 rounded-md border border-border px-4 font-medium"
          >
            Retry
          </button>
        </div>
      ) : (
        <>
          <SummaryFigures summary={summaryQuery.data} />
          <BudgetForm
            key={`${summaryQuery.data.daily_limit_eur}-${summaryQuery.data.monthly_limit_eur}`}
            dailyLimitEur={summaryQuery.data.daily_limit_eur}
            monthlyLimitEur={summaryQuery.data.monthly_limit_eur}
          />
          <div className="mt-4 border-t border-border pt-4">
            <h3 className="mb-2 text-sm font-semibold">Recent AI calls</h3>
            <UsageTable />
          </div>
        </>
      )}
    </Card>
  );
}
