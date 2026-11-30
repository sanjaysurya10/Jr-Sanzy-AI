import { apiFetch } from "@/lib/api/client";
import type {
  PushSubscribeRequest,
  PushTestResult,
  VapidPublicKeyRead,
} from "@/lib/api/types";

export type PushSupport = "supported" | "needs-install" | "unsupported";

export interface PushEnvironment {
  hasServiceWorker: boolean;
  hasPushManager: boolean;
  hasNotification: boolean;
  isIos: boolean;
  isStandalone: boolean;
}

export function detectPushSupport(environment: PushEnvironment): PushSupport {
  // On iOS, push only exists for an app installed to the Home Screen; Safari hides the
  // APIs in a normal tab, so the missing APIs there mean "install first", not "unsupported".
  if (environment.isIos && !environment.isStandalone) {
    return "needs-install";
  }
  if (
    !environment.hasServiceWorker ||
    !environment.hasPushManager ||
    !environment.hasNotification
  ) {
    return "unsupported";
  }
  return "supported";
}

interface NavigatorWithStandalone extends Navigator {
  standalone?: boolean;
}

export function readPushEnvironment(): PushEnvironment {
  const isIpadOs =
    navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;
  return {
    hasServiceWorker: "serviceWorker" in navigator,
    hasPushManager: "PushManager" in window,
    hasNotification: "Notification" in window,
    isIos: /iPad|iPhone|iPod/.test(navigator.userAgent) || isIpadOs,
    isStandalone:
      window.matchMedia("(display-mode: standalone)").matches ||
      (navigator as NavigatorWithStandalone).standalone === true,
  };
}

export function urlBase64ToUint8Array(
  base64Url: string,
): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64Url.length % 4)) % 4);
  const raw = atob((base64Url + padding).replace(/-/g, "+").replace(/_/g, "/"));
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let index = 0; index < raw.length; index += 1) {
    bytes[index] = raw.charCodeAt(index);
  }
  return bytes;
}

export function subscriptionToRequest(
  subscription: PushSubscription,
): PushSubscribeRequest {
  const { endpoint, keys } = subscription.toJSON();
  if (!endpoint || !keys?.p256dh || !keys.auth) {
    throw new Error("The browser returned an incomplete push subscription");
  }
  return { endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth } };
}

export class PushPermissionError extends Error {
  readonly permission: NotificationPermission;

  constructor(permission: NotificationPermission) {
    super(`Notification permission was ${permission}`);
    this.name = "PushPermissionError";
    this.permission = permission;
  }
}

async function getRegistration(): Promise<ServiceWorkerRegistration> {
  // register() is idempotent; it makes sure the worker exists before waiting for it.
  await navigator.serviceWorker.register("/sw.js");
  return navigator.serviceWorker.ready;
}

export async function getCurrentSubscription(): Promise<PushSubscription | null> {
  const registration = await getRegistration();
  return registration.pushManager.getSubscription();
}

// Must be called directly from a tap: iOS only shows the permission prompt for a user gesture,
// so requestPermission() is the first thing that runs (FR-NOTIF-1).
export async function subscribeToPush(): Promise<void> {
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    throw new PushPermissionError(permission);
  }
  const registration = await getRegistration();
  const { public_key: publicKey } = await apiFetch<VapidPublicKeyRead>(
    "/api/v1/push/vapid-public-key",
  );
  const subscription =
    (await registration.pushManager.getSubscription()) ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey),
    }));
  await apiFetch<unknown>("/api/v1/push/subscribe", {
    method: "POST",
    body: JSON.stringify(subscriptionToRequest(subscription)),
  });
}

export async function unsubscribeFromPush(): Promise<void> {
  const subscription = await getCurrentSubscription();
  if (subscription === null) {
    return;
  }
  await apiFetch<unknown>("/api/v1/push/subscribe", {
    method: "DELETE",
    body: JSON.stringify({ endpoint: subscription.endpoint }),
  });
  await subscription.unsubscribe();
}

export function sendTestNotification(): Promise<PushTestResult> {
  return apiFetch<PushTestResult>("/api/v1/push/test", { method: "POST" });
}

export function describeTestResult(result: PushTestResult): string {
  if (result.delivered > 0) {
    return "Test sent. It should arrive in a few seconds.";
  }
  if (result.removed > 0) {
    return "This device was no longer registered. Turn notifications off and on again.";
  }
  if (result.failed > 0) {
    return "The push service could not deliver the test. Try again in a moment.";
  }
  return "No device is registered for notifications yet.";
}
