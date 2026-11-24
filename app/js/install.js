// Home-screen install: registers the service worker (sw.js) and shows notifications. Nothing here decides what is said about
// a place and nothing here reads or stores a warning.
// Both functions take the browser's globals from `env` so they can be tried without a browser; the page passes nothing.

const ICON = "icons/icon-192.png";

function hashFlags(env) {
  const raw = String((env.location && env.location.hash) || "").replace(/^#\??/, "");
  return new Set(raw.split("&").filter(Boolean));
}

// Registers ./sw.js. Does nothing (and resolves to null) when the browser has no service workers, the page is not in a
// secure context, or the address has selftest=1 or nosw=1 in its hash. The promise never rejects; it resolves to the
// registration, or to null when there is none.
export function registerWorker(env = globalThis) {
  try {
    const sw = env.navigator && env.navigator.serviceWorker;
    if (!sw || typeof sw.register !== "function") return Promise.resolve(null);
    if (env.isSecureContext !== true) return Promise.resolve(null);
    const flags = hashFlags(env);
    if (flags.has("selftest=1") || flags.has("nosw=1")) return Promise.resolve(null);
    return Promise.resolve(sw.register("./sw.js")).then(reg => reg || null, () => null);
  } catch (e) {
    return Promise.resolve(null);
  }
}

// Shows a notification { title, body, tag? }. Goes through the worker's registration when there is one (the only way on
// phones), otherwise through `new Notification`. Returns true if one was shown, false if not allowed or not possible.
// Does not ask for permission. Never throws.
export async function notifyVia(n, env = globalThis) {
  try {
    if (!n || typeof n.title !== "string" || !n.title) return false;
    const N = env.Notification;
    if (!N || N.permission !== "granted") return false;
    const options = { body: n.body === undefined || n.body === null ? "" : String(n.body), icon: ICON };
    if (typeof n.tag === "string" && n.tag) options.tag = n.tag;
    const sw = env.navigator && env.navigator.serviceWorker;
    if (sw && typeof sw.getRegistration === "function") {
      try {
        const reg = await sw.getRegistration();
        if (reg && typeof reg.showNotification === "function") {
          await reg.showNotification(n.title, options);
          return true;
        }
      } catch (e) { /* fall through to the page's own notification */ }
    }
    if (typeof N === "function") {
      new N(n.title, options);
      return true;
    }
    return false;
  } catch (e) {
    return false;
  }
}
