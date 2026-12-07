import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DecisionsView } from "@/components/decisions/DecisionsView";
import { InboxView } from "@/components/inbox/InboxView";
import { GmailSection } from "@/components/settings/GmailSection";
import { JobPreferences } from "@/components/settings/JobPreferences";
import { apiFetch } from "@/lib/api/client";
import { renderWithQuery } from "@/test/helpers";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const request = vi.mocked(apiFetch);
const DECISION = {
  id: "d-1",
  type: "add_task_from_email",
  title: "Apply to Acme",
  rationale: "Python role",
  payload: { title: "Apply to Acme", priority: "high", due_at: null },
  source: "email_triage",
  status: "pending",
  expires_at: "2030-01-08T00:00:00Z",
  decided_at: null,
  created_at: "2030-01-01T00:00:00Z",
};

function bodyOf(path: string): unknown {
  const call = request.mock.calls.find(([called]) => called === path);
  return JSON.parse(String(call?.[1]?.body));
}

afterEach(() => vi.resetAllMocks());

describe("Gmail screens", () => {
  it("edits then approves a decision, and rejects one", async () => {
    request.mockImplementation((_path, options) =>
      Promise.resolve(options?.method ? DECISION : { items: [DECISION], pending_count: 1 }),
    );
    renderWithQuery(<DecisionsView />);

    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Task title"), { target: { value: "Apply tonight" } });
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await vi.waitFor(() =>
      expect(bodyOf("/api/v1/decisions/d-1/approve")).toEqual({
        payload: { title: "Apply tonight", priority: "high", due_at: null },
      }),
    );
    await vi.waitFor(() =>
      expect(screen.getByRole("button", { name: "Reject" })).toHaveProperty("disabled", false),
    );
    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    await vi.waitFor(() => expect(bodyOf("/api/v1/decisions/d-1/reject")).toEqual({}));
  });

  it("labels rule-scored emails and checks for new ones", async () => {
    const email = {
      id: "e-1",
      sender: "pat@acme.example",
      subject: "Interview",
      received_at: "2030-01-01T09:00:00Z",
      snippet: "Tuesday?",
      category: "interview",
      relevance: 60,
      reasons: [],
      triage_status: "unscored",
      user_label: null,
      decision_id: null,
    };
    request.mockImplementation((path, options) => {
      if (options?.method) return Promise.resolve({ fetched: 1, stored: 1, decisions: 0 });
      return Promise.resolve(
        path.includes("integrations") ? { status: "connected" } : { items: [email] },
      );
    });
    renderWithQuery(<InboxView />);

    await screen.findByText(/rules only/);
    fireEvent.click(await screen.findByRole("button", { name: "Check now" }));
    await screen.findByText("1 new, 0 waiting for approval.");
  });

  it("offers to reconnect and can disconnect", async () => {
    request.mockResolvedValue({ status: "needs_reconnect", last_sync_at: null });
    renderWithQuery(<GmailSection />);

    await screen.findByRole("button", { name: "Connect Gmail" });
    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }));
    await vi.waitFor(() =>
      expect(request).toHaveBeenCalledWith("/api/v1/integrations/gmail", { method: "DELETE" }),
    );
  });

  it("saves job preferences as lists", async () => {
    request.mockResolvedValue({
      calorie_target: null,
      protein_target_g: null,
      career_profile: {},
      email_filters: {},
      relevance_threshold: 70,
    });
    renderWithQuery(<JobPreferences />);

    fireEvent.change(await screen.findByLabelText("Skills"), {
      target: { value: "Python, SQL," },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save preferences" }));
    await screen.findByText("Saved.");
    const patch = request.mock.calls.find(([, options]) => options?.method === "PATCH");
    expect(JSON.parse(String(patch?.[1]?.body))).toMatchObject({
      career_profile: { skills: ["Python", "SQL"] },
      relevance_threshold: 70,
    });
  });
});
