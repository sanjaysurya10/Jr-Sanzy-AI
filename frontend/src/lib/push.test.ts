import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiFetch } from "@/lib/api/client";
import {
  PushPermissionError,
  describeTestResult,
  detectPushSupport,
  readPushEnvironment,
  subscribeToPush,
  subscriptionToRequest,
  unsubscribeFromPush,
  urlBase64ToUint8Array,
  type PushEnvironment,
} from "@/lib/push";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const apiFetchMock = vi.mocked(apiFetch);

const FULL_SUPPORT: PushEnvironment = {
  hasServiceWorker: true,
  hasPushManager: true,
  hasNotification: true,
  isIos: false,
  isStandalone: false,
};

function toBase64Url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

describe("urlBase64ToUint8Array", () => {
  it("decodes url-safe base64 without padding", () => {
    expect(Array.from(urlBase64ToUint8Array("AQID"))).toEqual([1, 2, 3]);
    expect(Array.from(urlBase64ToUint8Array("AQI"))).toEqual([1, 2]);
    expect(Array.from(urlBase64ToUint8Array("AQ"))).toEqual([1]);
  });

  it("handles the url-safe alphabet", () => {
    expect(Array.from(urlBase64ToUint8Array("-_--"))).toEqual([
      0xfb, 0xff, 0xbe,
    ]);
  });

  it("round-trips a VAPID-sized key (65 bytes starting with 0x04)", () => {
    const key = Uint8Array.from({ length: 65 }, (_, index) =>
      index === 0 ? 4 : (index * 7) % 256,
    );

    const decoded = urlBase64ToUint8Array(toBase64Url(key));

    expect(decoded).toHaveLength(65);
    expect(Array.from(decoded)).toEqual(Array.from(key));
  });
});

describe("detectPushSupport", () => {
  it("supports a normal browser with all three APIs", () => {
    expect(detectPushSupport(FULL_SUPPORT)).toBe("supported");
  });

  it.each(["hasServiceWorker", "hasPushManager", "hasNotification"] as const)(
    "is unsupported when %s is missing",
    (missing) => {
      expect(detectPushSupport({ ...FULL_SUPPORT, [missing]: false })).toBe(
        "unsupported",
      );
    },
  );

  it("asks iPhone users to install first, even though Safari hides the push APIs", () => {
    const safariTab = {
      ...FULL_SUPPORT,
      isIos: true,
      hasPushManager: false,
      hasNotification: false,
    };

    expect(detectPushSupport(safariTab)).toBe("needs-install");
  });

  it("supports an installed iPhone app", () => {
    expect(
      detectPushSupport({ ...FULL_SUPPORT, isIos: true, isStandalone: true }),
    ).toBe("supported");
  });
});

describe("readPushEnvironment", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function stubBrowser(options: {
    userAgent: string;
    platform?: string;
    maxTouchPoints?: number;
    displayModeStandalone?: boolean;
    navigatorStandalone?: boolean;
    withPush?: boolean;
  }): void {
    vi.stubGlobal("navigator", {
      userAgent: options.userAgent,
      platform: options.platform ?? "",
      maxTouchPoints: options.maxTouchPoints ?? 0,
      standalone: options.navigatorStandalone,
      serviceWorker: {},
    });
    vi.stubGlobal(
      "matchMedia",
      () =>
        ({ matches: options.displayModeStandalone ?? false }) as MediaQueryList,
    );
    if (options.withPush) {
      vi.stubGlobal("PushManager", class {});
      vi.stubGlobal("Notification", class {});
    }
  }

  it("recognises an iPhone and an installed app via navigator.standalone", () => {
    stubBrowser({
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)",
      navigatorStandalone: true,
    });

    expect(readPushEnvironment()).toMatchObject({
      isIos: true,
      isStandalone: true,
    });
  });

  it("recognises iPadOS, which reports itself as a Mac with a touch screen", () => {
    stubBrowser({
      userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
      platform: "MacIntel",
      maxTouchPoints: 5,
    });

    expect(readPushEnvironment()).toMatchObject({
      isIos: true,
      isStandalone: false,
    });
  });

  it("does not mistake a desktop Mac or Windows PC for iOS", () => {
    stubBrowser({
      userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
      platform: "MacIntel",
      maxTouchPoints: 0,
      withPush: true,
    });

    expect(readPushEnvironment()).toMatchObject({
      isIos: false,
      hasServiceWorker: true,
      hasPushManager: true,
      hasNotification: true,
    });
  });

  it("recognises an installed app through the display-mode media query", () => {
    stubBrowser({
      userAgent: "Mozilla/5.0 (Linux; Android 14)",
      displayModeStandalone: true,
    });

    expect(readPushEnvironment().isStandalone).toBe(true);
  });
});

