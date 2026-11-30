import Link from "next/link";

import type { UsageSnapshot } from "@/lib/api/types";
import { formatEuro } from "@/lib/format";

interface UsageWidgetProps {
  usage: UsageSnapshot;
}

export function UsageWidget({ usage }: UsageWidgetProps) {
  const callsLabel =
    usage.calls_today === 1
      ? "1 AI call today"
      : `${usage.calls_today} AI calls today`;

  return (
    <section
      aria-labelledby="usage-widget-title"
      className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-lg border border-border bg-surface px-4 py-3 text-sm"
    >
      <h2 id="usage-widget-title" className="font-semibold">
        AI usage
      </h2>
      <p className="text-muted">
        {formatEuro(usage.spent_today_eur)} today ·{" "}
        {formatEuro(usage.spent_month_eur)} this month · {callsLabel}
      </p>
      <p className="text-muted">
        {usage.free_tier_only
          ? "Free tier only: paid AI is off."
          : `Limits: ${formatEuro(usage.daily_limit_eur)} a day, ${formatEuro(usage.monthly_limit_eur)} a month.`}{" "}
        <Link
          href="/settings"
          className="font-medium text-accent hover:underline"
        >
          Manage
        </Link>
      </p>
    </section>
  );
}
