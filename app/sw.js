// Service worker for the home-screen app. It exists so that the app opens without a network; it must never be the reason a
// warning, or the absence of one, is shown from old data.
//
//   Warnings and lookups (feed/ and api/ under the scope), anything outside the scope, anything on another address (map
//   tiles, MET), and every request that is not a plain GET: the worker does not answer these and does not store them. The
//   browser sends them straight to the network, and if the network is down they fail, which the page shows as "unable to
//   determine".
//
//   The app's own files (the page, js/, style.css, vendor/, icons/, data/): network first. A good answer is stored; the
//   stored copy is used only when the network request itself fails. Online, the app is always today's code.
//
// The worker also shows a notification when the page asks for one. It has no way to be woken by a server and does nothing
// by itself.

const VERSION = "1";
const CACHE = "farevarsel-app-v" + VERSION;
const ICON = "icons/icon-192.png";

const NEVER = ["feed/", "api/"];                                  // relative to the scope
const STATIC_DIRS = ["js/", "vendor/", "icons/", "data/"];
const STATIC_FILES = ["style.css", "manifest.webmanifest"];
const PAGE = ["", "index.html"];                                  // the start page: "./" and its file name are one entry

self.addEventListener("install", event => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (name !== CACHE) await caches.delete(name);
    await self.clients.claim();
  })());
});

// What to do with a request: the cache key to use for a file of the app, or null to leave the request alone.
function appKey(request) {
  if (request.method !== "GET") return null;
  const scope = new URL(self.registration.scope);
  const url = new URL(request.url);
  if (url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return null;
  let rel;
  try { rel = decodeURIComponent(url.pathname.slice(scope.pathname.length)); } catch (e) { return null; }
  const lower = rel.toLowerCase();
  if (NEVER.some(p => lower.startsWith(p))) return null;
  if (request.headers && request.headers.get && request.headers.get("range")) return null;
  if (PAGE.includes(rel)) return scope.origin + scope.pathname + "index.html";
  if (STATIC_FILES.includes(rel) || STATIC_DIRS.some(p => rel.startsWith(p) && rel.length > p.length)) {
    return url.origin + url.pathname + url.search;
  }
  return null;
}

async function networkFirst(event, request, key) {
  let response;
  try {
    response = await fetch(request.url, { cache: "no-cache" });
  } catch (error) {
    const stored = await (await caches.open(CACHE)).match(key);
    if (stored) return stored;
    throw error;
  }
  if (response.status === 200 && !response.redirected && response.type !== "opaque") {
    const copy = response.clone();
    event.waitUntil(caches.open(CACHE).then(cache => cache.put(key, copy)).catch(() => {}));
  }
  return response;
}

self.addEventListener("fetch", event => {
  const key = appKey(event.request);
  if (key === null) return;
  event.respondWith(networkFirst(event, event.request, key));
});

self.addEventListener("message", event => {
  const m = event.data;
  if (!m || m.type !== "notify" || typeof m.title !== "string") return;
  const options = { body: m.body === undefined || m.body === null ? "" : String(m.body), icon: ICON };
  if (typeof m.tag === "string") options.tag = m.tag;
  event.waitUntil(self.registration.showNotification(m.title, options).catch(() => {}));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  event.waitUntil((async () => {
    const scope = self.registration.scope;
    const open = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of open) {
      if (client.url.startsWith(scope) && typeof client.focus === "function") return client.focus();
    }
    return self.clients.openWindow(scope);
  })());
});
