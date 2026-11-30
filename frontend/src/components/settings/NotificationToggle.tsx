"use client";

import type { ReactNode } from "react";

import { Card } from "@/components/ui/Card";
import { usePushNotifications } from "@/hooks/usePushNotifications";

const PRIMARY_BUTTON_CLASSES =
  "min-h-11 rounded-md bg-accent px-4 text-sm font-semibold text-background disabled:opacity-60";
const SECONDARY_BUTTON_CLASSES =
  "min-h-11 rounded-md border border-border px-4 text-sm font-medium disabled:opacity-60";

export function NotificationToggle() {
  const { status, isBusy, message, errorMessage, enable, disable, sendTest } =
    usePushNotifications();

  let content: ReactNode;
  switch (status) {
    case "checking":
      content = <p className="text-sm text-muted">Checking this device…</p>;
      break;
    case "unsupported":
      content = (
        <p className="text-sm">
          This browser does not support push notifications.
        </p>
      );
      break;
    case "needs-install":
      content = (
        <div className="text-sm">
          <p>
            On iPhone, notifications work once Jr Sanzy is installed on your
            Home Screen.
          </p>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-muted">
            <li>Open this page in Safari and tap the Share button.</li>
            <li>Choose Add to Home Screen, then Add.</li>
            <li>Open Jr Sanzy from its icon and come back to Settings.</li>
          </ol>
        </div>
      );
      break;
    case "blocked":
      content = (
        <p className="text-sm">
          Notifications are blocked for Jr Sanzy. Allow them in your device or
          browser settings, then reload this page.
        </p>
      );
      break;
    case "off":
      content = (
        <div className="flex flex-col items-start gap-2">
          <p className="text-sm text-muted">
            Notifications are off on this device.
          </p>
          <button
            type="button"
            onClick={enable}
            disabled={isBusy}
            className={PRIMARY_BUTTON_CLASSES}
          >
            Enable notifications
          </button>
        </div>
      );
      break;
    case "on":
      content = (
        <div className="flex flex-col items-start gap-2">
          <p className="text-sm">Notifications are on for this device.</p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={sendTest}
              disabled={isBusy}
              className={PRIMARY_BUTTON_CLASSES}
            >
              Send test
            </button>
            <button
              type="button"
              onClick={disable}
              disabled={isBusy}
              className={SECONDARY_BUTTON_CLASSES}
            >
              Turn off
            </button>
          </div>
        </div>
      );
      break;
  }

  return (
    <Card title="Notifications" titleId="notifications-title">
      {content}
      {message !== null ? (
        <p role="status" className="mt-3 text-sm">
          {message}
        </p>
      ) : null}
      {errorMessage !== null ? (
        <p role="alert" className="mt-3 text-sm text-red-700 dark:text-red-300">
          {errorMessage}
        </p>
      ) : null}
    </Card>
  );
}
