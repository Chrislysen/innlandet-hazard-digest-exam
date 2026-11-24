// The app's code is split by what it may touch (docs/ARCHITECTURE.md). These tests keep the split: the modules that decide
// what is said about a place stay free of the page, the map and the network, so they can be tested without a browser.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = name => readFileSync(new URL(`../../app/js/${name}`, import.meta.url), "utf8");
// comments may mention anything; "//" inside an address ("https://...") is not a comment
const code = text => text.replace(/(^|\s)\/\/.*$/gm, "$1").replace(/\/\*[\s\S]*?\*\//g, "");
const imports = text => [...text.matchAll(/^import\s[^;]*?from\s+"([^"]+)"/gm)].map(m => m[1]);

const PURE = ["geo.js", "standpoint.js", "wet.js", "places.js", "landslide.js", "myplaces.js", "weather.js", "snow.js", "river.js", "avalanche.js"];

test("the modules that decide what is said about a place use no page, map or network", () => {
  for (const name of PURE) {
    const text = code(src(name));
    for (const word of ["document", "window", "navigator", "maplibregl", "fetch(", "localStorage", "XMLHttpRequest"]) {
      assert.ok(!new RegExp(`(^|[^\\w.])${word.replace("(", "\\(")}`).test(text), `${name} uses ${word}`);
    }
    for (const from of imports(src(name))) assert.ok(PURE.includes(from.replace("./", "")), `${name} imports ${from}`);
  }
});

test("the panel reaches the map only through standmap.js, and the map code decides no sentence", () => {
  const panel = code(src("standui.js"));
  assert.ok(!/maplibregl/.test(panel), "standui.js uses the map library directly");
  assert.ok(!/\bfetch\(/.test(panel), "standui.js fetches");
  const map = code(src("standmap.js"));
  assert.ok(!/i18n\.js|\bt\("/.test(map), "standmap.js builds text");
  assert.ok(!imports(src("standmap.js")).some(f => /standui|main\.js/.test(f)), "standmap.js imports the panel or main.js");
});

test("the page talks only to its own files, to four map services and to MET's warning service, never to a model or to the pipeline", () => {
  const allowed = new Set(["cache.kartverket.no", "s3.amazonaws.com", "kart.nve.no", "tiles.openfreemap.org", "api.met.no", "www.w3.org", "www.varsom.no"]);  // varsom.no: a link the person may follow, not a request  // w3.org: the SVG namespace, not a request
  const found = new Set();
  for (const name of [...PURE, "standui.js", "standmap.js", "mapview.js", "main.js", "feed.js", "util.js", "gauge.js", "i18n.js"]) {
    for (const m of code(src(name)).matchAll(/https?:\/\/([A-Za-z0-9.-]+)/g)) {
      found.add(m[1]);
      assert.ok(allowed.has(m[1]), `${name} contains an address at ${m[1]}`);
    }
  }
  assert.deepEqual([...found].sort(), [...allowed].sort());   // and the list above is exactly what is used
});
