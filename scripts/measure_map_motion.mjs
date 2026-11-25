// How smoothly the street view follows the mouse: drags and wheel zooms sent to a headless Chrome on this computer's own
// graphics card, with and without the two measures in app/js/mapview.js (smoothed edges off, no read-back of the ground
// position for events nothing reads). Needs the demo site running (python scripts/kiosk.py) and the internet for the map
// tiles. Writes logs/map_motion.md.
//
//   node scripts/measure_map_motion.mjs [--url http://localhost:8765/app/index.html] [--rounds 2]
//
// A headless browser draws as fast as it can instead of with the screen, so its frame rate is not the one a person sees.
// What carries over: frames that took longer than 33 ms, long tasks (the page not answering for 50 ms or more), and how
// often and how long the page waited for the graphics card to read back the ground under a point.
import { spawn, execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const arg = (name, dflt) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : dflt; };
const BASE = arg("--url", "http://localhost:8765/app/index.html");
const ROUNDS = Number(arg("--rounds", "2"));
const CHROME = [process.env.CHROME, "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(p => p && existsSync(p));
if (!CHROME) { console.log("no Chrome found (set CHROME)"); process.exit(2); }
const W = 2116, H = 957, SCALE = 1.1;  // the laptop window this was first measured on
const VARIANTS = { before: "&aa=1&lazy=0", after: "" };
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function run(variant) {
  const port = 9300 + Math.floor(Math.random() * 500);
  const profile = mkdtempSync(join(tmpdir(), "map-motion-"));
  const proc = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--no-first-run",
    "--disable-extensions", "--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", `--force-device-scale-factor=${SCALE}`,
    `--window-size=${W},${H}`, "about:blank"], { stdio: "ignore" });
  try {
    let list = null;
    for (let i = 0; i < 60 && !list; i++) { try { list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); } catch { await sleep(250); } }
    const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
    await new Promise(r => ws.addEventListener("open", r));
    let id = 0; const wait = new Map();
    ws.addEventListener("message", ev => { const m = JSON.parse(ev.data); if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); } });
    const send = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
    const page = async expr => {
      const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
      if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
      return r.result.result.value;
    };
    await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: SCALE, mobile: false });
    await send("Page.navigate", { url: `${BASE}?motion=${variant}#s=hamar-2023&lang=nb&stand=hamar&tab=place&flood=200&debug=1${VARIANTS[variant]}` });
    for (let t = 0; t < 200; t++) {
      if (await page("!!(window.__farevarsel && window.__farevarsel.view && window.__farevarsel.view.standing)").catch(() => false)) break;
      await sleep(300);
    }
    const gpu = await page(`(() => { const gl = window.__farevarsel.view.map.painter.context.gl, e = gl.getExtension("WEBGL_debug_renderer_info");
      return { renderer: e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : "not reported", smoothed: gl.getContextAttributes().antialias, size: gl.drawingBufferWidth + " x " + gl.drawingBufferHeight }; })()`);
    await page(`(() => {
      const m = window.__farevarsel.view.map;
      window.__long = []; new PerformanceObserver(l => { for (const e of l.getEntries()) window.__long.push(e.duration); }).observe({ entryTypes: ["longtask"] });
      window.__read = { n: 0, ms: 0 };
      const tp = Object.getPrototypeOf(m.terrain), pc = tp.pointCoordinate;
      tp.pointCoordinate = function (p) { const t = performance.now(), r = pc.call(this, p); window.__read.ms += performance.now() - t; window.__read.n++; return r; };
      window.__rec = on => {
        if (!on) { const f = window.__frames; window.__frames = null; return f; }
        window.__frames = []; window.__long = []; window.__read = { n: 0, ms: 0 };
        let last = performance.now();
        const f = () => { if (!window.__frames) return; const n = performance.now(); window.__frames.push(n - last); last = n; requestAnimationFrame(f); };
        requestAnimationFrame(f);
      };
      window.__idle = () => new Promise(r => { if (!m.isMoving() && m.areTilesLoaded()) return r(); m.once("idle", () => r()); setTimeout(r, 15000); });
      return true; })()`);
    const stats = () => page(`(() => { const f = window.__rec(false).slice(1);
      return { frames: f.length, slow: f.filter(x => x > 33).length, long: window.__long.length, longMax: Math.round(Math.max(0, ...window.__long)),
        reads: window.__read.n, readMs: Math.round(window.__read.ms) }; })()`);
    const jump = async (lon, lat) => { await page(`(() => { window.__farevarsel.view.map.jumpTo({ center: [${lon}, ${lat}], zoom: 16.3, pitch: 56, bearing: 20 }); return window.__idle(); })()`); await sleep(800); };
    const drag = async (dx, dy) => {
      const x0 = W / 2, y0 = H * 0.62;
      await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: x0, y: y0 });
      await sleep(100);
      await page("window.__rec(true), true");
      await send("Input.dispatchMouseEvent", { type: "mousePressed", x: x0, y: y0, button: "left", clickCount: 1, buttons: 1 });
      for (let i = 1; i <= 60; i++) {
        await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: x0 + dx * i / 60, y: y0 + dy * i / 60, button: "left", buttons: 1 });
        await sleep(16);
      }
      await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: x0 + dx, y: y0 + dy, button: "left", clickCount: 1, buttons: 0 });
      await sleep(700);
      return stats();
    };
    const wheel = async dy => {
      const x0 = W / 2 + 80, y0 = H * 0.66;
      await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: x0, y: y0 });
      await sleep(100);
      await page("window.__rec(true), true");
      for (let i = 0; i < 30; i++) { await send("Input.dispatchMouseEvent", { type: "mouseWheel", x: x0, y: y0, deltaX: 0, deltaY: dy }); await sleep(16); }
      await sleep(700);
      return stats();
    };
    const parts = { "drags where the tiles are loaded": [], "drags into new ground": [], "wheel zoom": [] };
    await jump(11.07, 60.795); await sleep(1500);
    for (let i = 0; i < 3; i++) parts["drags where the tiles are loaded"].push(await drag(i % 2 ? 500 : -500, 120));
    await jump(10.69, 60.93);
    for (let i = 0; i < 3; i++) parts["drags into new ground"].push(await drag(-700, 200));
    await jump(11.55, 60.88);
    for (let i = 0; i < 3; i++) parts["drags into new ground"].push(await drag(700, 220));
    await jump(11.07, 60.795);
    parts["wheel zoom"].push(await wheel(-6), await wheel(6));
    ws.close();
    return { gpu, parts };
  } finally {
    proc.kill();
    await sleep(500);
    try { rmSync(profile, { recursive: true, force: true }); } catch { /* the browser may still hold a file */ }
  }
}

