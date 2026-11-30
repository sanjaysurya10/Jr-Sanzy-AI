import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationToggle } from "@/components/settings/NotificationToggle";
import { ApiError } from "@/lib/api/client";
import {
  PushPermissionError,
  getCurrentSubscription,
  readPushEnvironment,
  sendTestNotification,
  subscribeToPush,
  unsubscribeFromPush,
  type PushEnvironment,
} from "@/lib/push";

vi.mock("@/lib/push", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/push")>()),
  readPushEnvironment: vi.fn(),
  getCurrentSubscription: vi.fn(),
  subscribeToPush: vi.fn(),
  unsubscribeFromPush: vi.fn(),
  sendTestNotification: vi.fn(),
}));

const SUPPORTED: PushEnvironment = {
  hasServiceWorker: true,
  hasPushManager: true,
  hasNotification: true,
  isIos: false,
  isStandalone: false,
};

const readEnvironment = vi.mocked(readPushEnvironment);
const currentSubscription = vi.mocked(getCurrentSubscription);
const subscribe = vi.mocked(subscribeToPush);
const unsubscribe = vi.mocked(unsubscribeFromPush);
const sendTest = vi.mocked(sendTestNotification);

function setNotificationPermission(permission: NotificationPermission): void {
  vi.stubGlobal("Notification", { permission });
}

async function renderAsOff(): Promise<void> {
  render(<NotificationToggle />);
  await screen.findByRole("button", { name: "Enable notifications" });
}

async function renderAsOn(): Promise<void> {
  currentSubscription.mockResolvedValue({} as PushSubscription);
  render(<NotificationToggle />);
  await screen.findByRole("button", { name: "Send test" });
}

describe("NotificationToggle", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    readEnvironment.mockReturnValue(SUPPORTED);
    currentSubscription.mockResolvedValue(null);
    setNotificationPermission("default");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows a checking state first, then the enable button", async () => {
    render(<NotificationToggle />);

    expect(screen.getByText("Checking this device…")).toBeTruthy();
    expect(
      await screen.findByRole("button", { name: "Enable notifications" }),
    ).toBeTruthy();
  });

  it("says so when the browser has no push support", async () => {
    readEnvironment.mockReturnValue({ ...SUPPORTED, hasPushManager: false });

    render(<NotificationToggle />);

    expect(
      await screen.findByText(/does not support push notifications/),
    ).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("explains how to install on iPhone instead of offering a button that cannot work", async () => {
    readEnvironment.mockReturnValue({
      ...SUPPORTED,
      isIos: true,
      hasPushManager: false,
    });

    render(<NotificationToggle />);

    expect(await screen.findByText(/Add to Home Screen/)).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Enable notifications" }),
    ).toBeNull();
  });

  it("explains how to unblock when notifications are denied", async () => {
    setNotificationPermission("denied");

    render(<NotificationToggle />);

    expect(await screen.findByText(/blocked for Jr Sanzy/)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows send-test and turn-off when this device is already subscribed", async () => {
    await renderAsOn();

    expect(
      screen.getByText("Notifications are on for this device."),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Turn off" })).toBeTruthy();
  });

  it("turns on after a tap", async () => {
    subscribe.mockResolvedValue(undefined);
    await renderAsOff();

    fireEvent.click(
      screen.getByRole("button", { name: "Enable notifications" }),
    );

    expect(
      await screen.findByText("Notifications are on for this device."),
    ).toBeTruthy();
    expect(subscribe).toHaveBeenCalledOnce();
  });

  it("only asks for permission after the tap, never on load", async () => {
    await renderAsOff();

    expect(subscribe).not.toHaveBeenCalled();
  });

  it("switches to the blocked message when the user denies permission", async () => {
    subscribe.mockRejectedValue(new PushPermissionError("denied"));
    await renderAsOff();

    fireEvent.click(
      screen.getByRole("button", { name: "Enable notifications" }),
    );

    expect(await screen.findByText(/blocked for Jr Sanzy/)).toBeTruthy();
  });

  it("stays off, without an error, when the user dismisses the prompt", async () => {
    subscribe.mockRejectedValue(new PushPermissionError("default"));
    await renderAsOff();

    fireEvent.click(
      screen.getByRole("button", { name: "Enable notifications" }),
    );

    await waitFor(() => expect(subscribe).toHaveBeenCalled());
    expect(
      screen.getByRole("button", { name: "Enable notifications" }),
    ).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("explains when the server has no VAPID keys", async () => {
    subscribe.mockRejectedValue(
      new ApiError(503, "PUSH_NOT_CONFIGURED", "not set up"),
    );
    await renderAsOff();

    fireEvent.click(
      screen.getByRole("button", { name: "Enable notifications" }),
    );

    expect((await screen.findByRole("alert")).textContent).toContain(
      "not set up on the server",
    );
  });

  it("shows other errors without leaving the page", async () => {
    subscribe.mockRejectedValue(new Error("boom"));
    await renderAsOff();

    fireEvent.click(
      screen.getByRole("button", { name: "Enable notifications" }),
    );

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Something went wrong",
    );
  });

  it("disables the buttons while a request is running", async () => {
    let finish: () => void = () => undefined;
    subscribe.mockReturnValue(
      new Promise<void>((resolve) => (finish = resolve)),
    );
    await renderAsOff();

    fireEvent.click(
      screen.getByRole("button", { name: "Enable notifications" }),
    );

    await waitFor(() =>
      expect(
        (
          screen.getByRole("button", {
            name: "Enable notifications",
          }) as HTMLButtonElement
        ).disabled,
      ).toBe(true),
    );
    finish();
  });

  it("sends a test and reports the result", async () => {
    sendTest.mockResolvedValue({ delivered: 1, failed: 0, removed: 0 });
    await renderAsOn();

    fireEvent.click(screen.getByRole("button", { name: "Send test" }));

    expect((await screen.findByRole("status")).textContent).toContain(
      "Test sent",
    );
  });

  it("goes back to off when the server says this device is gone", async () => {
    sendTest.mockResolvedValue({ delivered: 0, failed: 0, removed: 1 });
    await renderAsOn();

    fireEvent.click(screen.getByRole("button", { name: "Send test" }));

    expect(
      await screen.findByRole("button", { name: "Enable notifications" }),
    ).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain(
      "no longer registered",
    );
  });

  it("turns off after a tap", async () => {
    unsubscribe.mockResolvedValue(undefined);
    await renderAsOn();

    fireEvent.click(screen.getByRole("button", { name: "Turn off" }));

    expect(
      await screen.findByRole("button", { name: "Enable notifications" }),
    ).toBeTruthy();
    expect(unsubscribe).toHaveBeenCalledOnce();
  });
});
