import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DataSection } from "@/components/settings/DataSection";

vi.mock("@/components/auth/AuthProvider", () => ({ useAuth: () => ({ signOut: vi.fn() }) }));
vi.mock("@/hooks/useAccount", () => ({
  useExportData: () => ({ mutate: vi.fn(), isPending: false, error: null }),
  useDeleteAccount: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}));

describe("DataSection", () => {
  it("only allows deleting after the word is typed", () => {
    render(<DataSection />);
    const button = screen.getByRole("button", { name: "Delete my data" });

    expect(button).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "DELETE" } });
    expect(button).toHaveProperty("disabled", false);
  });
});
