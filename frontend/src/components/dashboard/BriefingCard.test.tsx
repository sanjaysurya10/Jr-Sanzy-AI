import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { BriefingCard } from "@/components/dashboard/BriefingCard";

const BRIEFING = {
  local_date: "2026-12-07",
  headline: "Two tasks due today.",
  bullets: ["First bullet", "Second bullet"],
  full_text: "The long version.",
  source: "ai" as const,
  version: 1,
  created_at: "2026-12-07T08:00:00Z",
};

describe("BriefingCard", () => {
  it("shows the headline and bullets, and the full text on request", () => {
    render(<BriefingCard briefing={BRIEFING} onGenerate={vi.fn()} isGenerating={false} />);

    expect(screen.getByText("Two tasks due today.")).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.queryByText("The long version.")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Full briefing" }));
    expect(screen.getByText("The long version.")).toBeTruthy();
  });

  it("offers to generate one when there is no briefing", () => {
    const onGenerate = vi.fn();
    render(<BriefingCard briefing={null} onGenerate={onGenerate} isGenerating={false} />);

    fireEvent.click(screen.getByRole("button", { name: "Generate now" }));

    expect(screen.getByText("No briefing yet today.")).toBeTruthy();
    expect(onGenerate).toHaveBeenCalledOnce();
  });
});
