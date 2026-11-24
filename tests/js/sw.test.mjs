// app/sw.js run under node with a small stand-in for the worker's globals. The rule it must keep: nothing that says anything
// about a warning (feed/, api/) is ever answered from a cache or stored, and the app's own files are network first.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../app/sw.js", import.meta.url), "utf8");
const SCOPES = ["http://127.0.0.1:8000/", "http://127.0.0.1:8001/app/"];

function load(scope = SCOPES[0]) {
  const handlers = {};
  const store = new Map();                         // cache name -> Map(key -> Response)
  const log = { opened: [], matched: [], put: [], deleted: [], fetched: [], shown: [], closed: 0, claimed: 0, skipped: 0, opened_windows: [], focused: 0 };
  const env = { online: true, windows: [], net: new Map() };
  const keyOf = k => (typeof k === "string" ? k : k.url);
  const caches = {
    async open(name) {
      log.opened.push(name);
      if (!store.has(name)) store.set(name, new Map());
      const m = store.get(name);
      return {
        async match(k) { log.matched.push(keyOf(k)); const r = m.get(keyOf(k)); return r ? r.clone() : undefined; },
        async put(k, r) { log.put.push(keyOf(k)); m.set(keyOf(k), r); },
      };
    },
    async keys() { return [...store.keys()]; },
    async delete(name) { log.deleted.push(name); return store.delete(name); },
  };
  const fetch = async (url, init) => {
    log.fetched.push(String(url));
    if (!env.online) throw new TypeError("Failed to fetch");
    const body = env.net.has(String(url)) ? env.net.get(String(url)) : "network:" + url;
    return new Response(body.body ?? body, { status: body.status ?? 200 });
  };
  const self = {
    registration: { scope, async showNotification(title, options) { log.shown.push({ title, options: { ...options } }); } },
    clients: {
      async claim() { log.claimed++; },
      async matchAll() { return env.windows; },
      async openWindow(u) { log.opened_windows.push(u); },
    },
    skipWaiting() { log.skipped++; return Promise.resolve(); },
    addEventListener(type, fn) { handlers[type] = fn; },
  };
  vm.runInNewContext(SOURCE, { self, caches, fetch, URL, Promise });
  const seed = (name, key, body) => {
    if (!store.has(name)) store.set(name, new Map());
    store.get(name).set(key, new Response(body));
  };
  async function request(url, { method = "GET", headers = {} } = {}) {
    const waits = [];
    const event = {
      request: { url, method, headers: new Headers(headers) },
      handled: false, answer: null,
      respondWith(p) { this.handled = true; this.answer = Promise.resolve(p); },
      waitUntil(p) { waits.push(p); },
    };
    handlers.fetch(event);
    await Promise.all(waits);
    return event;
  }
  async function dispatch(type, event) {
    const waits = [];
    event.waitUntil = p => waits.push(p);
    handlers[type](event);
    await Promise.all(waits);
  }
  return { scope, handlers, store, log, env, seed, request, dispatch };
}

const untouched = w => {
  assert.deepEqual(w.log.opened, [], "the worker opened a cache");
  assert.deepEqual(w.log.matched, []);
  assert.deepEqual(w.log.put, []);
  assert.deepEqual(w.log.fetched, [], "the worker made a request of its own");
};

