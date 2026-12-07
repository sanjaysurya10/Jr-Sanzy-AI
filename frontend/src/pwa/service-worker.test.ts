import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";

import { describe, expect, it } from "vitest";

const SERVICE_WORKER_SOURCE = readFileSync(
  path.resolve(__dirname, "../../public/sw.js"),
  "utf-8",
);
const ORIGIN = "https://app.test";

interface WorkerEvent {
  request?: { mode: string };
  data?: { json: () => unknown } | null;
  notification?: { close: () => void; data?: { url?: unknown } };
  waitUntil?: (promise: Promise<unknown>) => void;
  respondWith?: (response: Promise<Response>) => void;
}

interface FakeWindowClient {
  focus: () => Promise<unknown>;
  navigate?: (url: string) => Promise<unknown>;
}

interface WorkerOptions {
  fetchImplementation?: (request: unknown) => Promise<Response>;
  cachedOfflinePage?: boolean;
  existingCacheNames?: string[];
  windows?: FakeWindowClient[];
}

interface ShownNotification {
  title: string;
  options: { body: string; icon: string; data: { url: string } };
}

function loadWorker(options: WorkerOptions = {}) {
  const listeners = new Map<string, (event: WorkerEvent) => void>();
  const precached: string[] = [];
  const deletedCaches: string[] = [];
  const shown: ShownNotification[] = [];
  const openedWindows: string[] = [];
  const state = { skippedWaiting: false, claimed: false };

  const caches = {
    open: () =>
      Promise.resolve({
        addAll: (urls: string[]) =>
          Promise.resolve(void precached.push(...urls)),
      }),
    keys: () => Promise.resolve(options.existingCacheNames ?? []),
    delete: (name: string) => {
      deletedCaches.push(name);
      return Promise.resolve(true);
    },
    match: () =>
      Promise.resolve(
        options.cachedOfflinePage ? new Response("offline page") : undefined,
      ),
  };

  const self = {
    addEventListener: (
      type: string,
      listener: (event: WorkerEvent) => void,
    ) => {
      listeners.set(type, listener);
    },
    skipWaiting: () => Promise.resolve(void (state.skippedWaiting = true)),
    location: { origin: ORIGIN },
    registration: {
      showNotification: (
        title: string,
        notificationOptions: ShownNotification["options"],
      ) =>
        Promise.resolve(
          void shown.push({ title, options: notificationOptions }),
        ),
    },
    clients: {
      claim: () => Promise.resolve(void (state.claimed = true)),
      matchAll: () => Promise.resolve(options.windows ?? []),
      openWindow: (url: string) =>
        Promise.resolve(void openedWindows.push(url)),
    },
  };

  vm.runInNewContext(SERVICE_WORKER_SOURCE, {
    self,
    caches,
    fetch:
      options.fetchImplementation ??
      (() => Promise.resolve(new Response("network page"))),
    Response,
    URL,
    Promise,
  });

  async function dispatch(
    type: string,
    event: WorkerEvent = {},
  ): Promise<WorkerEvent> {
    const listener = listeners.get(type);
    if (listener === undefined) {
      throw new Error(`service worker has no ${type} listener`);
    }
    const pending: Promise<unknown>[] = [];
    const dispatched: WorkerEvent = {
      ...event,
      waitUntil: (promise) => void pending.push(promise),
    };
    listener(dispatched);
    await Promise.all(pending);
    return dispatched;
  }

  return {
    dispatch,
    listeners,
    precached,
    deletedCaches,
    shown,
    openedWindows,
    state,
  };
}

function pushEvent(payload: unknown): WorkerEvent {
  return { data: { json: () => payload } };
}

describe("service worker lifecycle", () => {
  it("stores only the offline page and an icon, then activates immediately", async () => {
    const worker = loadWorker();

    await worker.dispatch("install");

    expect(worker.precached).toEqual(["/offline.html", "/icons/icon-192.png"]);
    expect(worker.state.skippedWaiting).toBe(true);
  });

  it("removes caches from older versions and takes control of open pages", async () => {
    const worker = loadWorker({
      existingCacheNames: ["jr-sanzy-shell-v2", "old-cache"],
    });

    await worker.dispatch("activate");

    expect(worker.deletedCaches).toEqual(["old-cache"]);
    expect(worker.state.claimed).toBe(true);
  });
});

describe("service worker offline handling", () => {
  async function respondTo(
    worker: ReturnType<typeof loadWorker>,
    mode: string,
  ) {
    let response: Promise<Response> | undefined;
    await worker.dispatch("fetch", {
      request: { mode },
      respondWith: (promise) => {
        response = promise;
      },
    });
    return response;
  }

  it("never touches API calls, scripts or images", async () => {
    const worker = loadWorker();

    for (const mode of ["cors", "no-cors", "same-origin"]) {
      expect(await respondTo(worker, mode), mode).toBeUndefined();
    }
  });

  it("passes page loads through to the network when online", async () => {
    const worker = loadWorker({
      fetchImplementation: () => Promise.resolve(new Response("live page")),
    });

    const response = await respondTo(worker, "navigate");

    expect(await (await response)?.text()).toBe("live page");
  });

  it("shows the offline page when a page load fails", async () => {
    const worker = loadWorker({
      cachedOfflinePage: true,
      fetchImplementation: () => Promise.reject(new TypeError("network down")),
    });

    const response = await respondTo(worker, "navigate");

    expect(await (await response)?.text()).toBe("offline page");
  });

  it("fails cleanly when offline and the offline page was never stored", async () => {
    const worker = loadWorker({
      cachedOfflinePage: false,
      fetchImplementation: () => Promise.reject(new TypeError("network down")),
    });

    const response = await respondTo(worker, "navigate");

    expect((await response)?.type).toBe("error");
  });
});

