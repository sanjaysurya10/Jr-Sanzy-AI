import { fireEvent, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { UsageTable } from "@/components/settings/UsageTable";
import { ApiError, apiFetch } from "@/lib/api/client";
import { makeUsageRow, renderWithQuery } from "@/test/helpers";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const apiFetchMock = vi.mocked(apiFetch);

function bodyRows(): HTMLElement[] {
  return screen.getAllByRole("row").slice(1);
}

describe("UsageTable", () => {
  beforeEach(() => {
    apiFetchMock.mockReset();
  });

  it("says so when there are no AI calls yet", async () => {
    apiFetchMock.mockResolvedValue({ items: [], next_cursor: null });
    renderWithQuery(<UsageTable />);

    expect(await screen.findByText("No AI calls yet.")).toBeTruthy();
  });

  it("shows task, model, status, tokens and cost for each call", async () => {
    apiFetchMock.mockResolvedValue({
      items: [
        makeUsageRow({
          input_tokens: 100,
          output_tokens: 50,
          actual_cost_eur: 0.002,
        }),
      ],
      next_cursor: null,
    });
    renderWithQuery(<UsageTable />);

    const row = (await screen.findAllByRole("row"))[1];
    expect(within(row).getByText("Briefing")).toBeTruthy();
    expect(
      within(row).getByText("gemini / gemini-3.5-flash-lite"),
    ).toBeTruthy();
    expect(within(row).getByText("OK")).toBeTruthy();
    expect(within(row).getByText("150")).toBeTruthy();
    expect(within(row).getByText("€0.002")).toBeTruthy();
  });

  it("falls back to the estimate when the actual cost is unknown", async () => {
    apiFetchMock.mockResolvedValue({
      items: [
        makeUsageRow({
          status: "error",
          actual_cost_eur: null,
          estimated_cost_eur: 0.3,
        }),
      ],
      next_cursor: null,
    });
    renderWithQuery(<UsageTable />);

    expect(await screen.findByText("€0.30")).toBeTruthy();
  });

  it("labels failed and blocked calls and shows their reason", async () => {
    apiFetchMock.mockResolvedValue({
      items: [
        makeUsageRow({ id: "a", status: "error", error_code: "HTTP_429" }),
        makeUsageRow({
          id: "b",
          status: "blocked",
          error_code: "BUDGET_EXCEEDED",
        }),
      ],
      next_cursor: null,
    });
    renderWithQuery(<UsageTable />);

    await screen.findAllByRole("row");
    const [failed, blocked] = bodyRows();
    expect(failed.textContent).toContain("Failed");
    expect(failed.textContent).toContain("(HTTP_429)");
    expect(blocked.textContent).toContain("Blocked");
    expect(blocked.textContent).toContain("(BUDGET_EXCEEDED)");
  });

  it("does not print a model name for attempts that never reached a provider", async () => {
    apiFetchMock.mockResolvedValue({
      items: [
        makeUsageRow({ provider: "none", model: "none", status: "blocked" }),
      ],
      next_cursor: null,
    });
    renderWithQuery(<UsageTable />);

    await screen.findAllByRole("row");
    expect(bodyRows()[0].textContent).not.toContain("none / none");
  });

  it("loads the next page when asked", async () => {
    apiFetchMock
      .mockResolvedValueOnce({
        items: [makeUsageRow({ id: "first" })],
        next_cursor: "abc",
      })
      .mockResolvedValueOnce({
        items: [makeUsageRow({ id: "second", task: "food_estimate" })],
        next_cursor: null,
      });
    renderWithQuery(<UsageTable />);

    fireEvent.click(await screen.findByRole("button", { name: "Load more" }));

    expect(await screen.findByText("Food estimate")).toBeTruthy();
    expect(apiFetchMock.mock.calls[1][0]).toContain("cursor=abc");
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("offers a retry when the log cannot be loaded", async () => {
    apiFetchMock.mockRejectedValue(new ApiError(500, "INTERNAL", "boom"));
    renderWithQuery(<UsageTable />);

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Could not load the AI call log",
    );
    expect(screen.getByRole("button", { name: "Retry" })).toBeTruthy();
  });
});
