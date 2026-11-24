import test from "node:test";
import assert from "node:assert/strict";
import { STALE_HOURS, SIZES, prepareRiver, stationsNear, readFlow, flowBand, reached } from "../../app/js/river.js";
import { haversine } from "../../app/js/geo.js";

const COLUMNS = ["id", "name", "river", "municipality_id", "lat", "lon", "masl", "qm", "q5", "q50"];
const row = (id, lat, lon, qm = 100, q5 = 150, q50 = 220, name = "Station " + id) => [id, name, "Some river", "3440", lat, lon, 180, qm, q5, q50];
const file = (rows, over = {}) => ({
  retrieved: "2026-11-20T08:00:00+00:00", source: "NVE HydAPI", credit: "Kilde: NVE (HydAPI)", unit: "m3/s",
  sizes: { qm: "mean annual flow", q5: "5-year flood", q50: "50-year flood" }, columns: COLUMNS, rows, ...over,
});
const GOOD = file([["2.145.0", "Losna", "Gudbrandsdalslågen", "3440", 61.33, 10.28, 180, 1100.0, 1500.0, 2200.0],
  ["12.70.0", "Hunderfossen", "Gudbrandsdalslågen", "3405", 61.23, 10.47, 120, 400, 700, 1000]]);
const clone = o => JSON.parse(JSON.stringify(o));
const deepFreeze = o => {
  if (o && typeof o === "object" && !Object.isFrozen(o)) { Object.freeze(o); Object.values(o).forEach(deepFreeze); }
  return o;
};

// ---- prepareRiver -------------------------------------------------------------------------------------------------------
test("STALE_HOURS is 6", () => {
  assert.equal(STALE_HOURS, 6);
});

test("prepareRiver reads the documented file", () => {
  assert.deepEqual(prepareRiver(GOOD), {
    retrieved: "2026-11-20T08:00:00+00:00", credit: "Kilde: NVE (HydAPI)",
    sizes: { qm: "mean annual flow", q5: "5-year flood", q50: "50-year flood" },
    stations: [
      { id: "2.145.0", name: "Losna", river: "Gudbrandsdalslågen", muni: "3440", lat: 61.33, lon: 10.28, masl: 180, qm: 1100, q5: 1500, q50: 2200 },
      { id: "12.70.0", name: "Hunderfossen", river: "Gudbrandsdalslågen", muni: "3405", lat: 61.23, lon: 10.47, masl: 120, qm: 400, q5: 700, q50: 1000 },
    ],
  });
});

test("prepareRiver: the columns may come in any order", () => {
  const order = ["q50", "lon", "id", "masl", "qm", "river", "lat", "q5", "name", "municipality_id"];
  const rows = GOOD.rows.map(r => order.map(c => r[COLUMNS.indexOf(c)]));
  assert.deepEqual(prepareRiver(file(rows, { columns: order })), prepareRiver(GOOD));
});

test("prepareRiver: a file with a column missing is not usable; name, river, municipality and masl may be missing", () => {
  for (const gone of ["id", "lat", "lon", "qm", "q5", "q50"]) {
    const at = COLUMNS.indexOf(gone);
    assert.equal(prepareRiver(file(GOOD.rows.map(r => r.filter((_, i) => i !== at)), { columns: COLUMNS.filter(c => c !== gone) })), null, gone);
  }
  const keep = ["id", "lat", "lon", "qm", "q5", "q50"];
  const slim = prepareRiver(file([["a", 61, 10, 1, 2, 3]], { columns: keep }));
  assert.deepEqual(slim.stations, [{ id: "a", name: null, river: null, muni: null, lat: 61, lon: 10, masl: null, qm: 1, q5: 2, q50: 3 }]);
});