for (const scope of SCOPES) {
  const base = scope;
  test(`${scope}: feed and api requests are left to the network, online or offline, and never read from or written to a cache`, async () => {
    for (const rel of ["feed/current.json", "feed/gen/x/y.json", "api/snow?x=1&y=2", "feed/index.json", "api/", "Feed/current.json"]) {
      for (const online of [true, false]) {
        const w = load(scope);
        w.env.online = online;
        // a stored copy that would be wrong to show: the worker must not even look at it
        for (const name of ["farevarsel-app-v1", "old"]) w.seed(name, base + rel, "STALE WARNING");
        const e = await w.request(base + rel);
        assert.equal(e.handled, false, `${rel} online=${online} was answered by the worker`);
        untouched(w);
      }
    }
  });

  test(`${scope}: feed and api are left alone whatever the request looks like`, async () => {
    const w = load(scope);
    for (const rel of ["feed/current.json?x=1", "feed/gen/2026/a.json", "api/snow?x=1&y=2", "feed/"]) {
      for (const method of ["GET", "POST"]) {
        const e = await w.request(base + rel, { method });
        assert.equal(e.handled, false, `${method} ${rel}`);
      }
    }
    untouched(w);
  });

  test(`${scope}: an app file is fetched from the network when online, and stored`, async () => {
    for (const rel of ["js/main.js", "style.css", "vendor/maplibre-gl.js", "icons/icon-192.png", "data/places.json", "data/floodzones/a.json", "manifest.webmanifest"]) {
      const w = load(scope);
      w.seed("farevarsel-app-v1", base + rel, "OLD COPY");
      const e = await w.request(base + rel);
      assert.equal(e.handled, true, rel);
      const res = await e.answer;
      assert.equal(await res.text(), "network:" + base + rel, `${rel}: online must show the network's file, not the stored one`);
      assert.deepEqual(w.log.fetched, [base + rel]);
      assert.deepEqual(w.log.put, [base + rel]);
      assert.deepEqual(w.log.matched, [], "the stored copy was looked at although the network answered");
      assert.equal(await (await w.store.get("farevarsel-app-v1").get(base + rel)).text(), "network:" + base + rel);
    }
  });

  test(`${scope}: an app file comes from the store only when the network fails`, async () => {
    const w = load(scope);
    w.env.online = false;
    w.seed("farevarsel-app-v1", base + "js/main.js", "STORED MAIN");
    const e = await w.request(base + "js/main.js");
    assert.equal(e.handled, true);
    assert.equal(await (await e.answer).text(), "STORED MAIN");
    assert.deepEqual(w.log.put, []);
    // nothing stored: the failure is passed on, not replaced by an invented answer
    const e2 = await w.request(base + "js/other.js");
    assert.equal(e2.handled, true);
    await assert.rejects(e2.answer, TypeError);
  });

  test(`${scope}: the start page is network first, kept for offline, and "./" and index.html are one entry`, async () => {
    const w = load(scope);
    w.seed("farevarsel-app-v1", base + "index.html", "OLD PAGE");
    const online = await w.request(base);
    assert.equal(await (await online.answer).text(), "network:" + base, "online start must be the network's page");
    assert.deepEqual(w.log.put, [base + "index.html"]);
    w.env.online = false;
    for (const url of [base, base + "index.html", base + "?utm=1"]) {
      const e = await w.request(url);
      assert.equal(await (await e.answer).text(), "network:" + base, url);
    }
  });

  test(`${scope}: an error answer is passed on and not stored; a stored copy is not used for it`, async () => {
    const w = load(scope);
    w.env.net.set(base + "js/gone.js", { body: "nope", status: 404 });
    w.seed("farevarsel-app-v1", base + "js/gone.js", "STORED");
    const e = await w.request(base + "js/gone.js");
    const res = await e.answer;
    assert.equal(res.status, 404);
    assert.deepEqual(w.log.put, []);
    assert.deepEqual(w.log.matched, []);
  });

  test(`${scope}: other addresses, other methods, other paths and range requests are not handled`, async () => {
    const w = load(scope);
    const origin = new URL(scope).origin;
    const cases = [
      ["https://tiles.openfreemap.org/planet/20260101/5/17/9.pbf", "GET"],
      ["https://api.met.no/weatherapi/metalerts/2.0/current.json", "GET"],
      ["https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/5/9/17.png", "GET"],
      [origin.replace("127.0.0.1", "localhost") + new URL(scope).pathname + "js/main.js", "GET"],      // same path, other host
      [origin + "/elsewhere/js/main.js", "GET"],
      [base + "js/main.js", "POST"],
      [base + "js/main.js", "HEAD"],
      [base + "docs/readme.md", "GET"],
      [base + "sw.js", "GET"],
      [base + "js/", "GET"],
    ];
    for (const [url, method] of cases) {
      const e = await w.request(url, { method });
      assert.equal(e.handled, false, `${method} ${url}`);
    }
    const ranged = await w.request(base + "icons/icon-512.png", { headers: { Range: "bytes=0-99" } });
    assert.equal(ranged.handled, false);
    untouched(w);
  });
}

