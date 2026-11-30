import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BudgetForm } from "@/components/settings/BudgetForm";
import { ApiError, apiFetch } from "@/lib/api/client";
import { renderWithQuery } from "@/test/helpers";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const apiFetchMock = vi.mocked(apiFetch);

function dailyInput(): HTMLInputElement {
  return screen.getByLabelText("Daily limit") as HTMLInputElement;
}

function monthlyInput(): HTMLInputElement {
  return screen.getByLabelText("Monthly limit") as HTMLInputElement;
}

function saveButton(): HTMLButtonElement {
  return screen.getByRole("button", {
    name: "Save limits",
  }) as HTMLButtonElement;
}

describe("BudgetForm", () => {
  beforeEach(() => {
    apiFetchMock.mockReset();
  });

  it("starts with the current limits and nothing to save", () => {
    renderWithQuery(<BudgetForm dailyLimitEur={0} monthlyLimitEur={5} />);

    expect(dailyInput().value).toBe("0");
    expect(monthlyInput().value).toBe("5");
    expect(saveButton().disabled).toBe(true);
  });

  it("explains that zero means free tier only and to set a provider-side cap", () => {
    renderWithQuery(<BudgetForm dailyLimitEur={0} monthlyLimitEur={0} />);

    expect(screen.getByText(/0 means only free-tier AI runs/)).toBeTruthy();
    expect(
      screen.getByText(/hard spending limit in the provider/),
    ).toBeTruthy();
  });

  it("sends both limits as text so no precision is lost, then confirms", async () => {
    apiFetchMock.mockResolvedValue({
      daily_limit_eur: 1.5,
      monthly_limit_eur: 15,
    });
    renderWithQuery(<BudgetForm dailyLimitEur={0} monthlyLimitEur={0} />);

    fireEvent.change(dailyInput(), { target: { value: "1.50" } });
    fireEvent.change(monthlyInput(), { target: { value: "15" } });
    expect(saveButton().disabled).toBe(false);
    fireEvent.click(saveButton());

    await waitFor(() => expect(apiFetchMock).toHaveBeenCalled());
    expect(apiFetchMock).toHaveBeenCalledWith("/api/v1/settings/budget", {
      method: "PATCH",
      body: JSON.stringify({
        daily_limit_eur: "1.50",
        monthly_limit_eur: "15",
      }),
    });
    expect((await screen.findByRole("status")).textContent).toBe(
      "Limits saved.",
    );
  });

  it("shows the server's explanation when a change is refused", async () => {
    apiFetchMock.mockRejectedValue(
      new ApiError(
        422,
        "VALIDATION_ERROR",
        "The daily limit cannot be higher than the monthly limit",
      ),
    );
    renderWithQuery(<BudgetForm dailyLimitEur={0} monthlyLimitEur={0} />);

    fireEvent.change(dailyInput(), { target: { value: "9" } });
    fireEvent.click(saveButton());

    expect((await screen.findByRole("alert")).textContent).toContain(
      "cannot be higher",
    );
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("does not allow negative numbers in the browser", () => {
    renderWithQuery(<BudgetForm dailyLimitEur={0} monthlyLimitEur={0} />);

    expect(dailyInput().min).toBe("0");
    expect(monthlyInput().min).toBe("0");
    expect(dailyInput().step).toBe("0.01");
  });
});