test("prepareRiver: a row is kept only with an id, a valid position and 0 < qm < q5 < q50", () => {
  const good = row("g", 61, 10);
  const bad = [row("a", 91, 10), row("b", -91, 10), row("c", 61, 181), row("d", 61, -181), row("e", "61", 10), row("f", 61, null), row("g2", NaN, 10),
    row("h", 61, Infinity), row("i", 61, 10, 0, 150, 220), row("j", 61, 10, -5, 150, 220), row("k", 61, 10, 100, 100, 220),
    row("l", 61, 10, 100, 150, 150), row("m", 61, 10, 100, 90, 220), row("n", 61, 10, 100, 150, 120), row("o", 61, 10, 220, 150, 100),
    row("p", 61, 10, "100", 150, 220), row("q", 61, 10, 100, null, 220), row("r", 61, 10, 100, 150, NaN), row("s", 61, 10, 100, 150, Infinity),
    row("", 61, 10), row(null, 61, 10), row(5, 61, 10), row("  ", 61, 10), [], null, 5, "x", {}];
  const got = prepareRiver(file([...bad, good]));
  assert.deepEqual(got.stations.map(s => s.id), ["g"]);
  assert.equal(prepareRiver(file(bad)), null);
  // the edges of the earth are valid positions, and a flow just above zero is a size
  const edge = prepareRiver(file([row("e1", 90, 180, 0.001, 0.002, 0.003), row("e2", -90, -180)]));
  assert.deepEqual(edge.stations.map(s => s.id), ["e1", "e2"]);
});

test("prepareRiver: a repeated id keeps the first row; other columns that are not text or numbers become null", () => {
  const got = prepareRiver(file([row("a", 61, 10, 1, 2, 3, "First"), row("a", 62, 11, 1, 2, 3, "Second"),
    ["b", 5, {}, 3440, 61, 10, "high", 1, 2, 3]]));
  assert.deepEqual(got.stations.map(s => [s.id, s.name]), [["a", "First"], ["b", null]]);
  assert.deepEqual([got.stations[1].river, got.stations[1].muni, got.stations[1].masl], [null, null, null]);
});

test("prepareRiver: retrieved, credit and sizes are text or null", () => {
  const got = prepareRiver(file(GOOD.rows, { retrieved: 5, credit: {}, sizes: null }));
  assert.deepEqual([got.retrieved, got.credit, got.sizes], [null, null, { qm: null, q5: null, q50: null }]);
  assert.equal(prepareRiver(file(GOOD.rows, { sizes: { qm: "a", q5: 5 } })).sizes.q5, null);
  assert.equal(prepareRiver(file(GOOD.rows, { credit: "  " })).credit, null);
});

test("prepareRiver gives null for something that is not a station file", () => {
  for (const bad of [undefined, null, 5, "x", [], [GOOD], {}, { columns: COLUMNS }, { rows: [] }, { columns: "id", rows: [] }, { columns: COLUMNS, rows: {} },
    { columns: COLUMNS, rows: [] }, file([]), file([null, 5, "x"]), file("x"), file(GOOD.rows, { columns: null })]) {
    assert.equal(prepareRiver(bad), null, JSON.stringify(bad));
  }
});

test("prepareRiver never throws on hostile input", () => {
  const hostile = [{ get columns() { throw new Error("no"); }, rows: [] }, { columns: COLUMNS, get rows() { throw new Error("no"); } },
    file([{ get 0() { throw new Error("no"); } }]), file([new Proxy([], { get() { throw new Error("no"); } })]),
    file(GOOD.rows, { columns: [null, 5, {}, [], "id", "id", "__proto__", "constructor"] }),
    JSON.parse('{"columns": ["id","lat","lon","qm","q5","q50","__proto__"], "rows": [["a",61,10,1,2,3,{"x":1}]]}'), () => 1, Symbol("s"), 5n];
  for (const h of hostile) assert.doesNotThrow(() => prepareRiver(h));
  assert.equal(prepareRiver(hostile[0]), null);
  assert.equal(prepareRiver(hostile[1]), null);
  assert.deepEqual(prepareRiver(hostile[5]).stations.map(s => s.id), ["a"]);
});

test("prepareRiver does not change the file it is given, and the result shares nothing with it", () => {
  const doc = clone(GOOD), copy = clone(GOOD);
  deepFreeze(doc);
  const got = prepareRiver(doc);
  assert.deepEqual(clone(doc), copy);
  got.stations[0].name = "changed";
  assert.equal(doc.rows[0][1], "Losna");
});

// ---- stationsNear -------------------------------------------------------------------------------------------------------
const OFF = 0.0045;   // about 500 m of latitude
const INDEX = prepareRiver(file([row("near", 61 + OFF, 10), row("mid", 61 + 5 * OFF, 10), row("far", 61 + 80 * OFF, 10), row("west", 61, 10 - 3 * OFF)]));

