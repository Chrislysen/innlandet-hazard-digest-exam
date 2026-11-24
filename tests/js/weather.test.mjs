import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { SNOW_EVENTS, isSnow, parseAlerts, alertsAt } from "../../app/js/weather.js";

const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const sample = () => read("./fixtures/metalerts_sample.json");
const T = s => Date.parse(s);

// a MET-shaped feature; `over` replaces properties, `extra` replaces top-level parts (when, geometry)
const SQUARE = [[[10, 60], [11, 60], [11, 61], [10, 61], [10, 60]]];
const feature = (over = {}, extra = {}) => ({
  type: "Feature",
  geometry: { type: "Polygon", coordinates: SQUARE },
  when: { interval: ["2026-11-24T06:00:00+00:00", "2026-11-25T06:00:00+00:00"] },
  properties: { id: "a1", event: "snow", awareness_level: "2; yellow; Moderate", title: "Snø, gult nivå", area: "Test area",
    description: "d", consequences: "c", instruction: "i", status: "Actual", type: "Alert", ...over },
  ...extra,
});
const coll = (...features) => ({ type: "FeatureCollection", lang: "no", lastChange: "2026-11-24T16:00:00+00:00", features });
const parse = (...f) => parseAlerts(coll(...f));

test("SNOW_EVENTS is frozen and isSnow knows exactly those values", () => {
  assert.deepEqual([...SNOW_EVENTS], ["snow", "blowingSnow"]);
  assert.ok(Object.isFrozen(SNOW_EVENTS));
  assert.ok(isSnow("snow") && isSnow("blowingSnow"));
  for (const v of ["ice", "icing", "rain", "rainFlood", "wind", "gale", "stormSurge", "forestFire", "lightning", "polarLow",
    "Snow", "SNOW", " snow", "", null, undefined, 3, {}, [], ["snow"]]) assert.equal(isSnow(v), false, String(v));
});

test("a real MET answer (3 alerts for Innlandet, saved 24 Nov 2026) is read as MET gives it", () => {
  const raw = sample();
  const r = parseAlerts(raw);
  assert.equal(r.ok, true);
  assert.equal(r.changed, raw.lastChange);
  assert.equal(r.alerts.length, 3);
  assert.equal(r.dropped, 0);
  assert.deepEqual(r.alerts.map(a => [a.event, a.snow, a.level]), [["blowingSnow", true, 2], ["snow", true, 2], ["ice", false, 2]]);
  const a = r.alerts[1], p = raw.features[1].properties;
  assert.equal(a.id, p.id);
  assert.equal(a.from, T("2026-11-12T04:00:00+00:00"));
  assert.equal(a.to, T("2026-11-12T20:00:00+00:00"));
  for (const k of ["title", "description", "consequences", "instruction", "area"]) assert.equal(a[k], p[k].trim(), k);
  assert.ok(a.title.startsWith("Snø, gult nivå") && a.area.includes("sørlige Innlandet"));
  assert.equal(a.geometry.type, "Polygon");
  assert.equal(a.bbox.length, 4);
  assert.ok(a.bbox[0] < a.bbox[2] && a.bbox[1] < a.bbox[3]);
});

test("the sample answers whether a place was covered at the time", () => {
  const { alerts } = parseAlerts(sample());
  const during = T("2026-11-12T10:00:00+00:00");
  // Kongsvinger lies in the area of the snow alert of 12 Nov, not in the mountain area of the blowing-snow alert of 14 Nov
  assert.deepEqual(alertsAt(alerts, 60.19, 11.99, during).map(a => a.event), ["snow"]);
  assert.deepEqual(alertsAt(alerts, 61.115, 10.466, during), []);                  // Lillehammer: not covered by the three areas
  assert.deepEqual(alertsAt(alerts, 61.4, 8.2, T("2026-11-14T12:00:00+00:00")).map(a => a.event), ["blowingSnow"]);
});

