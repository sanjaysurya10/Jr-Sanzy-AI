import { useCallback, useEffect, useState } from "react";

import { ApiError } from "@/lib/api/client";
import {
  PushPermissionError,
  describeTestResult,
  detectPushSupport,
  getCurrentSubscription,
  readPushEnvironment,
  sendTestNotification,
  subscribeToPush,
  unsubscribeFromPush,
} from "@/lib/push";

export type PushStatus =
  "checking" | "unsupported" | "needs-install" | "blocked" | "off" | "on";

export interface PushNotifications {
  status: PushStatus;
  isBusy: boolean;
  message: string | null;
  errorMessage: string | null;
  enable: () => void;
  disable: () => void;
  sendTest: () => void;
}

function toErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.code === "PUSH_NOT_CONFIGURED") {
    return "Push notifications are not set up on the server yet.";
  }
  if (error instanceof ApiError) {
    return error.message;
  }
  return "Something went wrong. Try again.";
}

async function readInitialStatus(): Promise<PushStatus> {
  const support = detectPushSupport(readPushEnvironment());
  if (support !== "supported") {
    return support;
  }
  if (Notification.permission === "denied") {
    return "blocked";
  }
  try {
    return (await getCurrentSubscription()) === null ? "off" : "on";
  } catch {
    return "off";
  }
}

export function usePushNotifications(): PushNotifications {
  const [status, setStatus] = useState<PushStatus>("checking");
  const [isBusy, setIsBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    let isActive = true;
    void readInitialStatus().then((initialStatus) => {
      if (isActive) {
        setStatus(initialStatus);
      }
    });
    return () => {
      isActive = false;
    };
  }, []);

  const run = useCallback(
    async (action: () => Promise<void>): Promise<void> => {
      setIsBusy(true);
      setMessage(null);
      setErrorMessage(null);
      try {
        await action();
      } catch (error) {
        if (error instanceof PushPermissionError) {
          setStatus(error.permission === "denied" ? "blocked" : "off");
        } else {
          setErrorMessage(toErrorMessage(error));
        }
      } finally {
        setIsBusy(false);
      }
    },
    [],
  );

  // `enable` starts the permission request synchronously, inside the tap that called it.
  const enable = useCallback(() => {
    void run(async () => {
      await subscribeToPush();
      setStatus("on");
    });
  }, [run]);

  const disable = useCallback(() => {
    void run(async () => {
      await unsubscribeFromPush();
      setStatus("off");
    });
  }, [run]);

  const sendTest = useCallback(() => {
    void run(async () => {
      const result = await sendTestNotification();
      setMessage(describeTestResult(result));
      if (result.removed > 0) {
        setStatus("off");
      }
    });
  }, [run]);

  return { status, isBusy, message, errorMessage, enable, disable, sendTest };
}