test("stationsNear: nearest first, each with its distance in metres", () => {
  const got = stationsNear(INDEX, 61, 10);
  assert.deepEqual(got.map(s => s.id), ["near", "west", "mid"]);
  for (const s of got) assert.equal(s.d, haversine(61, 10, s.lat, s.lon));
  assert.ok(got[0].d > 400 && got[0].d < 600);
  assert.ok(got[0].d < got[1].d && got[1].d < got[2].d);
  assert.deepEqual(got[0], { ...INDEX.stations[0], d: got[0].d });                    // everything else about the station comes along
});

test("stationsNear: at most n, and only those within the distance; the boundary is inside", () => {
  assert.deepEqual(stationsNear(INDEX, 61, 10, 30000, 1).map(s => s.id), ["near"]);
  assert.deepEqual(stationsNear(INDEX, 61, 10, 30000, 2).map(s => s.id), ["near", "west"]);
  assert.deepEqual(stationsNear(INDEX, 61, 10, 30000, 10).map(s => s.id), ["near", "west", "mid"]);       // "far" is about 40 km away
  assert.deepEqual(stationsNear(INDEX, 61, 10, 100000, 10).map(s => s.id), ["near", "west", "mid", "far"]);
  assert.deepEqual(stationsNear(INDEX, 61, 10, 1000, 10).map(s => s.id), ["near", "west"]);
  assert.deepEqual(stationsNear(INDEX, 61, 10, 100, 10), []);
  const d = haversine(61, 10, 61 + OFF, 10);
  assert.deepEqual(stationsNear(INDEX, 61, 10, d, 1).map(s => s.id), ["near"]);                           // exactly at the distance counts
  assert.deepEqual(stationsNear(INDEX, 61, 10, d - 0.001, 1), []);
  assert.deepEqual(stationsNear(INDEX, 61, 10, 0, 1), []);
  assert.deepEqual(stationsNear(INDEX, 61 + OFF, 10, 0, 1).map(s => [s.id, s.d]), [["near", 0]]);         // at the station itself
});

test("stationsNear: the defaults are 30 km and 3", () => {
  const far = prepareRiver(file([1, 2, 3, 4, 5].map(i => row("s" + i, 61 + i * 0.01, 10)).concat([row("out", 61.3, 10)])));
  assert.deepEqual(stationsNear(far, 61, 10).map(s => s.id), ["s1", "s2", "s3"]);
  assert.deepEqual(stationsNear(far, 61, 10, undefined, undefined).map(s => s.id), ["s1", "s2", "s3"]);
  const edge = prepareRiver(file([row("in", 61 + 29900 / 111195, 10), row("out", 61 + 30100 / 111195, 10)]));
  assert.deepEqual(stationsNear(edge, 61, 10).map(s => s.id), ["in"]);
});

test("stationsNear: a tie in distance goes to the lower id, whatever the order in the file", () => {
  const rows = [row("c", 61.01, 10), row("a", 61.01, 10), row("b", 61.01, 10), row("a2", 61.01, 10), row("10", 61.01, 10), row("9", 61.01, 10)];
  const want = ["10", "9", "a", "a2", "b", "c"];                       // plain text order, not numeric
  assert.deepEqual(stationsNear(prepareRiver(file(rows)), 61, 10, 5000, 10).map(s => s.id), want);
  assert.deepEqual(stationsNear(prepareRiver(file([...rows].reverse())), 61, 10, 5000, 10).map(s => s.id), want);
  assert.deepEqual(stationsNear(prepareRiver(file(rows)), 61, 10, 5000, 2).map(s => s.id), ["10", "9"]);
  // a nearer station still beats a lower id
  const mixed = prepareRiver(file([row("a", 61.02, 10), row("z", 61.01, 10)]));
  assert.deepEqual(stationsNear(mixed, 61, 10).map(s => s.id), ["z", "a"]);
});

test("stationsNear gives [] for a bad point, index, distance or count", () => {
  for (const [lat, lon] of [[NaN, 10], [61, NaN], [Infinity, 10], ["61", 10], [61, "10"], [null, null], [undefined, undefined], [91, 10], [-91, 10], [61, 181],
    [61, -181], [{}, []], [true, false]]) {
    assert.deepEqual(stationsNear(INDEX, lat, lon), [], `${lat} ${lon}`);
  }
  for (const idx of [undefined, null, 5, "x", [], {}, { stations: "x" }, { stations: {} }, { stations: [] }]) assert.deepEqual(stationsNear(idx, 61, 10), []);
  for (const m of [-1, NaN, Infinity, -Infinity, "5000", null, true, {}, []]) assert.deepEqual(stationsNear(INDEX, 61, 10, m), [], String(m));
  for (const n of [0, -1, 1.5, NaN, Infinity, "3", null, true, {}]) assert.deepEqual(stationsNear(INDEX, 61, 10, 30000, n), [], String(n));
  assert.deepEqual(stationsNear(), []);
});

