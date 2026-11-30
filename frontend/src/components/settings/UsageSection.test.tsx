import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { UsageSection } from "@/components/settings/UsageSection";
import { ApiError, apiFetch } from "@/lib/api/client";
import type { UsageList, UsageSummaryRead } from "@/lib/api/types";
import {
  makeUsageRow,
  makeUsageSummary,
  renderWithQuery,
} from "@/test/helpers";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const apiFetchMock = vi.mocked(apiFetch);

function serve(
  summary: UsageSummaryRead,
  list: UsageList = { items: [], next_cursor: null },
): void {
  apiFetchMock.mockImplementation(
    (path: string) =>
      Promise.resolve(
        path.startsWith("/api/v1/usage/summary") ? summary : list,
      ) as Promise<never>,
  );
}

describe("UsageSection", () => {
  beforeEach(() => {
    apiFetchMock.mockReset();
  });

  it("shows a loading message, then the figures", async () => {
    serve(
      makeUsageSummary({
        spent_today_eur: 0.25,
        calls_today: 3,
        calls_month: 9,
      }),
    );
    renderWithQuery(<UsageSection />);

    expect(screen.getByText("Loading usage…")).toBeTruthy();
    expect(await screen.findByText("Spent today")).toBeTruthy();
    expect(screen.getByText("€0.25")).toBeTruthy();
    expect(screen.getByText("Calls today")).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy();
    expect(screen.getByText("9")).toBeTruthy();
  });

  it("explains free-tier-only mode when both limits are zero", async () => {
    serve(makeUsageSummary({ free_tier_only: true }));
    renderWithQuery(<UsageSection />);

    expect(
      await screen.findByText(
        /only free-tier AI runs\. Free-tier calls cost nothing/,
      ),
    ).toBeTruthy();
  });

  it("hides that explanation once a paid limit is set", async () => {
    serve(
      makeUsageSummary({
        free_tier_only: false,
        daily_limit_eur: 1,
        monthly_limit_eur: 10,
      }),
    );
    renderWithQuery(<UsageSection />);

    await screen.findByText("Spent today");
    expect(screen.queryByText(/Free-tier calls cost nothing/)).toBeNull();
    expect(
      (screen.getByLabelText("Daily limit") as HTMLInputElement).value,
    ).toBe("1");
    expect(
      (screen.getByLabelText("Monthly limit") as HTMLInputElement).value,
    ).toBe("10");
  });

  it("breaks the month's calls down by task and provider", async () => {
    serve(
      makeUsageSummary({
        calls_month: 5,
        calls_by_task: [
          { name: "briefing", calls: 3 },
          { name: "food_estimate", calls: 2 },
        ],
        calls_by_provider: [{ name: "gemini", calls: 5 }],
      }),
    );
    renderWithQuery(<UsageSection />);

    expect(await screen.findByText(/Briefing 3, Food estimate 2/)).toBeTruthy();
    expect(screen.getByText(/gemini 5/)).toBeTruthy();
  });

  it("warns, as an alert, when the model prices are out of date", async () => {
    serve(
      makeUsageSummary({
        pricing_is_stale: true,
        pricing_last_verified: "2026-01-01",
      }),
    );
    renderWithQuery(<UsageSection />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("2026-01-01");
    expect(alert.textContent).toContain("pricing page");
  });

  it("only mentions the price date quietly when it is recent", async () => {
    serve(makeUsageSummary({ pricing_is_stale: false }));
    renderWithQuery(<UsageSection />);

    expect(
      await screen.findByText(/Model prices last checked on 2026-11-30/),
    ).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the recent calls table beneath the summary", async () => {
    serve(makeUsageSummary(), {
      items: [makeUsageRow({ task: "email_triage" })],
      next_cursor: null,
    });
    renderWithQuery(<UsageSection />);

    expect(await screen.findByText("Email triage")).toBeTruthy();
    expect(screen.getByRole("table")).toBeTruthy();
  });

  it("offers a retry when the summary cannot be loaded", async () => {
    apiFetchMock.mockRejectedValue(new ApiError(0, "NETWORK_ERROR", "down"));
    renderWithQuery(<UsageSection />);

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Could not load AI usage",
    );
    apiFetchMock.mockReset();
    serve(makeUsageSummary());
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect(await screen.findByText("Spent today")).toBeTruthy();
  });
});
