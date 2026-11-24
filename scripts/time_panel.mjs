// Times the "Stand here" panel under node, with the real bundled data and an exported feed, so slow steps are found by
// measurement. It times the panel's own work (facts, sentences, building the elements), not the map or the browser.
//   node scripts/time_panel.mjs <feed.json> [place ...]      places: hamar | lillehammer | gran | lom | <lat>,<lon>
import { readFileSync } from "node:fs";
import { ids, json } from "../tests/js/fakepage.mjs";

const [feedPath, ...places] = process.argv.slice(2);
if (!feedPath) { console.error("usage: node scripts/time_panel.mjs <feed.json> [place ...]"); process.exit(2); }
const feed = JSON.parse(readFileSync(feedPath, "utf8"));
const { T } = await import("../app/js/i18n.js");
const { h, fmtDay, fmtDayLong } = await import("../app/js/util.js");
const { prepare: preparePlaces } = await import("../app/js/places.js");
const { prepare: prepareSlides } = await import("../app/js/landslide.js");
const { createStand } = await import("../app/js/standui.js");
const { parseStand } = await import("../app/js/standpoint.js");

const cache = new Map();
const once = (k, f) => { if (!cache.has(k)) cache.set(k, f()); return cache.get(k); };
const stand = createStand({
  view: { ok: false }, t: k => T.nb[k], lang: () => "nb", feed: () => feed, hz: k => T.nb[k],
  zonesIndex: () => once("idx", () => json("data/floodzones/index.json")), mjosa: () => once("mj", () => json("data/mjosa.json")),
  loadZones: async id => once(`z${id}`, () => json(`data/floodzones/${id}.geojson`)),
  loadClimateZones: async id => once(`c${id}`, () => json(`data/floodzones/climate/${id}.geojson`)),
  levelChip: (d, o) => h("button", { type: "button", class: `day l${d.level}`, "data-key": o.key, onclick: o.onclick }, `${d.date} (${d.level})`),
  dayFactText: (w, d) => `${d}: ${w.hazard}`, fmtDay, fmtDayLong, announce: () => {}, changed: () => {}, notify: m => console.error("notice:", m),
  slide: () => ({ akt: false, events: false }), setSlide: () => {}, slides: async () => once("sl", () => prepareSlides(json("data/landslide/events.json"))),
  places: async () => once("pl", () => preparePlaces(json("data/places.json"))), openWarning: () => {},
  scenario: () => ({ title: "feed", kind: "archived" }), openScenarios: () => {}, demo: () => {}, onExit: () => {},
  hasSynthetic: () => false, synthetic: async () => false });

const ms = async f => { const t0 = performance.now(); await f(); return performance.now() - t0; };
const key = k => ids.get("stand").querySelector(`[data-key="${k}"]`);
const rows = [];
for (const place of places.length ? places : ["hamar", "lillehammer", "gran", "lom"]) {
  const spec = parseStand(place);
  const r = { place };
  r.open = await ms(() => stand.open(spec.preset ? { preset: spec.preset } : { ...spec, raw: place }));
  r.again = await ms(async () => { stand.close(); await stand.open(spec.preset ? { preset: spec.preset } : { ...spec, raw: place }); });
  const why = ids.get("st-a").querySelectorAll(".st-chip").find(e => (e.attrs["data-key"] || "").startsWith("why:"));
  r.explain = why ? await ms(() => why.click()) : NaN;
  const days = ids.get("st-a").querySelectorAll(".day");
  r.day = days.length > 1 ? await ms(() => days[1].click()) : NaN;
  r.flood = key("step:200") && !key("step:200").attrs.disabled ? await ms(() => key("step:200").click()) : NaN;
  r.radius = key("rad:100") ? await ms(() => key("rad:100").click()) : NaN;
  stand.close();
  rows.push(r);
}
const f = v => (Number.isFinite(v) ? `${v.toFixed(0).padStart(5)} ms` : "     n/a");
console.log("place          first open   open again   explain   day change   flood size   radius");
for (const r of rows) console.log(`${r.place.padEnd(14)} ${f(r.open)}     ${f(r.again)}  ${f(r.explain)}     ${f(r.day)}     ${f(r.flood)} ${f(r.radius)}`);
