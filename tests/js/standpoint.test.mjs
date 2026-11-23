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