test("stationsNear skips junk rows in a hand-made index, never throws, and does not change the index", () => {
  const rough = { stations: [null, 5, "x", [], {}, { id: "a" }, { id: "b", lat: "61", lon: 10 }, { id: "", lat: 61, lon: 10 }, { id: "ok", lat: 61.01, lon: 10 },
    { get id() { throw new Error("no"); } }] };
  let got;
  assert.doesNotThrow(() => { got = stationsNear(rough, 61, 10); });
  assert.deepEqual(got, []);                                           // the last row throws: nothing is claimed
  rough.stations.pop();
  assert.deepEqual(stationsNear(rough, 61, 10).map(s => s.id), ["ok"]);
  const index = clone(INDEX), copy = clone(INDEX);
  deepFreeze(index);
  const r = stationsNear(index, 61, 10);
  assert.deepEqual(clone(index), copy);
  r[0].name = "changed";
  assert.equal(index.stations[0].name, copy.stations[0].name);          // the result holds copies
});

// ---- readFlow -----------------------------------------------------------------------------------------------------------
const NOW = Date.parse("2026-11-24T16:30:00+00:00");
const HOUR = 3600000;
const reply = (over = {}) => ({ ok: true, retrieved: "2026-11-24T16:20:00+00:00", station: "2.145.0", time: "2026-11-24T16:00:00+00:00", flow: 45.2, unit: "m3/s", ...over });
const at = (ms, over = {}) => readFlow(reply({ time: new Date(ms).toISOString(), ...over }), NOW);

test("readFlow reads the documented answer", () => {
  assert.deepEqual(readFlow(reply(), NOW), { ok: true, station: "2.145.0", flow: 45.2, time: Date.parse("2026-11-24T16:00:00Z"), ageH: 0.5, stale: false });
  assert.equal(readFlow(reply({ time: "2026-11-24T17:00:00+01:00" }), NOW).time, Date.parse("2026-11-24T16:00:00Z"));      // offsets are honoured
});

test("readFlow: flow is a finite number of at least 0, else null; the answer stays", () => {
  for (const v of [0, 0.0, 1e-9, 45.2, 20000]) assert.equal(readFlow(reply({ flow: v }), NOW).flow, v, String(v));
  for (const v of [-0.001, -5, NaN, Infinity, -Infinity, "45.2", "", null, undefined, true, [], [4], {}]) {
    const r = readFlow(reply({ flow: v }), NOW);
    assert.equal(r.ok, true);
    assert.equal(r.flow, null, String(v));
    assert.equal(r.stale, false);
  }
  assert.equal(readFlow({ ok: true, station: "a" }, NOW).flow, null);
});

test("readFlow: the age and staleness boundaries", () => {
  const six = STALE_HOURS * HOUR;
  assert.deepEqual([at(NOW).ageH, at(NOW).stale], [0, false]);
  assert.deepEqual([at(NOW - HOUR).ageH, at(NOW - HOUR).stale], [1, false]);
  assert.deepEqual([at(NOW - six).ageH, at(NOW - six).stale], [6, false]);                   // exactly six hours is still "now"
  assert.deepEqual([at(NOW - six - 1000).stale, at(NOW - six - 1000).ageH > 6], [true, true]);
  assert.equal(at(NOW - 5 * HOUR - 59 * 60000).stale, false);
  assert.equal(at(NOW - 24 * HOUR).stale, true);
  assert.equal(at(NOW - 24 * HOUR).ageH, 24);
  // ahead of the clock: up to an hour is a clock that is a little off, more is not a measurement we can call now
  assert.deepEqual([at(NOW + 1000).ageH < 0, at(NOW + 1000).stale], [true, false]);
  assert.deepEqual([at(NOW + HOUR).ageH, at(NOW + HOUR).stale], [-1, false]);
  assert.deepEqual([at(NOW + HOUR + 1000).stale, at(NOW + HOUR + 1000).ageH < -1], [true, true]);
  assert.equal(at(NOW + 5 * HOUR).stale, true);
});