test("level comes from the colour in MET's own field; only yellow, orange and red are kept", () => {
  const r = parse(feature({ id: "y", awareness_level: "2; yellow; Moderate" }), feature({ id: "o", awareness_level: "3; orange; Severe" }),
    feature({ id: "r", awareness_level: "4; red; Extreme" }), feature({ id: "case", awareness_level: "3; Orange; Severe" }),
    feature({ id: "g", awareness_level: "1; green; Minor" }), feature({ id: "x", awareness_level: "5; purple; ?" }),
    feature({ id: "num", awareness_level: "3" }), feature({ id: "e", awareness_level: "" }), feature({ id: "n", awareness_level: null }),
    feature({ id: "t", awareness_level: 3 }), feature({ id: "m", awareness_level: undefined }));
  assert.deepEqual(r.alerts.map(a => [a.id, a.level]), [["y", 2], ["o", 3], ["r", 4], ["case", 3]]);
  assert.equal(r.dropped, 7);
  assert.equal(r.droppedWhy.level, 7);
});

test("drop rule: no usable start time", () => {
  const bad = [undefined, null, {}, { interval: [] }, { interval: [null, "2026-11-25T06:00:00+00:00"] }, { interval: ["tomorrow"] },
    { interval: ["12"] }, { interval: ["2026-11-24"] }, { interval: [1700000000000] }, { interval: "2026-11-24T06:00:00+00:00" },
    { interval: ["2026-11-24T06:00:00+00:00", "garbage"] },                                       // an end that is not a time
    { interval: ["2026-11-25T06:00:00+00:00", "2026-11-24T06:00:00+00:00"] },                   // ends before it starts
    "now", 5, [], { from_offset_h: 1 }];                                                         // offsets only count with a base time
  const r = parseAlerts(coll(...bad.map((w, i) => feature({ id: `w${i}` }, { when: w }))));
  assert.equal(r.alerts.length, 0, JSON.stringify(r.alerts.map(a => a.id)));
  assert.equal(r.dropped, bad.length);
  assert.equal(r.droppedWhy.time, bad.length);
});

test("a missing end is kept as null; the start is read with its offset", () => {
  const r = parse(feature({ id: "open" }, { when: { interval: ["2026-11-24T06:00:00+01:00"] } }),
    feature({ id: "nullend" }, { when: { interval: ["2026-11-24T06:00:00Z", null] } }));
  assert.deepEqual(r.alerts.map(a => a.to), [null, null]);
  assert.equal(r.alerts[0].from, T("2026-11-24T05:00:00Z"));
  assert.equal(r.alerts[1].from, T("2026-11-24T06:00:00Z"));
});

test("drop rule: no usable area", () => {
  const ok = SQUARE;
  const bad = [undefined, null, {}, [], "Polygon", { type: "Point", coordinates: [10, 60] }, { type: "LineString", coordinates: [[10, 60], [11, 61]] },
    { type: "GeometryCollection", geometries: [] }, { type: "Polygon" }, { type: "Polygon", coordinates: null }, { type: "Polygon", coordinates: [] },
    { type: "Polygon", coordinates: [[]] }, { type: "Polygon", coordinates: [[[10, 60], [11, 60]]] },                   // two corners are not an area
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], [11, 95], [10, 60]]] },                                       // latitude 95
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], [200, 61], [10, 60]]] },                                      // longitude 200
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], [1e308, 61], [10, 60]]] },
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], [NaN, 61], [10, 60]]] },
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], [Infinity, 61], [10, 60]]] },
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], ["11", "61"], [10, 60]]] },
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], [11], [10, 60]]] },
    { type: "Polygon", coordinates: [[[10, 60], [11, 60], null, [10, 60]]] },
    { type: "Polygon", coordinates: [ok[0], "hole"] },
    { type: "Polygon", coordinates: "x" },
    { type: "MultiPolygon", coordinates: [] },
    { type: "MultiPolygon", coordinates: [ok, [[]]] },                                                                  // one bad part spoils it
    { type: "MultiPolygon", coordinates: ok }];                                                                         // a Polygon's coordinates, not a MultiPolygon's
  const r = parseAlerts(coll(...bad.map((g, i) => feature({ id: `g${i}` }, { geometry: g }))));
  assert.equal(r.alerts.length, 0, JSON.stringify(r.alerts.map(a => a.id)));
  assert.equal(r.droppedWhy.geometry, bad.length);
  const good = parse(feature({ id: "p" }), feature({ id: "mp" }, { geometry: { type: "MultiPolygon", coordinates: [ok, [[[20, 60], [21, 60], [21, 61], [20, 60]]]] } }),
    feature({ id: "3d" }, { geometry: { type: "Polygon", coordinates: [[[10, 60, 5], [11, 60, 5], [11, 61, 5], [10, 60, 5]]] } }));
  assert.deepEqual(good.alerts.map(a => a.id), ["p", "mp", "3d"]);
  assert.deepEqual(good.alerts[2].geometry.coordinates[0][0], [10, 60]);                 // positions are [lon, lat] only
});

