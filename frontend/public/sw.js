// Jr Sanzy service worker: push notifications and an offline page.
// It never caches API responses (PRD 7.4): only the offline page and one icon are stored.

const CACHE_NAME = "jr-sanzy-shell-v1";
const OFFLINE_URL = "/offline.html";
const NOTIFICATION_ICON = "/icons/icon-192.png";
const PRECACHE_URLS = [OFFLINE_URL, NOTIFICATION_ICON];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) =>
        Promise.all(names.filter((name) => name !== CACHE_NAME).map((name) => caches.delete(name))),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  // Only page loads. API calls, scripts and images always go straight to the network.
  if (request.mode !== "navigate") {
    return;
  }
  event.respondWith(
    fetch(request).catch(async () => (await caches.match(OFFLINE_URL)) ?? Response.error()),
  );
});

function readPayload(event) {
  if (!event.data) {
    return {};
  }
  try {
    const payload = event.data.json();
    return payload !== null && typeof payload === "object" ? payload : {};
  } catch {
    return {};
  }
}

// Notification links must stay inside the app, whatever the payload says.
function safeAppPath(value) {
  return typeof value === "string" && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

self.addEventListener("push", (event) => {
  const payload = readPayload(event);
  const title = typeof payload.title === "string" && payload.title !== "" ? payload.title : "Jr Sanzy";
  const body = typeof payload.body === "string" ? payload.body : "";
  // iOS requires every push to show a notification, so this always runs.
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      icon: NOTIFICATION_ICON,
      data: { url: safeAppPath(payload.url) },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(safeAppPath(event.notification.data?.url), self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (windows) => {
      for (const client of windows) {
        try {
          await client.focus();
          if ("navigate" in client) {
            await client.navigate(target);
          }
          return undefined;
        } catch {
          // Try the next window, then fall back to opening a new one.
        }
      }
      return self.clients.openWindow(target);
    }),
  );
});
