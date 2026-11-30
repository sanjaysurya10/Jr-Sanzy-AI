import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";

import type {
  TaskPriority,
  TaskRead,
  TasksByPriority,
  UsageRowRead,
  UsageSummaryRead,
} from "@/lib/api/types";

export function makeTask(overrides: Partial<TaskRead> = {}): TaskRead {
  return {
    id: "task-1",
    title: "Task",
    notes: null,
    priority: "normal",
    status: "todo",
    due_at: null,
    completed_at: null,
    source: "manual",
    source_ref: null,
    is_overdue: false,
    created_at: "2030-01-01T00:00:00Z",
    updated_at: "2030-01-01T00:00:00Z",
    ...overrides,
  };
}

export function makeGroups(
  tasksByPriority: Partial<
    Record<TaskPriority, { items: TaskRead[]; total?: number }>
  > = {},
): TasksByPriority {
  const group = (priority: TaskPriority) => {
    const entry = tasksByPriority[priority];
    return {
      items: entry?.items ?? [],
      total: entry?.total ?? entry?.items.length ?? 0,
    };
  };
  return {
    critical: group("critical"),
    high: group("high"),
    normal: group("normal"),
    low: group("low"),
  };
}

export function renderWithQuery(ui: ReactElement): RenderResult {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
  );
}

export function makeUsageSummary(
  overrides: Partial<UsageSummaryRead> = {},
): UsageSummaryRead {
  return {
    spent_today_eur: 0,
    spent_month_eur: 0,
    daily_limit_eur: 0,
    monthly_limit_eur: 0,
    calls_today: 0,
    free_tier_only: true,
    calls_month: 0,
    calls_by_task: [],
    calls_by_provider: [],
    pricing_last_verified: "2026-11-30",
    pricing_is_stale: false,
    ...overrides,
  };
}

export function makeUsageRow(
  overrides: Partial<UsageRowRead> = {},
): UsageRowRead {
  return {
    id: "row-1",
    created_at: "2030-01-01T10:00:00Z",
    task: "briefing",
    provider: "gemini",
    model: "gemini-3.5-flash-lite",
    input_tokens: 100,
    output_tokens: 50,
    estimated_cost_eur: 0.01,
    actual_cost_eur: 0.002,
    latency_ms: 120,
    status: "ok",
    error_code: null,
    sensitive: false,
    attempt: 1,
    ...overrides,
  };
}