test("drop rule: tests and cancellations are not warnings", () => {
  const r = parse(feature({ id: "ok" }), feature({ id: "test", status: "Test" }), feature({ id: "exercise", status: "Exercise" }),
    feature({ id: "cancel", type: "Cancel" }), feature({ id: "upd", type: "Update" }), feature({ id: "nostatus", status: undefined, type: undefined }));
  assert.deepEqual(r.alerts.map(a => a.id), ["ok", "upd", "nostatus"]);
  assert.equal(r.droppedWhy.status, 3);
});

test("dropped counts every kind of drop and adds up", () => {
  const r = parse(feature({ id: "ok" }), feature({ awareness_level: "1; green; Minor" }), feature({}, { when: null }), feature({}, { geometry: null }),
    feature({ status: "Test" }), null, 7, "x", [], { type: "Feature" }, { type: "Feature", properties: null });
  assert.equal(r.alerts.length, 1);
  assert.equal(r.dropped, 10);
  assert.deepEqual(r.droppedWhy, { shape: 6, status: 1, level: 1, time: 1, geometry: 1 });
  assert.equal(Object.values(r.droppedWhy).reduce((a, b) => a + b, 0), r.dropped);
});

test("texts are MET's own strings, only trimmed; anything else becomes an empty string", () => {
  const r = parse(feature({ title: "  Snø, gult nivå  ", description: "\n Snø.\nMer snø. \t", consequences: 5, instruction: null, area: undefined, event: " snow " }));
  const a = r.alerts[0];
  assert.equal(a.title, "Snø, gult nivå");
  assert.equal(a.description, "Snø.\nMer snø.");
  assert.deepEqual([a.consequences, a.instruction, a.area], ["", "", ""]);
  assert.equal(a.event, "snow");
  assert.equal(a.snow, true);
  const none = parse(feature({ id: undefined })).alerts[0];
  assert.equal(none.id, "feature-0");
});

test("only the events that are about snow are marked as snow", () => {
  const r = parse(...["snow", "blowingSnow", "ice", "icing", "rain", "wind", "stormSurge", "", undefined].map((event, i) => feature({ id: `e${i}`, event })));
  assert.deepEqual(r.alerts.map(a => a.snow), [true, true, false, false, false, false, false, false, false]);
});

test("parseAlerts: not a FeatureCollection gives { ok: false }; an empty one is ok", () => {
  for (const v of [null, undefined, 0, 5, "FeatureCollection", "", [], [coll()], {}, { type: "Feature" }, { type: "FeatureCollection" },
    { type: "FeatureCollection", features: null }, { type: "FeatureCollection", features: "x" }, { type: "FeatureCollection", features: {} },
    () => 1, Symbol("x")]) assert.deepEqual(parseAlerts(v), { ok: false }, String(typeof v));
  assert.deepEqual(parseAlerts({ type: "FeatureCollection", features: [] }), { ok: true, changed: null, alerts: [], dropped: 0,
    droppedWhy: { shape: 0, status: 0, level: 0, time: 0, geometry: 0 } });
  assert.equal(parseAlerts(coll()).changed, "2026-11-24T16:00:00+00:00");
  for (const lc of [undefined, null, 5, "", "  ", {}]) assert.equal(parseAlerts({ type: "FeatureCollection", features: [], lastChange: lc }).changed, null);
});

test("hostile input never throws", () => {
  const evil = { get type() { throw new Error("boom"); } };
  const evilFeature = { get properties() { throw new Error("boom"); } };
  const deep = []; let cur = deep; for (let i = 0; i < 50000; i++) { const n = []; cur.push(n); cur = n; }
  for (const v of [evil, coll(evilFeature, feature({ id: "ok" })), coll(feature({}, { geometry: { type: "Polygon", coordinates: deep } })),
    coll(feature({ id: {} , title: {}, event: [] })), { type: "FeatureCollection", features: new Array(3) }, coll(feature({}, { when: { interval: evil } }))]) {
    assert.doesNotThrow(() => parseAlerts(v));
  }
  const r = parseAlerts(coll(evilFeature, feature({ id: "ok" })));
  assert.deepEqual(r.alerts.map(a => a.id), ["ok"]);
  assert.equal(r.dropped, 1);
});

