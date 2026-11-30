import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { UsageWidget } from "@/components/dashboard/UsageWidget";
import type { UsageSnapshot } from "@/lib/api/types";

const FREE: UsageSnapshot = {
  spent_today_eur: 0,
  spent_month_eur: 0,
  daily_limit_eur: 0,
  monthly_limit_eur: 0,
  calls_today: 0,
  free_tier_only: true,
};

describe("UsageWidget", () => {
  it("says paid AI is off when both limits are zero", () => {
    render(<UsageWidget usage={FREE} />);

    expect(screen.getByText(/Free tier only: paid AI is off/)).toBeTruthy();
    expect(screen.getByText(/€0\.00 today/)).toBeTruthy();
    expect(screen.getByText(/€0\.00 this month/)).toBeTruthy();
    expect(screen.getByText(/0 AI calls today/)).toBeTruthy();
  });

  it("shows the limits when paid AI is allowed", () => {
    render(
      <UsageWidget
        usage={{
          ...FREE,
          free_tier_only: false,
          daily_limit_eur: 1.5,
          monthly_limit_eur: 20,
          spent_today_eur: 0.0123,
          spent_month_eur: 4.2,
          calls_today: 7,
        }}
      />,
    );

    expect(
      screen.getByText(/Limits: €1\.50 a day, €20\.00 a month/),
    ).toBeTruthy();
    expect(screen.getByText(/€0\.0123 today/)).toBeTruthy();
    expect(screen.getByText(/€4\.20 this month/)).toBeTruthy();
    expect(screen.getByText(/7 AI calls today/)).toBeTruthy();
    expect(screen.queryByText(/Free tier only/)).toBeNull();
  });

  it("uses the singular for exactly one call", () => {
    render(<UsageWidget usage={{ ...FREE, calls_today: 1 }} />);

    expect(screen.getByText(/1 AI call today/)).toBeTruthy();
  });

  it("links to Settings to manage the budget", () => {
    render(<UsageWidget usage={FREE} />);

    expect(
      screen.getByRole("link", { name: "Manage" }).getAttribute("href"),
    ).toBe("/settings");
  });
});
