// app/js/install.js: when the worker is registered, and how a notification is shown. The browser's globals are passed in.
import test from "node:test";
import assert from "node:assert/strict";
import { registerWorker, notifyVia } from "../../app/js/install.js";

function browser({ hash = "", secure = true, sw = true, permission = "granted", reg = "ok", registerFails = false, withNotification = true } = {}) {
  const calls = { register: [], shown: [], made: [] };
  const registration = { async showNotification(title, options) {
    if (reg === "throws") throw new TypeError("no active worker");
    calls.shown.push({ title, options });
  } };
  function Notification(title, options) { if (permission !== "granted") throw new TypeError("not allowed"); calls.made.push({ title, options }); }
  Notification.permission = permission;
  const env = {
    location: { hash },
    isSecureContext: secure,
    navigator: sw ? { serviceWorker: {
      register(url) { calls.register.push(url); return registerFails ? Promise.reject(new Error("blocked")) : Promise.resolve(registration); },
      async getRegistration() { return reg === "none" ? undefined : registration; },
    } } : {},
  };
  if (withNotification) env.Notification = Notification;
  return { env, calls, registration };
}

test("registerWorker registers ./sw.js when workers exist, the context is secure and the hash asks for nothing", async () => {
  for (const hash of ["", "#", "#scenario=flom", "#a=1&selftest=0", "#xselftest=1", "#nosw=10"]) {
    const b = browser({ hash });
    const reg = await registerWorker(b.env);
    assert.deepEqual(b.calls.register, ["./sw.js"], hash);
    assert.equal(reg, b.registration);
  }
});

test("registerWorker does nothing with selftest=1 or nosw=1 in the hash", async () => {
  for (const hash of ["#selftest=1", "#nosw=1", "#x=2&selftest=1", "#nosw=1&selftest=1", "#?nosw=1", "#a=b&nosw=1&c=d"]) {
    const b = browser({ hash });
    assert.equal(await registerWorker(b.env), null, hash);
    assert.deepEqual(b.calls.register, [], hash);
  }
});

test("registerWorker does nothing in an insecure context or without service-worker support", async () => {
  const insecure = browser({ secure: false });
  assert.equal(await registerWorker(insecure.env), null);
  assert.deepEqual(insecure.calls.register, []);
  const undefinedSecure = browser();
  delete undefinedSecure.env.isSecureContext;
  assert.equal(await registerWorker(undefinedSecure.env), null);
  assert.deepEqual(undefinedSecure.calls.register, []);
  const none = browser({ sw: false });
  assert.equal(await registerWorker(none.env), null);
  assert.equal(await registerWorker({}), null);
  assert.equal(await registerWorker({ navigator: null, location: null }), null);
});

test("registerWorker never rejects, whatever fails", async () => {
  assert.equal(await registerWorker(browser({ registerFails: true }).env), null);
  const throwing = browser();
  throwing.env.navigator.serviceWorker.register = () => { throw new Error("sync failure"); };
  assert.equal(await registerWorker(throwing.env), null);
  const odd = { get navigator() { throw new Error("no navigator"); } };
  assert.equal(await registerWorker(odd), null);
  const p = registerWorker(browser({ registerFails: true }).env);
  assert.ok(p instanceof Promise);
  await p;
});

test("registerWorker with no argument reads the real globals and does not throw under node", async () => {
  assert.equal(await registerWorker(), null);      // node has no service workers
});

test("notifyVia uses the worker's registration when there is one", async () => {
  const b = browser();
  assert.equal(await notifyVia({ title: "Rødt nivå", body: "Jordskred", tag: "t1" }, b.env), true);
  assert.deepEqual(b.calls.shown, [{ title: "Rødt nivå", options: { body: "Jordskred", icon: "icons/icon-192.png", tag: "t1" } }]);
  assert.deepEqual(b.calls.made, []);
  const b2 = browser();
  await notifyVia({ title: "A", body: "B" }, b2.env);
  assert.deepEqual(b2.calls.shown[0].options, { body: "B", icon: "icons/icon-192.png" });
});

test("notifyVia falls back to new Notification when there is no registration, or it cannot show one", async () => {
  for (const reg of ["none", "throws"]) {
    const b = browser({ reg });
    assert.equal(await notifyVia({ title: "A", body: "B", tag: "x" }, b.env), true, reg);
    assert.deepEqual(b.calls.shown, []);
    assert.deepEqual(b.calls.made, [{ title: "A", options: { body: "B", icon: "icons/icon-192.png", tag: "x" } }]);
  }
  const noWorker = browser({ sw: false });
  assert.equal(await notifyVia({ title: "A", body: "B" }, noWorker.env), true);
  assert.equal(noWorker.calls.made.length, 1);
});

test("notifyVia returns false when nothing is allowed, and never throws", async () => {
  for (const permission of ["denied", "default"]) {
    const b = browser({ permission });
    assert.equal(await notifyVia({ title: "A", body: "B" }, b.env), false, permission);
    assert.deepEqual([b.calls.shown, b.calls.made], [[], []]);
  }
  assert.equal(await notifyVia({ title: "A", body: "B" }, browser({ withNotification: false }).env), false);
  assert.equal(await notifyVia({ title: "A", body: "B" }, {}), false);
  const refuses = browser({ sw: false });
  refuses.env.Notification = Object.assign(function () { throw new TypeError("Illegal constructor"); }, { permission: "granted" });
  assert.equal(await notifyVia({ title: "A", body: "B" }, refuses.env), false);
  const both = browser({ reg: "throws" });
  both.env.Notification = Object.assign(function () { throw new TypeError("Illegal constructor"); }, { permission: "granted" });
  assert.equal(await notifyVia({ title: "A", body: "B" }, both.env), false);
  for (const bad of [null, undefined, {}, { title: "" }, { title: 3 }, "text"]) {
    assert.equal(await notifyVia(bad, browser().env), false, JSON.stringify(bad));
  }
  assert.equal(await notifyVia({ title: "A" }, { get Notification() { throw new Error("x"); } }), false);
});