test("the example file: relative hours count only when a base time is given", () => {
  const ex = read("../../app/data/weather_example.json");
  assert.equal(ex.synthetic, true);
  assert.equal(ex._note, "Synthetic example for demonstration. Not issued by MET.");
  assert.equal(parseAlerts(ex).alerts.length, 0);                                    // no base time: no start time, so dropped
  assert.equal(parseAlerts(ex).droppedWhy.time, ex.features.length);
  const base = T("2026-11-24T12:00:00Z");
  const r = parseAlerts(ex, { baseMs: base });
  assert.equal(r.dropped, 0);
  assert.equal(r.alerts.length, 2);
  assert.deepEqual(r.alerts.map(a => [a.level, a.snow]).sort(), [[2, true], [3, true]]);
  for (const a of r.alerts) {
    for (const k of ["title", "description", "consequences", "instruction", "area"]) assert.ok(a[k].startsWith("Syntetisk eksempel: "), `${a.id} ${k}`);
    assert.ok(a.from <= base && a.to > base, "the example is in force at the base time");
  }
  const win = parseAlerts({ type: "FeatureCollection", features: [feature({}, { when: { from_offset_h: -2, to_offset_h: 30 } })] }, { baseMs: base }).alerts[0];
  assert.equal(win.from, base - 2 * 3600000);
  assert.equal(win.to, base + 30 * 3600000);
  const open = parseAlerts({ type: "FeatureCollection", features: [feature({}, { when: { from_offset_h: 1 } })] }, { baseMs: base }).alerts[0];
  assert.equal(open.to, null);
  for (const b of [NaN, "x", null, Infinity]) assert.equal(parseAlerts(ex, { baseMs: b }).alerts.length, 0, String(b));
  assert.equal(parseAlerts(ex, null).ok, true);
  assert.equal(parseAlerts(ex, "x").ok, true);
  // a real time interval wins over offsets
  const both = parseAlerts({ type: "FeatureCollection", features: [feature({}, { when: { interval: ["2026-11-24T06:00:00Z", "2026-11-25T06:00:00Z"], from_offset_h: 5 } })] }, { baseMs: base }).alerts[0];
  assert.equal(both.from, T("2026-11-24T06:00:00Z"));
});

test("the example covers the labelled situation's municipalities, Lillehammer and Øyer", () => {
  const ex = read("../../app/data/weather_example.json");
  const { alerts } = parseAlerts(ex, { baseMs: T("2026-11-24T12:00:00Z") });
  const munis = read("../../app/data/municipalities.geojson").features;
  const center = id => munis.find(f => f.properties.id === id).properties.center;
  for (const [id, name] of [["3403", "Hamar"], ["3405", "Lillehammer"], ["3440", "Øyer"]]) {
    const [lon, lat] = center(id);
    assert.ok(alertsAt(alerts, lat, lon, T("2026-11-24T12:00:00Z")).length >= 1, `${name} is not covered`);
  }
});

// ---- alertsAt ----------------------------------------------------------------------------------------------------
const alertsOf = (...f) => parse(...f).alerts;
const NOW = T("2026-11-24T12:00:00+00:00");

test("alertsAt: inside, outside, on the edge", () => {
  const a = alertsOf(feature());
  assert.equal(alertsAt(a, 60.5, 10.5, NOW).length, 1);
  assert.equal(alertsAt(a, 61.5, 10.5, NOW).length, 0);
  assert.equal(alertsAt(a, 60.5, 11.5, NOW).length, 0);
  assert.equal(alertsAt(a, 60.5, 11, NOW).length, 1);            // on the edge counts as inside
  assert.equal(alertsAt(a, 60, 10, NOW).length, 1);              // a corner
  assert.equal(alertsAt(a, 59.9999, 10.5, NOW).length, 0);
  assert.deepEqual(alertsAt([], 60.5, 10.5, NOW), []);
});

test("alertsAt: a point in a hole is outside; a point on the hole's edge is inside", () => {
  const hole = [[10.4, 60.4], [10.6, 60.4], [10.6, 60.6], [10.4, 60.6], [10.4, 60.4]];
  const a = alertsOf(feature({}, { geometry: { type: "Polygon", coordinates: [SQUARE[0], hole] } }));
  assert.equal(alertsAt(a, 60.5, 10.5, NOW).length, 0);
  assert.equal(alertsAt(a, 60.5, 10.4, NOW).length, 1);
  assert.equal(alertsAt(a, 60.2, 10.2, NOW).length, 1);
});