test("readFlow: no usable time is stale, with the flow still given", () => {
  for (const t of [null, undefined, "", "yesterday", "2026-11-24", "2026-13-45T00:00:00Z", "16:00", 5, NaN, {}, [], true, "5", "2026"]) {
    const r = readFlow(reply({ time: t }), NOW);
    assert.deepEqual([r.ok, r.flow, r.time, r.ageH, r.stale], [true, 45.2, null, null, true], String(t));
  }
  assert.equal(readFlow({ ok: true, station: "a", flow: 3 }, NOW).stale, true);
});

test("readFlow: when the clock is not a number the measurement cannot be called recent", () => {
  for (const now of [undefined, null, NaN, Infinity, "now", {}, []]) {
    const r = readFlow(reply(), now);
    assert.deepEqual([r.ok, r.flow, r.ageH, r.stale], [true, 45.2, null, true], String(now));
    assert.equal(r.time, Date.parse("2026-11-24T16:00:00Z"));
  }
  assert.deepEqual(readFlow(reply()), readFlow(reply(), undefined));
});

test("readFlow: a failure, or an answer with no station, is { ok: false }", () => {
  const NO = { ok: false };
  assert.deepEqual(readFlow({ ok: false, error: "NVE did not answer" }, NOW), NO);
  for (const bad of [undefined, null, 5, "x", [], [reply()], {}, { flow: 5 }, reply({ ok: "true" }), reply({ ok: 1 }), reply({ ok: undefined }), reply({ ok: false }),
    reply({ station: "" }), reply({ station: "  " }), reply({ station: null }), reply({ station: 2145 }), reply({ station: undefined }), reply({ station: {} })]) {
    assert.deepEqual(readFlow(bad, NOW), NO, JSON.stringify(bad));
  }
});

test("readFlow never throws on hostile input", () => {
  const boom = () => { throw new Error("no"); };
  const refused = [undefined, null, () => 1, Symbol("s"), 5n, JSON.stringify(reply()), { get ok() { return boom(); } },
    { ok: true, get station() { return boom(); } }, { ok: true, station: "a", get flow() { return boom(); } },
    { ok: true, station: "a", get time() { return boom(); } }, JSON.parse('{"__proto__": {"ok": true}, "station": "a"}')];
  for (const h of refused) {
    let r;
    assert.doesNotThrow(() => { r = readFlow(h, NOW); });
    assert.deepEqual(r, { ok: false });
  }
  // objects that are not numbers or text give null, and nothing is called on them
  const odd = readFlow(reply({ flow: { valueOf: boom }, time: { toString: boom } }), NOW);
  assert.deepEqual([odd.ok, odd.flow, odd.time, odd.stale], [true, null, null, true]);
  assert.doesNotThrow(() => readFlow(reply(), { valueOf: boom }));
});

test("readFlow does not change the answer it is given", () => {
  const a = reply(), copy = clone(a);
  deepFreeze(a);
  readFlow(a, NOW);
  assert.deepEqual(clone(a), copy);
});

// ---- flowBand -----------------------------------------------------------------------------------------------------------
const ST = { qm: 100, q5: 150, q50: 220 };

test("flowBand: the largest of NVE's sizes the flow has reached", () => {
  assert.deepEqual(flowBand(45.2, ST), { band: "below", share: 0.45 });
  assert.deepEqual(flowBand(0, ST), { band: "below", share: 0 });
  assert.deepEqual(flowBand(120, ST), { band: "qm", share: 1.2 });
  assert.deepEqual(flowBand(180, ST), { band: "q5", share: 1.8 });
  assert.deepEqual(flowBand(300, ST), { band: "q50", share: 3 });
  assert.deepEqual(flowBand(5000, ST), { band: "q50", share: 50 });
});

test("flowBand: the boundaries are exactly at qm, q5 and q50, and a size reached counts", () => {
  const eps = 1e-9;
  assert.equal(flowBand(100 - eps, ST).band, "below");
  assert.equal(flowBand(100, ST).band, "qm");
  assert.equal(flowBand(150 - eps, ST).band, "qm");
  assert.equal(flowBand(150, ST).band, "q5");
  assert.equal(flowBand(220 - eps, ST).band, "q5");
  assert.equal(flowBand(220, ST).band, "q50");
  assert.equal(flowBand(220 + eps, ST).band, "q50");
  assert.deepEqual(flowBand(100, ST), { band: "qm", share: 1 });
  assert.deepEqual(flowBand(150, ST), { band: "q5", share: 1.5 });
  assert.deepEqual(flowBand(220, ST), { band: "q50", share: 2.2 });
});

