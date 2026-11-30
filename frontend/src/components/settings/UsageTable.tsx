"use client";

import { EmptyState } from "@/components/ui/EmptyState";
import { useUsageRows } from "@/hooks/useUsage";
import { formatDue, formatEuro, formatTaskName } from "@/lib/format";

const STATUS_LABELS: Record<string, string> = {
  ok: "OK",
  error: "Failed",
  blocked: "Blocked",
};

export function UsageTable() {
  const usageQuery = useUsageRows();

  if (usageQuery.isPending) {
    return (
      <p role="status" className="text-sm text-muted">
        Loading AI calls…
      </p>
    );
  }
  if (usageQuery.isError) {
    return (
      <div role="alert" className="text-sm">
        <p>Could not load the AI call log.</p>
        <button
          type="button"
          onClick={() => void usageQuery.refetch()}
          className="mt-2 min-h-11 rounded-md border border-border px-4 font-medium"
        >
          Retry
        </button>
      </div>
    );
  }

  const rows = usageQuery.data.pages.flatMap((page) => page.items);
  if (rows.length === 0) {
    return <EmptyState message="No AI calls yet." />;
  }

  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[34rem] text-left text-sm">
          <caption className="sr-only">Recent AI calls</caption>
          <thead className="text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="py-2 pr-3 font-medium">
                When
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Task
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Model
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Status
              </th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">
                Tokens
              </th>
              <th scope="col" className="py-2 text-right font-medium">
                Cost
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map((row) => (
              <tr key={row.id}>
                <td className="py-2 pr-3 whitespace-nowrap">
                  {formatDue(row.created_at)}
                </td>
                <td className="py-2 pr-3">{formatTaskName(row.task)}</td>
                <td className="py-2 pr-3">
                  {row.provider}
                  {row.model === "none" ? "" : ` / ${row.model}`}
                </td>
                <td className="py-2 pr-3">
                  {STATUS_LABELS[row.status] ?? row.status}
                  {row.error_code !== null ? (
                    <span className="ml-1 text-xs text-muted">
                      ({row.error_code})
                    </span>
                  ) : null}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">
                  {row.input_tokens + row.output_tokens}
                </td>
                <td className="py-2 text-right tabular-nums">
                  {formatEuro(row.actual_cost_eur ?? row.estimated_cost_eur)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {usageQuery.hasNextPage ? (
        <button
          type="button"
          onClick={() => void usageQuery.fetchNextPage()}
          disabled={usageQuery.isFetchingNextPage}
          className="mt-3 min-h-11 rounded-md border border-border px-4 text-sm font-medium"
        >
          {usageQuery.isFetchingNextPage ? "Loading…" : "Load more"}
        </button>
      ) : null}
    </div>
  );
}
