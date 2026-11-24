import test from "node:test";
import assert from "node:assert/strict";
import * as S from "../../app/js/standpoint.js";

const sq = (x0, y0, x1, y1) => ({ type: "Polygon", coordinates: [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]] });
const muni = (id, name, g, bbox) => ({ type: "Feature", properties: { id, name, bbox, center: [bbox[0], bbox[1]] }, geometry: g });
const munis = { type: "FeatureCollection", features: [
  muni("A", "Alpha", sq(10, 60, 11, 61), [10, 60, 11, 61]),
  muni("B", "Beta", sq(11, 60, 12, 61), [11, 60, 12, 61]),
  muni("C", "Gamma", sq(10, 62, 11, 63), [10, 62, 11, 63]),
] };
const day = (date, level) => ({ date, level, nb: "", en: "" });
const w = (id, hazard, days) => ({ municipality_id: id, hazard, days });

test("parseStand: preset, coordinates, blank, invalid", () => {
  assert.deepEqual(S.parseStand("hamar"), { preset: "hamar" });
  assert.deepEqual(S.parseStand("Lillehammer"), { preset: "lillehammer" });
  assert.deepEqual(S.parseStand("60.79,11.07"), { lat: 60.79, lon: 11.07 });
  assert.deepEqual(S.parseStand("60.79, 11.07"), { lat: 60.79, lon: 11.07 });
  assert.deepEqual(S.parseStand("1"), { blank: true });
  assert.equal(S.parseStand(null), null);
  assert.equal(S.parseStand("hamar2"), null);
  assert.equal(S.parseStand("95,11"), null);
  assert.equal(S.parseStand("constructor"), null);
});

test("every preset has coordinates inside Norway's latitude band and both names", () => {
  for (const [k, p] of Object.entries(S.PRESETS)) {
    assert.ok(p.lat > 58 && p.lat < 63 && p.lon > 7 && p.lon < 13, k);
    assert.ok(p.nb && p.en, k);
  }
  for (const k of ["hamar", "lillehammer", "gran"]) assert.ok(S.PRESETS[k], k);
});

test("findMunicipality and municipalitiesNear", () => {
  assert.deepEqual(S.findMunicipality(10.5, 60.5, munis), { id: "A", name: "Alpha" });
  assert.equal(S.findMunicipality(9, 60.5, munis), null);
  const near = S.municipalitiesNear(60.5, 10.99, munis, 5000, "A");
  assert.deepEqual(near.map(n => n.id), ["B"]);
});

test("feed kinds: unable and pending never produce levels", () => {
  assert.equal(S.feedKind({ status: "unable" }), "unable");
  assert.equal(S.feedKind({ status: "pending" }), "pending");
  assert.equal(S.feedKind({ status: "failed" }), "failed");
  assert.equal(S.feedKind(null), "none");
  assert.equal(S.feedKind({ status: "approved", warnings: [] }), "approved");
  assert.equal(S.feedKind({ status: "approved" }), "failed");
  assert.equal(S.levelsOnDay({ status: "unable", warnings: [w("A", "flood", [day("d1", 4)])] }, "d1").size, 0);
  assert.deepEqual(S.warningsOf({ status: "pending" }, "A"), []);
});

test("levelsOnDay: highest level wins, yellow and above only, hazards listed", () => {
  const feed = { status: "approved", covered_days: ["d1", "d2"], warnings: [
    w("A", "flood", [day("d1", 2), day("d2", 3)]), w("A", "landslide", [day("d1", 3), day("d2", 3)]), w("B", "flood", [day("d1", 1)]) ] };
  const d1 = S.levelsOnDay(feed, "d1"), d2 = S.levelsOnDay(feed, "d2");
  assert.deepEqual(d1.get("A"), { level: 3, hazards: ["landslide"] });
  assert.equal(d1.has("B"), false);
  assert.deepEqual(d2.get("A"), { level: 3, hazards: ["flood", "landslide"] });
  assert.deepEqual(S.feedDays(feed), ["d1", "d2"]);
});

test("defaultDay: own warning first, else the day with most warned municipalities", () => {
  const feed = { status: "approved", covered_days: ["d1", "d2"], warnings: [
    w("A", "flood", [day("d2", 3)]), w("B", "flood", [day("d1", 3), day("d2", 2)]), w("C", "flood", [day("d1", 4)]) ] };
  assert.equal(S.defaultDay(feed, "A"), "d2");
  assert.equal(S.defaultDay(feed, "Z"), "d1");
  assert.equal(S.defaultDay({ status: "unable", covered_days: ["x"] }, "A"), "x");
});