test("flowBand: share is the flow over qm, rounded to 2 decimals", () => {
  assert.equal(flowBand(33.3, { qm: 100, q5: 150, q50: 220 }).share, 0.33);
  assert.equal(flowBand(33.4, { qm: 100, q5: 150, q50: 220 }).share, 0.33);
  assert.equal(flowBand(33.6, { qm: 100, q5: 150, q50: 220 }).share, 0.34);
  assert.equal(flowBand(1, { qm: 3, q5: 4, q50: 5 }).share, 0.33);
  assert.equal(flowBand(2, { qm: 3, q5: 4, q50: 5 }).share, 0.67);
  assert.equal(flowBand(0.001, ST).share, 0);
  assert.equal(flowBand(1100, { qm: 1100, q5: 1500, q50: 2200 }).share, 1);
});

test("flowBand works on a station from prepareRiver", () => {
  const [losna] = prepareRiver(GOOD).stations;
  assert.deepEqual(flowBand(1499.9, losna), { band: "qm", share: 1.36 });
  assert.deepEqual(flowBand(1500, losna), { band: "q5", share: 1.36 });
  assert.deepEqual(flowBand(2200, losna), { band: "q50", share: 2 });
  assert.deepEqual(flowBand(45.2, losna), { band: "below", share: 0.04 });
});

test("flowBand is null with no usable flow or no usable sizes", () => {
  for (const f of [null, undefined, NaN, Infinity, -Infinity, -1, -0.001, "45", "", true, [], {}, 5n]) assert.equal(flowBand(f, ST), null, String(f));
  for (const s of [undefined, null, 5, "x", [], {}, { qm: 100 }, { qm: 100, q5: 150 }, { q5: 150, q50: 220 }, { qm: "100", q5: 150, q50: 220 },
    { qm: 0, q5: 150, q50: 220 }, { qm: -1, q5: 150, q50: 220 }, { qm: 100, q5: 100, q50: 220 }, { qm: 100, q5: 150, q50: 150 },
    { qm: 200, q5: 150, q50: 220 }, { qm: 100, q5: 300, q50: 220 }, { qm: NaN, q5: 150, q50: 220 }, { qm: 100, q5: 150, q50: Infinity },
    { qm: null, q5: null, q50: null }]) {
    assert.equal(flowBand(120, s), null, JSON.stringify(s));
  }
  assert.equal(flowBand(), null);
  assert.equal(flowBand(120, { get qm() { throw new Error("no"); }, q5: 150, q50: 220 }), null);
});

test("flowBand does not change the station it is given", () => {
  const s = deepFreeze({ ...ST });
  assert.doesNotThrow(() => flowBand(120, s));
  assert.deepEqual(s, ST);
});

// ---- SIZES and reached --------------------------------------------------------------------------------------------------
test("SIZES: NVE's three sizes, smallest first, and frozen", () => {
  assert.deepEqual([...SIZES], ["qm", "q5", "q50"]);
  assert.equal(Object.isFrozen(SIZES), true);
  assert.throws(() => SIZES.push("q100"), TypeError);
  assert.throws(() => { SIZES[0] = "x"; }, TypeError);
  assert.deepEqual([...SIZES], ["qm", "q5", "q50"]);
});

test("reached: exactly at a size counts, just under does not, for each of the three sizes", () => {
  const eps = 1e-9;
  for (const [size, value] of [["qm", 100], ["q5", 150], ["q50", 220]]) {
    assert.equal(reached(value, ST, size), true, size);
    assert.equal(reached(value + eps, ST, size), true, size);
    assert.equal(reached(value + 1000, ST, size), true, size);
    assert.equal(reached(value - eps, ST, size), false, size);
    assert.equal(reached(value - 1, ST, size), false, size);
    assert.equal(reached(0, ST, size), false, size);
  }
  // a flow between two sizes has reached the smaller one only
  assert.deepEqual(SIZES.map(size => reached(180, ST, size)), [true, true, false]);
  assert.deepEqual(SIZES.map(size => reached(99.99, ST, size)), [false, false, false]);
  assert.deepEqual(SIZES.map(size => reached(5000, ST, size)), [true, true, true]);
});