describe("subscriptionToRequest", () => {
  function fakeSubscription(json: PushSubscriptionJSON): PushSubscription {
    return { toJSON: () => json } as unknown as PushSubscription;
  }

  it("builds the API body from the browser subscription", () => {
    const request = subscriptionToRequest(
      fakeSubscription({
        endpoint: "https://fcm.googleapis.com/fcm/send/abc",
        keys: { p256dh: "key-1", auth: "key-2" },
      }),
    );

    expect(request).toEqual({
      endpoint: "https://fcm.googleapis.com/fcm/send/abc",
      keys: { p256dh: "key-1", auth: "key-2" },
    });
  });

  it.each([
    { keys: { p256dh: "a", auth: "b" } },
    { endpoint: "https://x", keys: { p256dh: "a" } },
    { endpoint: "https://x", keys: { auth: "b" } },
    { endpoint: "https://x" },
  ])("rejects an incomplete subscription %#", (json) => {
    // The browser's own type forbids these shapes, which is exactly what is being simulated.
    const incomplete = json as PushSubscriptionJSON;

    expect(() => subscriptionToRequest(fakeSubscription(incomplete))).toThrow(
      "incomplete",
    );
  });
});

describe("describeTestResult", () => {
  it.each([
    [{ delivered: 1, failed: 0, removed: 0 }, "Test sent"],
    [{ delivered: 2, failed: 1, removed: 1 }, "Test sent"],
    [{ delivered: 0, failed: 0, removed: 1 }, "no longer registered"],
    [{ delivered: 0, failed: 1, removed: 0 }, "could not deliver"],
    [{ delivered: 0, failed: 0, removed: 0 }, "No device is registered"],
  ])("explains %j", (result, expectedText) => {
    expect(describeTestResult(result)).toContain(expectedText);
  });
});

describe("subscribeToPush and unsubscribeFromPush", () => {
  const publicKeyBytes = Uint8Array.from({ length: 65 }, (_, index) =>
    index === 0 ? 4 : index,
  );
  const subscriptionJson = {
    endpoint: "https://fcm.googleapis.com/fcm/send/abc",
    keys: { p256dh: "p256dh-value", auth: "auth-value" },
  };

  let permission: NotificationPermission;
  let existingSubscription: PushSubscription | null;
  let unsubscribeSpy: ReturnType<typeof vi.fn>;
  let subscribeSpy: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    permission = "granted";
    unsubscribeSpy = vi.fn().mockResolvedValue(true);
    existingSubscription = null;
    const createdSubscription = {
      endpoint: subscriptionJson.endpoint,
      toJSON: () => subscriptionJson,
      unsubscribe: unsubscribeSpy,
    } as unknown as PushSubscription;
    subscribeSpy = vi.fn().mockResolvedValue(createdSubscription);
    const registration = {
      pushManager: {
        getSubscription: () => Promise.resolve(existingSubscription),
        subscribe: subscribeSpy,
      },
    };
    vi.stubGlobal("Notification", {
      requestPermission: () => Promise.resolve(permission),
    });
    vi.stubGlobal("navigator", {
      serviceWorker: {
        register: vi.fn().mockResolvedValue(registration),
        ready: Promise.resolve(registration),
      },
    });
    apiFetchMock.mockReset();
    apiFetchMock.mockImplementation(
      (path: string) =>
        Promise.resolve(
          path.endsWith("vapid-public-key")
            ? { public_key: toBase64Url(publicKeyBytes) }
            : {},
        ) as Promise<never>,
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("subscribes with the server's key and sends the subscription to the API", async () => {
    await subscribeToPush();

    const options = subscribeSpy.mock.calls[0][0] as {
      userVisibleOnly: boolean;
      applicationServerKey: Uint8Array;
    };
    expect(options.userVisibleOnly).toBe(true);
    expect(Array.from(options.applicationServerKey)).toEqual(
      Array.from(publicKeyBytes),
    );
    expect(apiFetchMock).toHaveBeenCalledWith("/api/v1/push/subscribe", {
      method: "POST",
      body: JSON.stringify({
        endpoint: subscriptionJson.endpoint,
        keys: subscriptionJson.keys,
      }),
    });
  });

  it("reuses an existing browser subscription instead of creating another", async () => {
    existingSubscription = {
      endpoint: subscriptionJson.endpoint,
      toJSON: () => subscriptionJson,
    } as unknown as PushSubscription;

    await subscribeToPush();

    expect(subscribeSpy).not.toHaveBeenCalled();
    expect(apiFetchMock).toHaveBeenCalledWith(
      "/api/v1/push/subscribe",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it.each(["denied", "default"] as const)(
    "stops without calling the API when permission is %s",
    async (answer) => {
      permission = answer;

      const error: unknown = await subscribeToPush().catch(
        (caught: unknown) => caught,
      );

      expect(error).toBeInstanceOf(PushPermissionError);
      expect(error).toMatchObject({ permission: answer });
      expect(apiFetchMock).not.toHaveBeenCalled();
      expect(subscribeSpy).not.toHaveBeenCalled();
    },
  );

  it("removes the server record first, then the browser subscription", async () => {
    existingSubscription = {
      endpoint: subscriptionJson.endpoint,
      unsubscribe: unsubscribeSpy,
    } as unknown as PushSubscription;

    await unsubscribeFromPush();

    expect(apiFetchMock).toHaveBeenCalledWith("/api/v1/push/subscribe", {
      method: "DELETE",
      body: JSON.stringify({ endpoint: subscriptionJson.endpoint }),
    });
    expect(unsubscribeSpy).toHaveBeenCalledOnce();
  });

  it("does nothing when there is no subscription", async () => {
    await unsubscribeFromPush();

    expect(apiFetchMock).not.toHaveBeenCalled();
    expect(unsubscribeSpy).not.toHaveBeenCalled();
  });
});