test("the cache name carries a version string", () => {
  assert.match(SOURCE, /const VERSION = "[^"]+";/);
  assert.match(SOURCE, /const CACHE = "[a-z-]+" \+ VERSION;/);
});

test("install takes over at once; activate deletes every other cache and claims the pages", async () => {
  const w = load();
  w.seed("farevarsel-app-v0", "x", "1");
  w.seed("farevarsel-app-v1", "y", "2");
  w.seed("something-else", "z", "3");
  await w.dispatch("install", {});
  assert.equal(w.log.skipped, 1);
  await w.dispatch("activate", {});
  assert.deepEqual([...w.store.keys()], ["farevarsel-app-v1"]);
  assert.deepEqual(w.log.deleted.sort(), ["farevarsel-app-v0", "something-else"]);
  assert.equal(w.log.claimed, 1);
});

test("a notify message shows a notification with the given texts, and nothing else does", async () => {
  const w = load();
  await w.dispatch("message", { data: { type: "notify", title: "Rødt nivå", body: "Jordskred ved Lillehammer", tag: "jordskred-1" } });
  assert.deepEqual(w.log.shown, [{ title: "Rødt nivå", options: { body: "Jordskred ved Lillehammer", tag: "jordskred-1", icon: "icons/icon-192.png" } }]);
  for (const data of [null, "notify", {}, { type: "other", title: "x" }, { type: "notify" }, { type: "notify", title: 5 }]) {
    await w.dispatch("message", { data });
  }
  assert.equal(w.log.shown.length, 1);
  assert.deepEqual(w.log.opened, [], "a message touched the cache");
});

test("clicking a notification closes it and focuses the open app, or opens it", async () => {
  const w = load("http://127.0.0.1:8001/app/");
  const note = { close() { w.log.closed++; } };
  w.env.windows = [{ url: "http://127.0.0.1:8001/other/", focus() { throw new Error("wrong window"); } },
                   { url: "http://127.0.0.1:8001/app/#x", focus() { w.log.focused++; return Promise.resolve(); } }];
  await w.dispatch("notificationclick", { notification: note });
  assert.equal(w.log.closed, 1);
  assert.equal(w.log.focused, 1);
  assert.deepEqual(w.log.opened_windows, []);
  w.env.windows = [];
  await w.dispatch("notificationclick", { notification: note });
  assert.equal(w.log.closed, 2);
  assert.deepEqual(w.log.opened_windows, ["http://127.0.0.1:8001/app/"]);
});

test("the worker listens only for install, activate, fetch, message and notificationclick", () => {
  const w = load();
  assert.deepEqual(Object.keys(w.handlers).sort(), ["activate", "fetch", "install", "message", "notificationclick"]);
});

test("the worker's source has no server push, no background or periodic work", () => {
  for (const word of [/\bpush\b/i, /pushmanager/i, /\bsync\b/i, /syncmanager/i, /periodic/i, /backgroundfetch/i, /subscribe/i, /setInterval/, /importScripts/]) {
    assert.ok(!word.test(SOURCE), `sw.js contains ${word}`);
  }
  const types = [...SOURCE.matchAll(/addEventListener\(\s*["']([^"']+)["']/g)].map(m => m[1]).sort();
  assert.deepEqual(types, ["activate", "fetch", "install", "message", "notificationclick"]);
});

test("the worker's source names no outside address", () => {
  assert.ok(!/https?:\/\//.test(SOURCE.replace(/\/\/.*$/gm, "")));
});