test("around: inside gives 0 and no bearing; outside gives distance and direction; sorted by level then distance", () => {
  const levels = new Map([["A", { level: 2, hazards: ["flood"] }], ["B", { level: 4, hazards: ["flood"] }], ["C", { level: 3, hazards: ["flood"] }]]);
  const r = S.around(60.5, 10.5, munis, levels, 300000);
  assert.deepEqual(r.map(x => x.id), ["B", "C", "A"]);
  const b = r[0], a = r[2];
  assert.equal(a.inside, true); assert.equal(a.d, 0); assert.equal(a.bearing, null);
  assert.ok(Math.abs(b.d - 0.5 * 111195 * Math.cos(60.5 * Math.PI / 180)) < 400, `${b.d}`);
  assert.ok(Math.abs(b.bearing - 90) < 1);
  assert.equal(S.around(60.5, 10.5, munis, levels, 50000).length, 2, "C is 150 km away; B is 27 km away");
});

test("zoneFacts respects zone states: verified-empty is not 'outside', unavailable stays unavailable", async () => {
  const fc = (rp, g) => ({ type: "FeatureCollection", features: [{ type: "Feature", properties: { return_period: rp, objectid: rp * 10 }, geometry: g }] });
  const zonesIndex = { municipalities: {
    A: { status: "available", periods: { 20: "available", 200: "verified-empty", 1000: "unavailable" } },
    B: { status: "verified-empty", periods: { 20: "verified-empty", 200: "verified-empty", 1000: "verified-empty" } },
    C: { status: "unavailable", periods: { 20: "unavailable", 200: "unavailable", 1000: "unavailable" } } } };
  const loadZones = async id => { if (id === "A") return fc(20, sq(10.2, 60.2, 10.4, 60.4)); throw new Error("no file " + id); };
  const ctx = { zonesIndex, loadZones };
  const inside = await S.zoneFacts(60.3, 10.3, "A", munis, ctx);
  assert.equal(inside.periods[20].kind, "inside");
  assert.equal(inside.periods[200].kind, "empty");
  assert.equal(inside.periods[1000].kind, "unavailable");
  const out = await S.zoneFacts(60.7, 10.7, "A", munis, ctx);
  assert.equal(out.periods[20].kind, "outside");
  assert.ok(out.periods[20].d > 30000 && out.periods[20].far, "more than the near limit");
  const b = await S.zoneFacts(60.5, 11.5, "B", munis, ctx);
  assert.deepEqual(Object.values(b.periods).map(p => p.kind), ["empty", "empty", "empty"]);
  const c = await S.zoneFacts(62.5, 10.5, "C", munis, ctx);
  assert.deepEqual(Object.values(c.periods).map(p => p.kind), ["unavailable", "unavailable", "unavailable"]);
  const none = await S.zoneFacts(10, 10, null, munis, ctx);
  assert.deepEqual(Object.values(none.periods).map(p => p.kind), ["unknown", "unknown", "unknown"]);
  const broken = await S.zoneFacts(60.3, 10.3, "A", munis, { zonesIndex: { error: "x" }, loadZones });
  assert.deepEqual(Object.values(broken.periods).map(p => p.kind), ["unavailable", "unavailable", "unavailable"]);
});

