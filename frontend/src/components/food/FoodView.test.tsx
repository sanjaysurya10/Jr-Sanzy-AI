import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FoodView } from "@/components/food/FoodView";
import { NutritionTargets } from "@/components/settings/NutritionTargets";
import { apiFetch } from "@/lib/api/client";
import { renderWithQuery } from "@/test/helpers";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const request = vi.mocked(apiFetch);
const TOTALS = { calories_kcal: 200, protein_g: 6, carbs_g: 30, fat_g: 4 };
const ENTRY = {
  id: "food-1",
  eaten_at: "2030-01-01T09:00:00Z",
  source: "photo",
  note: null,
  items: [{ name: "toast", estimated_quantity_g: 80, confidence: 0.8, ...TOTALS }],
  totals: TOTALS,
};
const SUMMARY = { date: "2030-01-01", totals: TOTALS, calorie_target: 2200, protein_target_g: null };

function bodyOf(method: string): unknown {
  const call = request.mock.calls.find(([, options]) => options?.method === method);
  return JSON.parse(String(call?.[1]?.body));
}

afterEach(() => vi.resetAllMocks());

describe("FoodView", () => {
  it("lists, adds, edits and deletes entries", async () => {
    request.mockImplementation((path, options) => {
      if (options?.method) return Promise.resolve(ENTRY);
      return Promise.resolve(path.includes("summary") ? SUMMARY : { items: [ENTRY] });
    });
    renderWithQuery(<FoodView />);

    await screen.findByText("toast");
    await screen.findByText("200 / 2,200 kcal");
    fireEvent.click(screen.getByRole("button", { name: "Add food" }));
    fireEvent.change(screen.getByLabelText("Food"), { target: { value: "apple" } });
    fireEvent.change(screen.getByLabelText("Calories"), { target: { value: "95" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await vi.waitFor(() =>
      expect(bodyOf("POST")).toMatchObject({ items: [{ name: "apple", calories_kcal: 95 }] }),
    );

    fireEvent.click(await screen.findByRole("button", { name: "Edit toast" }));
    fireEvent.change(screen.getByLabelText("Calories"), { target: { value: "250" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await vi.waitFor(() =>
      expect(bodyOf("PATCH")).toMatchObject({ items: [{ calories_kcal: 250 }] }),
    );

    fireEvent.click(await screen.findByRole("button", { name: "Delete toast" }));
    await vi.waitFor(() =>
      expect(request).toHaveBeenCalledWith("/api/v1/food/food-1", { method: "DELETE" }),
    );
  });

  it("saves nutrition targets, clearing an empty one", async () => {
    const settings = { calorie_target: 2200, protein_target_g: null };
    request.mockResolvedValue(settings);
    renderWithQuery(<NutritionTargets />);

    fireEvent.click(await screen.findByRole("button", { name: "Save targets" }));

    await screen.findByText("Saved.");
    expect(bodyOf("PATCH")).toEqual(settings);
  });
});
