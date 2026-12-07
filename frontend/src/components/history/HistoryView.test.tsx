import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { HistoryView } from "@/components/history/HistoryView";

vi.mock("@/hooks/useAccount", () => ({
  useActivity: () => ({
    data: {
      total: 1,
      items: [
        {
          id: "1",
          actor: "user",
          action: "task.created",
          details: { title: "Send CV" },
          created_at: "2026-12-07T09:00:00Z",
        },
      ],
    },
    error: null,
  }),
  useJobRuns: () => ({
    data: {
      items: [{ job_name: "email-sync", status: "success", started_at: "2026-12-07T09:00:00Z" }],
    },
  }),
}));

describe("HistoryView", () => {
  it("lists activity and the last job runs", () => {
    render(<HistoryView />);

    expect(screen.getByText(/Created “Send CV”/)).toBeTruthy();
    expect(screen.getByText("email-sync")).toBeTruthy();
  });
});