test("alertsAt: a MultiPolygon covers each of its parts", () => {
  const a = alertsOf(feature({}, { geometry: { type: "MultiPolygon", coordinates: [SQUARE, [[[20, 60], [21, 60], [21, 61], [20, 61], [20, 60]]]] } }));
  assert.equal(alertsAt(a, 60.5, 10.5, NOW).length, 1);
  assert.equal(alertsAt(a, 60.5, 20.5, NOW).length, 1);
  assert.equal(alertsAt(a, 60.5, 15, NOW).length, 0);
});

test("alertsAt: ended alerts are left out, alerts that start later are kept", () => {
  const a = alertsOf(
    feature({ id: "past" }, { when: { interval: ["2026-11-23T00:00:00Z", "2026-11-24T11:59:59Z"] } }),
    feature({ id: "endsNow" }, { when: { interval: ["2026-11-23T00:00:00Z", "2026-11-24T12:00:00Z"] } }),
    feature({ id: "current" }, { when: { interval: ["2026-11-24T00:00:00Z", "2026-11-24T12:00:01Z"] } }),
    feature({ id: "startsNow" }, { when: { interval: ["2026-11-24T12:00:00Z", "2026-11-25T00:00:00Z"] } }),
    feature({ id: "later" }, { when: { interval: ["2026-11-26T00:00:00Z", "2026-11-27T00:00:00Z"] } }),
    feature({ id: "open" }, { when: { interval: ["2026-11-20T00:00:00Z"] } }));
  assert.deepEqual(alertsAt(a, 60.5, 10.5, NOW).map(x => x.id), ["open", "current", "startsNow", "later"]);
});

test("alertsAt: highest level first, then earliest start, then id", () => {
  const w = (id, level, from) => feature({ id, awareness_level: level }, { when: { interval: [from, "2026-11-30T00:00:00Z"] } });
  const a = alertsOf(w("b", "2; yellow; Moderate", "2026-11-24T00:00:00Z"), w("c", "4; red; Extreme", "2026-11-25T00:00:00Z"),
    w("d", "3; orange; Severe", "2026-11-26T00:00:00Z"), w("e", "3; orange; Severe", "2026-11-24T06:00:00Z"),
    w("f", "2; yellow; Moderate", "2026-11-23T00:00:00Z"), w("a", "2; yellow; Moderate", "2026-11-23T00:00:00Z"));
  assert.deepEqual(alertsAt(a, 60.5, 10.5, NOW).map(x => x.id), ["c", "e", "d", "a", "f", "b"]);
  assert.deepEqual(a.map(x => x.id), ["b", "c", "d", "e", "f", "a"], "the input list is not reordered");
});

test("alertsAt: the alerts come back as they are, and a bad point, time or list gives an empty list", () => {
  const a = alertsOf(feature());
  assert.equal(alertsAt(a, 60.5, 10.5, NOW)[0], a[0]);
  for (const [la, lo, n] of [[NaN, 10.5, NOW], [60.5, NaN, NOW], [60.5, 10.5, NaN], ["60.5", 10.5, NOW], [60.5, "10.5", NOW], [60.5, 10.5, "x"],
    [91, 10.5, NOW], [-91, 10.5, NOW], [60.5, 181, NOW], [60.5, -181, NOW], [Infinity, 10.5, NOW], [null, null, null], [undefined, undefined, undefined],
    [60.5, 10.5, undefined]]) assert.deepEqual(alertsAt(a, la, lo, n), [], JSON.stringify([la, lo, n]));
  for (const bad of [null, undefined, "x", 5, {}, [null], [5], ["x"], [{}], [{ from: 0, to: null, level: 2, geometry: null }], [{ from: 0, to: null, bbox: [0, 0, 90, 90], geometry: { type: "Polygon", coordinates: [[["a"]]] } }]])
    assert.doesNotThrow(() => alertsAt(bad, 60.5, 10.5, NOW));
  assert.deepEqual(alertsAt(null, 60.5, 10.5, NOW), []);
});

test("MET's own word for the event is kept as the name, in the language MET sent", () => {
  assert.deepEqual(parseAlerts(sample()).alerts.map(a => a.name).sort(), ["Is", "Kraftig snøfokk", "Snø"]);
  assert.equal(parse(feature()).alerts[0].name, feature().properties.eventAwarenessName || "");
});
