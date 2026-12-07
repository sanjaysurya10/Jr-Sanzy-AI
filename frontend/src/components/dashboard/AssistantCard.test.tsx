import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AssistantCard } from "@/components/dashboard/AssistantCard";
import { apiFetch } from "@/lib/api/client";
import { renderWithQuery } from "@/test/helpers";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const request = vi.mocked(apiFetch);

function sendCommand(command: string): void {
  fireEvent.change(screen.getByLabelText("Command"), { target: { value: command } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
}

afterEach(() => {
  vi.resetAllMocks();
  vi.unstubAllGlobals();
});

describe("AssistantCard", () => {
  it("sends a typed command, shows the reply and can undo it", async () => {
    request.mockResolvedValueOnce({
      reply_text: "Added a normal priority task: buy milk.",
      reply_detail: null,
      intent: "add_task",
      action_id: "action-1",
    });
    request.mockResolvedValueOnce({ reply_text: "Removed the task: buy milk." });
    renderWithQuery(<AssistantCard />);

    sendCommand("add task buy milk");
    await screen.findByText("Added a normal priority task: buy milk.");
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));

    await screen.findByText("Removed the task: buy milk.");
    const [path, options] = request.mock.calls[0] ?? [];
    expect(path).toBe("/api/v1/assistant/message");
    expect(options?.body).toBe(JSON.stringify({ text: "add task buy milk", channel: "text" }));
    expect(new Headers(options?.headers).get("Idempotency-Key")).toBeTruthy();
    expect(request.mock.calls[1]?.[0]).toBe("/api/v1/assistant/undo/action-1");
  });

  it("points to keyboard dictation when the browser has no speech recognition", () => {
    renderWithQuery(<AssistantCard />);

    fireEvent.click(screen.getByRole("button", { name: "Speak a command" }));

    expect(screen.getByText(/microphone key on your keyboard/)).toBeDefined();
    expect(document.activeElement).toBe(screen.getByLabelText("Command"));
  });

  it("sends what the microphone heard on the pwa_mic channel", async () => {
    class FakeRecognition {
      lang = "";
      interimResults = false;
      onresult: ((event: { results: { transcript: string }[][] }) => void) | null = null;
      onerror = null;
      onend: (() => void) | null = null;
      start(): void {
        this.onresult?.({ results: [[{ transcript: "what's on today" }]] });
        this.onend?.();
      }
      stop(): void {}
    }
    vi.stubGlobal("SpeechRecognition", FakeRecognition);
    request.mockResolvedValue({
      reply_text: "Nothing urgent today.",
      reply_detail: null,
      intent: "list_today",
      action_id: null,
    });
    renderWithQuery(<AssistantCard />);

    fireEvent.click(screen.getByRole("button", { name: "Speak a command" }));

    await waitFor(() => expect(screen.getByText("Nothing urgent today.")).toBeDefined());
    expect(request.mock.calls[0]?.[1]?.body).toContain("pwa_mic");
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });
});