const results = [];
for (let r = 0; r < ROUNDS; r++) for (const v of ["before", "after"]) { results.push({ variant: v, ...(await run(v)) }); console.log(`round ${r + 1}: ${v} done`); }

const add = (a, b) => ({ n: a.n + 1, frames: a.frames + b.frames, slow: a.slow + b.slow, long: a.long + b.long,
  longMax: Math.max(a.longMax, b.longMax), reads: a.reads + b.reads, readMs: a.readMs + b.readMs });
const zero = { n: 0, frames: 0, slow: 0, long: 0, longMax: 0, reads: 0, readMs: 0 };
const rows = [];
for (const part of Object.keys(results[0].parts)) {
  for (const v of ["before", "after"]) {
    const t = results.filter(r => r.variant === v).flatMap(r => r.parts[part]).reduce(add, zero);
    rows.push(`| ${part} | ${v} | ${t.n} | ${t.slow} of ${t.frames} | ${t.long} | ${t.longMax} | ${t.reads} | ${t.readMs} |`);
  }
}
let version = "not reported";
try { version = execFileSync(CHROME, ["--version"], { encoding: "utf8" }).trim(); } catch { /* Chrome on Windows prints nothing here */ }
const g = results.find(r => r.variant === "after").gpu, gb = results.find(r => r.variant === "before").gpu;
const md = `# Map motion: before and after

Written by \`scripts/measure_map_motion.mjs\` on ${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC. Browser: ${version}, headless, on
this computer's graphics card: ${g.renderer}. Drawing buffer ${g.size} (a ${W} x ${H} window at scale ${SCALE}).

"before" is the app with smoothed edges on and MapLibre's own read-back of the ground for every mouse event (\`#aa=1&lazy=0\`;
smoothed: ${gb.smoothed}). "after" is the app as it is (smoothed: ${g.smoothed}). ${ROUNDS} rounds, taken in turn, each in a fresh
browser with an empty cache. The street view of Hamar at zoom 16.3, tilted 56 degrees; each drag is 60 mouse moves over
about one second; each wheel zoom is 30 steps.

| What | Variant | Runs | Frames over 33 ms | Long tasks | Longest (ms) | Ground read-backs | Time in read-backs (ms) |
|---|---|---|---|---|---|---|---|
${rows.join("\n")}

The frame counts are not a screen frame rate: a headless browser draws as fast as it can. A long task is 50 ms or more
in which the page could not answer. The read-backs left (one or two per drag or zoom) are MapLibre's own: it settles the
camera on the ground when a move ends, and a scroll finds its point once.
`;
const out = join(dirname(fileURLToPath(import.meta.url)), "..", "logs", "map_motion.md");
writeFileSync(out, md);
console.log(md);
process.exit(0);