describe("service worker push", () => {
  it("shows the notification the server sent", async () => {
    const worker = loadWorker();

    await worker.dispatch(
      "push",
      pushEvent({
        kind: "test",
        title: "Jr Sanzy",
        body: "Push is working.",
        url: "/settings",
      }),
    );

    expect(worker.shown).toEqual([
      {
        title: "Jr Sanzy",
        options: {
          body: "Push is working.",
          icon: "/icons/icon-192.png",
          data: { url: "/settings" },
        },
      },
    ]);
  });

  it("still shows a notification when there is no payload (iOS punishes silent pushes)", async () => {
    const worker = loadWorker();

    await worker.dispatch("push", { data: null });

    expect(worker.shown).toHaveLength(1);
    expect(worker.shown[0].title).toBe("Jr Sanzy");
    expect(worker.shown[0].options.body).toBe("");
    expect(worker.shown[0].options.data.url).toBe("/");
  });

  it("still shows a notification when the payload is not valid JSON", async () => {
    const worker = loadWorker();

    await worker.dispatch("push", {
      data: {
        json: () => {
          throw new SyntaxError("Unexpected token");
        },
      },
    });

    expect(worker.shown).toHaveLength(1);
    expect(worker.shown[0].title).toBe("Jr Sanzy");
  });

  it.each([null, "just a string", 42, ["array"]])(
    "ignores a non-object payload %j",
    async (payload) => {
      const worker = loadWorker();

      await worker.dispatch("push", pushEvent(payload));

      expect(worker.shown).toHaveLength(1);
      expect(worker.shown[0].title).toBe("Jr Sanzy");
      expect(worker.shown[0].options.data.url).toBe("/");
    },
  );

  it("ignores fields of the wrong type", async () => {
    const worker = loadWorker();

    await worker.dispatch(
      "push",
      pushEvent({ title: 123, body: { x: 1 }, url: ["/a"] }),
    );

    expect(worker.shown[0].title).toBe("Jr Sanzy");
    expect(worker.shown[0].options.body).toBe("");
    expect(worker.shown[0].options.data.url).toBe("/");
  });

  it.each([
    "https://evil.example/phish",
    "//evil.example",
    "javascript:alert(1)",
    "tasks",
    "",
  ])("never links outside the app: %j", async (url) => {
    const worker = loadWorker();

    await worker.dispatch("push", pushEvent({ title: "t", body: "b", url }));

    expect(worker.shown[0].options.data.url).toBe("/");
  });
});

describe("service worker notification click", () => {
  function clickEvent(url: unknown): {
    event: WorkerEvent;
    closed: () => boolean;
  } {
    let isClosed = false;
    return {
      event: {
        notification: { close: () => void (isClosed = true), data: { url } },
      },
      closed: () => isClosed,
    };
  }

  it("closes the notification and focuses and navigates an open window", async () => {
    const calls: string[] = [];
    const worker = loadWorker({
      windows: [
        {
          focus: () => Promise.resolve(void calls.push("focus")),
          navigate: (url) =>
            Promise.resolve(void calls.push(`navigate ${url}`)),
        },
      ],
    });
    const { event, closed } = clickEvent("/settings");

    await worker.dispatch("notificationclick", event);

    expect(closed()).toBe(true);
    expect(calls).toEqual(["focus", `navigate ${ORIGIN}/settings`]);
    expect(worker.openedWindows).toEqual([]);
  });

  it("opens a new window when the app is not open", async () => {
    const worker = loadWorker({ windows: [] });

    await worker.dispatch("notificationclick", clickEvent("/tasks").event);

    expect(worker.openedWindows).toEqual([`${ORIGIN}/tasks`]);
  });

  it("falls back to a new window when an open one cannot be focused", async () => {
    const worker = loadWorker({
      windows: [{ focus: () => Promise.reject(new Error("not allowed")) }],
    });

    await worker.dispatch("notificationclick", clickEvent("/").event);

    expect(worker.openedWindows).toEqual([`${ORIGIN}/`]);
  });

  it("still focuses a window that cannot navigate", async () => {
    const calls: string[] = [];
    const worker = loadWorker({
      windows: [{ focus: () => Promise.resolve(void calls.push("focus")) }],
    });

    await worker.dispatch("notificationclick", clickEvent("/").event);

    expect(calls).toEqual(["focus"]);
    expect(worker.openedWindows).toEqual([]);
  });

  it.each(["https://evil.example", "//evil.example", undefined, 7])(
    "opens the app root, never another site, for %j",
    async (url) => {
      const worker = loadWorker({ windows: [] });

      await worker.dispatch("notificationclick", clickEvent(url).event);

      expect(worker.openedWindows).toEqual([`${ORIGIN}/`]);
    },
  );
});