test("zones calculated with a climate surcharge are a separate set with their own index and files", async () => {
  const munis = { type: "FeatureCollection", features: [{ type: "Feature", properties: { id: "A", name: "A", bbox: [10, 60, 11, 61], center: [10.5, 60.5] },
    geometry: { type: "Polygon", coordinates: [[[10, 60], [11, 60], [11, 61], [10, 61], [10, 60]]] } }] };
  const box = (x, y, d) => ({ type: "Polygon", coordinates: [[[x, y], [x + d, y], [x + d, y + d], [x, y + d], [x, y]]] });
  const fc = (y, g, extra = {}) => ({ type: "FeatureCollection", features: [{ type: "Feature", properties: { return_period: y, objectid: 1, ...extra }, geometry: g }] });
  // today's climate: a 200-year area far from the point; with the surcharge: a 200-year area around the point
  const zonesIndex = { municipalities: { A: { status: "available", periods: { 20: "verified-empty", 200: "available", 1000: "verified-empty" } } },
    climate: { municipalities: { A: { status: "available", periods: { 20: "verified-empty", 200: "available", 1000: "verified-empty" } } } } };
  const ctx = { zonesIndex, loadZones: async () => fc(200, box(10.8, 60.8, 0.05)), loadClimateZones: async () => fc(200, box(10.4, 60.4, 0.2), { climate: true }) };
  const f = await S.standFacts(60.5, 10.5, munis, ctx);
  assert.equal(f.zones.periods[200].kind, "outside");
  assert.ok(f.zones.periods[200].d > 20000 && f.zones.periods[200].at.length === 2);
  assert.equal(f.climate.periods[200].kind, "inside");
  assert.equal(f.climate.periods[20].kind, "empty");
  assert.deepEqual(S.availablePeriods(f.zones), [200]);
  assert.deepEqual(S.availablePeriods(f.climate), [200]);
  assert.equal(S.zonesNear(f.zones), false);          // nothing of today's set says anything about this spot
  assert.equal(S.zonesNear(f.climate), true);
  assert.equal(S.zonesNear(f.zones, 50000), true);
  assert.equal(S.zonesNear(null), false);
  assert.deepEqual(S.availablePeriods(null), []);

  // an index without a climate part: nothing is known, which is not the same as a failed fetch
  const old = await S.standFacts(60.5, 10.5, munis, { zonesIndex: { municipalities: zonesIndex.municipalities }, loadZones: ctx.loadZones });
  assert.deepEqual(Object.values(old.climate.periods).map(p => p.kind), ["unknown", "unknown", "unknown"]);
  // climate files that cannot be read
  const down = await S.standFacts(60.5, 10.5, munis, { zonesIndex, loadZones: ctx.loadZones, loadClimateZones: async () => { throw new Error("offline"); } });
  assert.equal(down.climate.periods[200].kind, "unavailable");
  assert.equal(down.zones.periods[200].kind, "outside");
  // the whole index failed
  const none = await S.standFacts(60.5, 10.5, munis, { zonesIndex: { error: "x" }, loadZones: ctx.loadZones });
  assert.deepEqual([none.zones.periods[20].kind, none.climate.periods[20].kind], ["unavailable", "unavailable"]);
});

test("the outlook for a municipality: a warning now, one coming later, none, and a feed that says nothing", () => {
  const day = (date, level) => ({ date, level });
  const w = (id, hazard, ...days) => ({ id: `${id}-${hazard}`, municipality_id: id, hazard, days, max_level: Math.max(...days.map(d => d.level)) });
  const feed = { status: "approved", covered_days: ["2026-11-24", "2026-11-25", "2026-11-26"], warnings: [
    w("A", "flood", day("2026-11-24", 3), day("2026-11-25", 4), day("2026-11-26", 2)),
    w("A", "landslide", day("2026-11-24", 3), day("2026-11-25", 2)),
    w("B", "flood", day("2026-11-24", 1), day("2026-11-25", 1), day("2026-11-26", 2)),
    w("C", "landslide", day("2026-11-24", 1)) ] };
  const a = S.outlook(feed, "A");
  assert.equal(a.kind, "now");
  assert.deepEqual(a.first, { date: "2026-11-24", level: 3, hazards: ["flood", "landslide"] });
  assert.deepEqual(a.top, { date: "2026-11-25", level: 4, hazards: ["flood"] });         // the day with the highest level
  assert.deepEqual(a.days.map(d => d.level), [3, 4, 2]);
  const b = S.outlook(feed, "B");
  assert.equal(b.kind, "later");                                                          // nothing on the first day, yellow on the third
  assert.equal(b.first.date, "2026-11-26");
  assert.deepEqual(b.days.map(d => d.level), [0, 0, 2]);                                  // green (1) is not a warning
  assert.equal(S.outlook(feed, "C").kind, "clear");
  assert.equal(S.outlook(feed, "D").kind, "clear");                                       // a municipality the feed does not mention
  assert.equal(S.outlook(feed, null).kind, "outside");
  // a feed that says nothing is never read as "no warning"
  assert.deepEqual(S.outlook({ status: "unable" }, "A"), { kind: "unable", days: [] });
  assert.equal(S.outlook({ status: "pending" }, "A").kind, "pending");
  assert.equal(S.outlook({ status: "approved" }, "A").kind, "failed");                    // approved but without a warning list
  assert.equal(S.outlook(null, "A").kind, "none");
});