test("reached agrees with flowBand: the band is the largest size reached", () => {
  for (const flow of [0, 45.2, 99.999, 100, 120, 149.999, 150, 180, 219.999, 220, 5000]) {
    const band = flowBand(flow, ST).band;
    const largest = SIZES.filter(size => reached(flow, ST, size)).pop() || "below";
    assert.equal(band, largest, String(flow));
  }
});

test("reached works on a station from prepareRiver, and ignores other fields of the station", () => {
  const [losna] = prepareRiver(GOOD).stations;
  assert.equal(reached(1100, losna, "qm"), true);
  assert.equal(reached(1099.9, losna, "qm"), false);
  assert.equal(reached(1500, losna, "q5"), true);
  assert.equal(reached(2199, losna, "q50"), false);
  assert.equal(reached(2200, losna, "q50"), true);
});

test("reached is false for a size that is not one of NVE's three", () => {
  for (const size of ["q100", "Q5", "QM", " qm", "qm ", "q 5", "", "mean", "q500", "constructor", "__proto__", "toString", "length", "0", "1", 0, 1, 5,
    null, undefined, true, false, [], ["qm"], {}, { size: "qm" }, 5n, () => "qm", Symbol("qm"), { toString: () => "qm" }, { valueOf: () => "qm" }]) {
    assert.equal(reached(1000, ST, size), false, typeof size === "symbol" ? "symbol" : String(size));
  }
  assert.equal(reached(1000, ST), false);
});

test("reached is false for a flow that is not a finite number", () => {
  for (const f of [null, undefined, NaN, Infinity, -Infinity, "500", "", "1e3", true, false, [], [500], {}, { valueOf: () => 500 }, 5n, () => 500, Symbol("f")]) {
    for (const size of SIZES) assert.equal(reached(f, ST, size), false, typeof f === "symbol" ? "symbol" : String(f));
  }
  assert.equal(reached(), false);
});

test("reached is false for a station with bad or missing sizes", () => {
  for (const s of [undefined, null, 5, "x", [], {}, { qm: 100 }, { qm: 100, q5: 150 }, { q5: 150, q50: 220 }, { qm: "100", q5: 150, q50: 220 },
    { qm: 0, q5: 150, q50: 220 }, { qm: -1, q5: 150, q50: 220 }, { qm: 100, q5: 100, q50: 220 }, { qm: 100, q5: 150, q50: 150 },
    { qm: 200, q5: 150, q50: 220 }, { qm: 100, q5: 300, q50: 220 }, { qm: NaN, q5: 150, q50: 220 }, { qm: 100, q5: 150, q50: Infinity },
    { qm: null, q5: null, q50: null }, [100, 150, 220]]) {
    for (const size of SIZES) assert.equal(reached(1e6, s, size), false, JSON.stringify(s));
  }
  // every size is refused when only one of the three is bad, even if the asked-for size is fine
  assert.equal(reached(120, { qm: 100, q5: 150, q50: NaN }, "qm"), false);
  assert.equal(reached(120, { qm: 100, q5: 90, q50: 220 }, "qm"), false);
});

test("reached never throws on hostile input", () => {
  const boom = () => { throw new Error("no"); };
  const hostile = [{ get qm() { return boom(); }, q5: 150, q50: 220 }, { qm: 100, get q5() { return boom(); }, q50: 220 },
    { qm: 100, q5: 150, get q50() { return boom(); } }, new Proxy({}, { get: boom, has: boom, getPrototypeOf: boom }), new Proxy([], { get: boom }),
    JSON.parse('{"__proto__": {"qm": 100}, "q5": 150, "q50": 220}'), () => 1, Symbol("s"), 5n];
  for (const h of hostile) {
    for (const size of [...SIZES, "x"]) {
      let r;
      assert.doesNotThrow(() => { r = reached(1e6, h, size); });
      assert.equal(r, false);
    }
  }
  const junk = [undefined, null, 0, NaN, "", "qm", true, [], {}, () => 1, Symbol("s"), 5n, { valueOf: boom, toString: boom }];
  for (const a of junk) for (const b of junk) for (const c of junk) assert.doesNotThrow(() => reached(a, b, c));
});

test("reached does not change the station it is given", () => {
  const s = deepFreeze({ ...ST });
  assert.doesNotThrow(() => reached(120, s, "qm"));
  assert.deepEqual(s, ST);
});