test("the dial's geometry is worked out once per place and gives the same dial for any day; kept distances change nothing", () => {
  const lv = new Map([["A", { level: 3, hazards: ["flood"] }], ["B", { level: 2, hazards: ["landslide"] }]]);
  const none = new Map();
  for (const r of [25000, 50000, 100000]) {
    const geom = S.dialGeometry(60.5, 10.5, munis, r);
    assert.deepEqual(S.dialModel(60.5, 10.5, munis, lv, r, geom), S.dialModel(60.5, 10.5, munis, lv, r));
    assert.deepEqual(S.dialModel(60.5, 10.5, munis, none, r, geom), S.dialModel(60.5, 10.5, munis, none, r));
    assert.equal(S.dialModel(60.5, 10.5, munis, none, r, geom).arcs.length, 0);          // no warning, no arc
    const kept = new Map();
    const first = S.around(60.5, 10.5, munis, lv, r, kept), again = S.around(60.5, 10.5, munis, lv, r, kept);
    assert.deepEqual(first, S.around(60.5, 10.5, munis, lv, r));
    assert.deepEqual(again, first);
    assert.deepEqual(S.around(60.5, 10.5, munis, none, r, kept), []);                    // another day with no warnings, same store
  }
});

test("the verdict for a flood size counts the areas for that size and the smaller ones", () => {
  const Z = (a, b, c) => ({ periods: { 20: a, 200: b, 1000: c } });
  const inside = { kind: "inside" }, empty = { kind: "empty" }, out = (d, far = false) => ({ kind: "outside", d, far, bearing: 90, at: [10, 60] });
  // the usual case: nested areas
  assert.deepEqual(S.floodVerdict(Z(out(300), inside, inside), 20), { kind: "outside", y: 20, d: 300, far: false, bearing: 90, at: [10, 60] });
  assert.deepEqual(S.floodVerdict(Z(out(300), inside, inside), 200), { kind: "inside", y: 200 });
  assert.deepEqual(S.floodVerdict(Z(inside, inside, inside), 1000), { kind: "inside", y: 1000 });          // the chosen size's own area
  assert.deepEqual(S.floodVerdict(Z(inside, inside, empty), 1000), { kind: "inside", y: 200 });            // no 1000-year area here: the largest smaller one
  // inside the 20-year area where NVE has drawn no 200-year area over it: a 200-year flood reaches the spot all the same
  assert.deepEqual(S.floodVerdict(Z(inside, out(40), empty), 200), { kind: "inside", y: 20 });
  assert.deepEqual(S.floodVerdict(Z(inside, empty, empty), 1000), { kind: "inside", y: 20 });
  // outside all of them: the nearest edge among the areas that count, and never one of a larger flood than the chosen
  assert.equal(S.floodVerdict(Z(out(500), out(120), out(15)), 200).d, 120);
  assert.equal(S.floodVerdict(Z(out(500), out(120), out(15)), 20).d, 500);
  assert.equal(S.floodVerdict(Z(empty, out(20000, true), empty), 1000).far, true);
  // nothing to say for this size here
  assert.deepEqual(S.floodVerdict(Z(empty, { kind: "empty", near: { d: 9000, bearing: 10 } }, empty), 200), { kind: "empty", near: { d: 9000, bearing: 10 } });
  assert.equal(S.floodVerdict(Z({ kind: "unavailable" }, { kind: "unavailable" }, { kind: "unavailable" }), 200).kind, "unavailable");
  assert.equal(S.floodVerdict(Z(empty, empty, empty), 0), null);                                             // no size chosen
  assert.equal(S.floodVerdict(null, 200), null);
});

test("the next bigger flood whose area covers the spot", () => {
  const Z = (a, b, c) => ({ periods: { 20: { kind: a }, 200: { kind: b }, 1000: { kind: c } } });
  assert.equal(S.nextReach(Z("outside", "inside", "inside"), 20), 200);
  assert.equal(S.nextReach(Z("outside", "outside", "inside"), 20), 1000);
  assert.equal(S.nextReach(Z("outside", "empty", "inside"), 200), 1000);
  assert.equal(S.nextReach(Z("outside", "outside", "outside"), 20), null);
  assert.equal(S.nextReach(Z("inside", "inside", "inside"), 1000), null);     // nothing larger than the largest
  assert.equal(S.nextReach(Z("outside", "inside", "inside"), 0), null);
  assert.equal(S.nextReach(null, 20), null);
});
