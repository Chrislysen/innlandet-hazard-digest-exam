import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { toUtm33, cellOf, readSnow, snowSummary, firstOver } from "../../app/js/snow.js";

const fixture = JSON.parse(readFileSync(new URL("./fixtures/utm33_points.json", import.meta.url), "utf8"));

// ---- toUtm33 ----------------------------------------------------------------------------------------------------

test("toUtm33 agrees with NVE's own UTM 33 numbers for 60 stations across Innlandet", () => {
  assert.deepEqual(fixture.columns, ["id", "lat", "lon", "x", "y"]);
  assert.equal(fixture.rows.length, 60);
  // the source gives degrees to five decimals (about 1 m) and metres as whole numbers, so 3 m is the honest limit
  let worst = 0, worstId = "";
  for (const [id, lat, lon, x, y] of fixture.rows) {
    const p = toUtm33(lat, lon);
    assert.ok(p, id);
    const d = Math.max(Math.abs(p.x - x), Math.abs(p.y - y));
    if (d > worst) { worst = d; worstId = id; }
    assert.ok(Math.abs(p.x - x) <= 3 && Math.abs(p.y - y) <= 3, `${id}: off by ${p.x - x} east, ${p.y - y} north`);
  }
  console.log(`largest difference to NVE: ${worst.toFixed(2)} m (${worstId})`);
});

test("toUtm33: on the central meridian x is exactly 500000, and the equator has y = 0", () => {
  for (const lat of [0, 1, 45, 60, 61.5, -30]) assert.equal(toUtm33(lat, 15).x, 500000, String(lat));
  assert.deepEqual(toUtm33(0, 15), { x: 500000, y: 0 });
  assert.equal(toUtm33(0, 12).y, 0);
  // north of the equator y grows with latitude; the meridian arc to 60 N is 6654072.8 m, times the scale factor 0.9996
  const y60 = toUtm33(60, 15).y;
  assert.ok(Math.abs(y60 - 6654072.82 * 0.9996) < 0.5, String(y60));
  assert.ok(toUtm33(61, 15).y > y60 && toUtm33(-1, 15).y < 0);
});

test("toUtm33: mirror images about the central meridian have the same y and mirrored x", () => {
  for (const [lat, d] of [[60, 3], [61.2, 5.5], [59, 8], [0.5, 2], [-20, 4]]) {
    const w = toUtm33(lat, 15 - d), e = toUtm33(lat, 15 + d);
    assert.ok(Math.abs(w.y - e.y) < 1e-6, `${lat} ${d}`);
    assert.ok(Math.abs(w.x - 500000 + (e.x - 500000)) < 1e-6, `${lat} ${d}`);
  }
  // west of the meridian: x below 500000; Innlandet lies there
  assert.ok(toUtm33(61, 10).x < 500000);
});

test("toUtm33 gives null, never a number or an error, for a point that is not a place", () => {
  for (const [lat, lon] of [[NaN, 10], [60, NaN], [Infinity, 10], [60, -Infinity], ["60", 10], [60, "10"], [null, 10], [60, undefined],
    [60, null], [{}, []], [[60], 10], [true, false], [91, 10], [-91, 10], [60, 181], [60, -181], [90, 15], [-90, 15], [60, 200], [60, 106],
    [60, -76]]) {
    assert.equal(toUtm33(lat, lon), null, `${lat} ${lon}`);
  }
  assert.equal(toUtm33(), null);
  assert.equal(toUtm33(1n, 2n), null);
  assert.equal(toUtm33(Symbol("a"), 1), null);
  // the edges of the valid range still work
  assert.ok(toUtm33(89, 15) && toUtm33(-89, 15) && toUtm33(60, 105) && toUtm33(60, -75));
});

// ---- cellOf -----------------------------------------------------------------------------------------------------

test("cellOf gives the centre of the 1 km square: whole kilometres plus 500 m", () => {
  for (const [id, lat, lon] of fixture.rows) {
    const c = cellOf(lat, lon), p = toUtm33(lat, lon);
    assert.equal(c.x % 1000, 500, id);
    assert.equal(c.y % 1000, 500, id);
    assert.ok(Math.abs(c.x - p.x) <= 500 && Math.abs(c.y - p.y) <= 500, id);
    assert.ok(Number.isInteger(c.x) && Number.isInteger(c.y), id);
  }
  // the rule written out once more for a point in the mountains
  const p = toUtm33(61.2, 8.6);
  const c = cellOf(61.2, 8.6);
  assert.deepEqual(c, { x: Math.floor(p.x / 1000) * 1000 + 500, y: Math.floor(p.y / 1000) * 1000 + 500 });
});

test("cellOf: a point on a kilometre line belongs to the square east of or north of it, one just past it to the other", () => {
  // x = 500000 exactly on the central meridian
  assert.deepEqual(cellOf(0, 15), { x: 500500, y: 500 });
  assert.equal(cellOf(60, 15).x, 500500);
  assert.equal(cellOf(60, 15 + 1e-6).x, 500500);
  assert.equal(cellOf(60, 15 - 1e-6).x, 499500);      // 1e-6 degree is about 5 cm here
  // find the latitude where y crosses 6 700 000 on the meridian, then step a hair either side
  let lo = 60, hi = 61;
  for (let i = 0; i < 80; i++) { const mid = (lo + hi) / 2; if (toUtm33(mid, 15).y < 6700000) lo = mid; else hi = mid; }
  assert.equal(cellOf(lo - 1e-7, 15).y, 6699500);
  assert.equal(cellOf(hi + 1e-7, 15).y, 6700500);
});

test("cellOf rounds down also where the numbers are negative", () => {
  // just south of the equator y is a little below 0: the square is -1000..0, centred -500
  assert.deepEqual(cellOf(-0.001, 15), { x: 500500, y: -500 });
  assert.deepEqual(cellOf(0, 15), { x: 500500, y: 500 });
  // far west on the equator x is below 0 (45 degrees west of the meridian): flooring must not truncate toward zero
  const p = toUtm33(0, -30), c = cellOf(0, -30);
  assert.ok(p.x < 0);
  assert.equal(c.x, Math.floor(p.x / 1000) * 1000 + 500);
  assert.ok(c.x < p.x + 1 && c.x > p.x - 1000);
  assert.equal(c.y, 500);
});

test("cellOf gives null for a bad point", () => {
  for (const [lat, lon] of [[NaN, 10], [60, NaN], ["60", "10"], [null, null], [95, 10], [60, 400], [90, 0]]) {
    assert.equal(cellOf(lat, lon), null, `${lat} ${lon}`);
  }
  assert.equal(cellOf(), null);
});

// ---- readSnow ---------------------------------------------------------------------------------------------------

const answer = (over = {}) => ({
  ok: true, retrieved: "2026-11-24T17:00:00+00:00", source: "NVE seNorge", credit: "Kilde: NVE (seNorge)",
  cell: { x: 269500, y: 6786500, masl: 810 }, today: "2026-11-24",
  days: [{ date: "2026-11-23", depth_cm: 5.8, new_cm: 0 }, { date: "2026-11-24", depth_cm: 5.7, new_cm: 0 },
    { date: "2026-11-30", depth_cm: 12.1, new_cm: 7.3 }],
  ...over,
});
const day = (date, depth_cm, new_cm) => ({ date, depth_cm, new_cm });
const NO = { ok: false };

test("readSnow reads the documented answer as NVE gives it", () => {
  assert.deepEqual(readSnow(answer()), {
    ok: true, masl: 810, today: "2026-11-24", retrieved: "2026-11-24T17:00:00+00:00", cell: { x: 269500, y: 6786500 },
    days: [{ date: "2026-11-23", depth: 5.8, fresh: 0, ahead: false }, { date: "2026-11-24", depth: 5.7, fresh: 0, ahead: false },
      { date: "2026-11-30", depth: 12.1, fresh: 7.3, ahead: true }],
  });
});

test("readSnow: ahead means a date after today, and days come sorted by date", () => {
  const r = readSnow(answer({ days: [day("2026-11-30", 3, 0), day("2026-11-25", 4, 0), day("2026-11-24", 5, 0), day("2026-11-01", 6, 0)] }));
  assert.deepEqual(r.days.map(d => d.date), ["2026-11-01", "2026-11-24", "2026-11-25", "2026-11-30"]);
  assert.deepEqual(r.days.map(d => d.ahead), [false, false, true, true]);
  // dates compare as dates across month and year ends
  const s = readSnow(answer({ today: "2026-12-31", days: [day("2027-01-01", 1, 0), day("2026-12-31", 2, 0), day("2026-12-30", 3, 0)] }));
  assert.deepEqual(s.days.map(d => [d.date, d.ahead]), [["2026-12-30", false], ["2026-12-31", false], ["2027-01-01", true]]);
});

test("readSnow: a date given twice keeps its first row", () => {
  const r = readSnow(answer({ days: [day("2026-11-24", 5, 1), day("2026-11-24", 99, 9), day("2026-11-23", 4, 0), day("2026-11-23", null, null)] }));
  assert.deepEqual(r.days.map(d => [d.date, d.depth, d.fresh]), [["2026-11-23", 4, 0], ["2026-11-24", 5, 1]]);
  // first wins even when the first is empty
  const e = readSnow(answer({ days: [day("2026-11-24", null, null), day("2026-11-24", 7, 2)] }));
  assert.deepEqual(e.days.map(d => [d.depth, d.fresh]), [[null, null]]);
});

test("readSnow: a row with no real date is dropped", () => {
  const bad = ["", "2026-11-3", "2026/11/30", "30-11-2026", "2026-13-01", "2026-00-10", "2026-02-30", "2026-11-31", "2025-02-29",
    " 2026-11-30", "2026-11-30 ", "2026-11-30T00:00:00Z", "20261130", null, undefined, 20261130, {}, [], ["2026-11-30"], true];
  const days = [day("2026-11-24", 5, 0), ...bad.map(d => ({ date: d, depth_cm: 1, new_cm: 1 })), { depth_cm: 1, new_cm: 1 }];
  assert.deepEqual(readSnow(answer({ days })).days.map(d => d.date), ["2026-11-24"]);
  // a real leap day is a day
  assert.deepEqual(readSnow(answer({ days: [day("2028-02-29", 1, 0)] })).days.map(d => d.date), ["2028-02-29"]);
});

test("readSnow: a negative, non-finite, absurd or non-number value becomes null; the row stays", () => {
  const vals = [-0.1, -5, NaN, Infinity, -Infinity, 2000.1, 1e9, "5", "", null, undefined, true, [], {}, [3]];
  for (const v of vals) {
    const r = readSnow(answer({ days: [day("2026-11-24", v, v)] }));
    assert.deepEqual(r.days, [{ date: "2026-11-24", depth: null, fresh: null, ahead: false }], String(v));
  }
  // depth and fresh are judged on their own
  assert.deepEqual(readSnow(answer({ days: [day("2026-11-24", 5, -1)] })).days[0], { date: "2026-11-24", depth: 5, fresh: null, ahead: false });
  assert.deepEqual(readSnow(answer({ days: [day("2026-11-24", null, 2)] })).days[0], { date: "2026-11-24", depth: null, fresh: 2, ahead: false });
  // the limits themselves are numbers: zero (bare ground) and 2000 cm
  const edge = readSnow(answer({ days: [day("2026-11-24", 0, 0), day("2026-11-25", 2000, 2000)] })).days;
  assert.deepEqual(edge.map(d => [d.depth, d.fresh]), [[0, 0], [2000, 2000]]);
  // missing keys
  assert.deepEqual(readSnow(answer({ days: [{ date: "2026-11-24" }] })).days, [{ date: "2026-11-24", depth: null, fresh: null, ahead: false }]);
});

test("readSnow: masl is a finite number or null; retrieved is the text or null", () => {
  for (const m of [null, undefined, NaN, Infinity, "810", {}, [], true]) {
    assert.equal(readSnow(answer({ cell: { x: 1, y: 2, masl: m } })).masl, null, String(m));
  }
  assert.equal(readSnow(answer({ cell: { x: 1, y: 2 } })).masl, null);
  assert.equal(readSnow(answer({ cell: { x: 1, y: 2, masl: 0 } })).masl, 0);
  assert.equal(readSnow(answer({ cell: { x: 1, y: 2, masl: -3 } })).masl, -3);
  for (const v of [undefined, null, 5, "", "  ", {}]) assert.equal(readSnow(answer({ retrieved: v })).retrieved, null, String(v));
});

test("readSnow: an answer that is not usable is { ok: false }", () => {
  assert.deepEqual(readSnow({ ok: false, error: "NVE did not answer" }), NO);
  assert.deepEqual(readSnow(answer({ ok: false })), NO);
  assert.deepEqual(readSnow(answer({ ok: "true" })), NO);
  assert.deepEqual(readSnow(answer({ ok: undefined })), NO);
  for (const t of [undefined, null, "", "2026-11-3", "2026-02-30", 20261124, "24 Nov 2026", {}, []]) {
    assert.deepEqual(readSnow(answer({ today: t })), NO, String(t));
  }
  for (const d of [undefined, null, "days", {}, 5, { length: 1, 0: day("2026-11-24", 1, 0) }]) assert.deepEqual(readSnow(answer({ days: d })), NO, String(d));
  // no square, no answer: the screen could not say which place it is about
  for (const c of [undefined, null, "x", [], {}, { x: 1 }, { x: "1", y: "2" }, { x: NaN, y: 2 }, { x: 1, y: Infinity }]) {
    assert.deepEqual(readSnow(answer({ cell: c })), NO, JSON.stringify(c));
  }
  // an empty list of days is an answer with nothing in it
  assert.deepEqual(readSnow(answer({ days: [] })).days, []);
});

test("readSnow never throws on hostile input", () => {
  const hostile = [null, undefined, [], [answer()], "", "ok", JSON.stringify(answer()), 0, 1, NaN, true, () => 1, Symbol("s"), 5n,
    { ok: true }, { ok: true, today: "2026-11-24" }, { ok: true, today: "2026-11-24", days: null },
    answer({ days: [null, undefined, 5, "x", [], [day("2026-11-24", 1, 0)], () => 0, { date: { toString() { throw new Error("no"); } } }] }),
    answer({ days: [{ get date() { throw new Error("no"); } }] }),
    answer({ cell: { get x() { throw new Error("no"); }, y: 1 } }),
    { ok: true, today: "2026-11-24", cell: { x: 1, y: 2 }, days: [{ date: "2026-11-24", depth_cm: { valueOf() { throw new Error("no"); } } }] },
    JSON.parse('{"__proto__": {"ok": true}, "today": "2026-11-24"}'),
    { ok: true, today: "2026-11-24", cell: { x: 1, y: 2 }, days: [[[[[[]]]]], { date: [[["2026-11-24"]]], depth_cm: [[[1]]] }] }];
  for (const h of hostile) {
    let r;
    assert.doesNotThrow(() => { r = readSnow(h); });
    assert.equal(typeof r.ok, "boolean");
  }
  // junk rows among good ones are skipped; the good ones stay
  const r = readSnow(answer({ days: [null, 5, [], day("2026-11-24", 4, 0), "x"] }));
  assert.deepEqual(r.days.map(d => d.depth), [4]);
});

test("readSnow does not change the answer it is given", () => {
  const a = answer({ days: [day("2026-11-30", 1, 0), day("2026-11-24", 2, 0)] });
  const copy = JSON.stringify(a);
  readSnow(a);
  assert.equal(JSON.stringify(a), copy);
});

// ---- snowSummary ------------------------------------------------------------------------------------------------

const sum = (days, today = "2026-11-24") => snowSummary(readSnow(answer({ today, days })));

test("snowSummary of the documented example", () => {
  assert.deepEqual(snowSummary(readSnow(answer())), {
    now: { date: "2026-11-24", depth: 5.7 }, peak: { date: "2026-11-30", depth: 12.1 }, freshAhead: 7.3,
    freshMax: { date: "2026-11-30", cm: 7.3 }, lastDate: "2026-11-30",
  });
});

test("snowSummary: now is today's depth, else the latest earlier day that has one, never a later day", () => {
  const past = [day("2026-11-20", 1, 0), day("2026-11-22", 3, 0), day("2026-11-23", null, 0)];
  assert.deepEqual(sum([...past, day("2026-11-26", 9, 0)]).now, { date: "2026-11-22", depth: 3 });        // today missing
  assert.deepEqual(sum([...past, day("2026-11-24", null, 0), day("2026-11-26", 9, 0)]).now, { date: "2026-11-22", depth: 3 });  // today empty
  assert.deepEqual(sum([...past, day("2026-11-24", 0, 0)]).now, { date: "2026-11-24", depth: 0 });         // bare ground is a number
  assert.equal(sum([day("2026-11-25", 4, 0), day("2026-11-26", 5, 0)]).now, null);                       // nothing up to today
  assert.equal(sum([day("2026-11-25", 4, 0)]).now, null);
});

test("snowSummary: no later day", () => {
  const s = sum([day("2026-11-23", 5.8, 0), day("2026-11-24", 5.7, 0)]);
  assert.deepEqual(s, { now: { date: "2026-11-24", depth: 5.7 }, peak: null, freshAhead: 0, freshMax: null, lastDate: "2026-11-24" });
  // later days with no depth do not make a peak and do not move lastDate
  const t = sum([day("2026-11-24", 5, 0), day("2026-11-25", null, 2), day("2026-11-26", null, null)]);
  assert.equal(t.peak, null);
  assert.equal(t.lastDate, "2026-11-24");
  assert.equal(t.freshAhead, 2);
  assert.deepEqual(t.freshMax, { date: "2026-11-25", cm: 2 });
});

test("snowSummary: peak looks only ahead, and on a tie the earliest day wins", () => {
  const s = sum([day("2026-11-24", 50, 0), day("2026-11-25", 8, 0), day("2026-11-26", 12, 0), day("2026-11-27", 12, 0), day("2026-11-28", 3, 0)]);
  assert.deepEqual(s.peak, { date: "2026-11-26", depth: 12 });        // not the 50 cm of today
  assert.deepEqual(sum([day("2026-11-24", 5, 0), day("2026-11-25", 0, 0), day("2026-11-26", 0, 0)]).peak, { date: "2026-11-25", depth: 0 });
  assert.equal(sum([day("2026-11-24", 5, 0), day("2026-11-25", 0, 0)]).now.depth, 5);
  // the order in the answer does not matter
  const r = sum([day("2026-11-27", 12, 0), day("2026-11-26", 12, 0), day("2026-11-24", 5, 0)]);
  assert.deepEqual(r.peak, { date: "2026-11-26", depth: 12 });
});

test("snowSummary: new snow is added up over the days after today and rounded to one decimal", () => {
  const f = (...v) => sum([day("2026-11-24", 5, 9), day("2026-11-23", 5, 9), ...v.map((x, i) => day(`2026-11-${25 + i}`, 5, x))]);
  assert.equal(f(0.1, 0.2).freshAhead, 0.3);               // not 0.30000000000000004
  assert.equal(f(1.04, 1.04).freshAhead, 2.1);             // 2.08
  assert.equal(f(0.04).freshAhead, 0);
  assert.equal(f(0.06).freshAhead, 0.1);
  assert.equal(f(7.3, 0, 2.2, null, 0.45).freshAhead, 10);
  assert.equal(f(0, 0).freshAhead, 0);
  assert.equal(f().freshAhead, 0);
  // today's and earlier new snow is not counted
  assert.equal(sum([day("2026-11-22", 5, 30), day("2026-11-24", 5, 20)]).freshAhead, 0);
});

test("snowSummary: freshMax is the day after today with the most new snow, when more than 0; the earliest on a tie", () => {
  const s = sum([day("2026-11-24", 5, 40), day("2026-11-25", 6, 2), day("2026-11-26", 8, 5.5), day("2026-11-27", 9, 5.5), day("2026-11-28", 9, 1)]);
  assert.deepEqual(s.freshMax, { date: "2026-11-26", cm: 5.5 });
  assert.equal(s.freshAhead, 14);
  assert.equal(sum([day("2026-11-24", 5, 0), day("2026-11-25", 5, 0)]).freshMax, null);
  assert.equal(sum([day("2026-11-24", 5, 0), day("2026-11-25", 5, null)]).freshMax, null);
  // the day's own number, not the rounded total
  assert.deepEqual(sum([day("2026-11-24", 5, 0), day("2026-11-25", 5, 0.06)]).freshMax, { date: "2026-11-25", cm: 0.06 });
  // a day with new snow but no depth still counts as new snow
  assert.deepEqual(sum([day("2026-11-24", 5, 0), day("2026-11-25", null, 3)]).freshMax, { date: "2026-11-25", cm: 3 });
});

test("snowSummary: lastDate is the last day that has a depth", () => {
  assert.equal(sum([day("2026-11-24", 5, 0), day("2026-11-29", 7, 0), day("2026-11-30", null, 1)]).lastDate, "2026-11-29");
  assert.equal(sum([day("2026-11-10", 5, 0)]).lastDate, "2026-11-10");
  assert.equal(sum([day("2026-11-30", 7, 0), day("2026-11-10", 5, 0)]).lastDate, "2026-11-30");
});

test("snowSummary is null when there is nothing to say", () => {
  assert.equal(sum([]), null);
  assert.equal(sum([day("2026-11-24", null, 1), day("2026-11-25", -3, 1), day("2026-11-26", NaN, 1)]), null);   // every depth lost
  assert.equal(snowSummary(readSnow({ ok: false })), null);
  assert.equal(snowSummary(NO), null);
  for (const bad of [null, undefined, [], "x", 5, {}, { ok: true }, { ok: true, today: "2026-11-24" }, { ok: true, today: "2026-11-24", days: "x" },
    { ok: true, today: 5, days: [{ date: "2026-11-24", depth: 1 }] }, { ok: "yes", today: "2026-11-24", days: [{ date: "2026-11-24", depth: 1 }] }]) {
    assert.equal(snowSummary(bad), null, JSON.stringify(bad));
  }
});

test("snowSummary never throws, and skips junk rows in a hand-made answer", () => {
  const rough = { ok: true, today: "2026-11-24", days: [null, 5, "x", [], { date: 5, depth: 1 }, { date: "2026-11-24", depth: "5" },
    { date: "2026-11-24", depth: 4, fresh: 0 }, { date: "2026-11-26", depth: 6, fresh: "3" }, { date: "2026-11-27", depth: 7, fresh: 2 }] };
  let r;
  assert.doesNotThrow(() => { r = snowSummary(rough); });
  assert.deepEqual(r, { now: { date: "2026-11-24", depth: 4 }, peak: { date: "2026-11-27", depth: 7 }, freshAhead: 2,
    freshMax: { date: "2026-11-27", cm: 2 }, lastDate: "2026-11-27" });
  assert.doesNotThrow(() => snowSummary({ ok: true, today: "2026-11-24", get days() { throw new Error("no"); } }));
  assert.equal(snowSummary({ ok: true, today: "2026-11-24", get days() { throw new Error("no"); } }), null);
});

// ---- firstOver --------------------------------------------------------------------------------------------------

const over = (days, limit, today = "2026-11-24") => firstOver(readSnow(answer({ today, days })), limit);

test("firstOver: today already at or above the limit gives today, not ahead", () => {
  assert.deepEqual(over([day("2026-11-24", 30, 0), day("2026-11-25", 40, 0)], 20), { date: "2026-11-24", depth: 30, ahead: false });
  assert.deepEqual(firstOver(readSnow(answer()), 5), { date: "2026-11-24", depth: 5.7, ahead: false });
});

test("firstOver: the first later day at or above the limit, with ahead set", () => {
  const days = [day("2026-11-24", 5, 0), day("2026-11-25", 9.9, 0), day("2026-11-26", 10.1, 0), day("2026-11-27", 50, 0)];
  assert.deepEqual(over(days, 10), { date: "2026-11-26", depth: 10.1, ahead: true });
  assert.deepEqual(firstOver(readSnow(answer()), 12), { date: "2026-11-30", depth: 12.1, ahead: true });
  // a later day that is lower again does not hide the earlier one
  assert.deepEqual(over([day("2026-11-24", 1, 0), day("2026-11-25", 20, 0), day("2026-11-26", 2, 0)], 15).date, "2026-11-25");
  // the order of the days given does not matter, and a hand-made answer is read the same way
  const loose = { ok: true, today: "2026-11-24", days: [{ date: "2026-11-27", depth: 40 }, { date: "2026-11-25", depth: 40 }] };
  assert.deepEqual(firstOver(loose, 30), { date: "2026-11-25", depth: 40, ahead: true });
});

test("firstOver: a depth equal to the limit counts, one a hair under does not", () => {
  assert.deepEqual(over([day("2026-11-24", 1, 0), day("2026-11-25", 25, 0)], 25), { date: "2026-11-25", depth: 25, ahead: true });
  assert.equal(over([day("2026-11-24", 1, 0), day("2026-11-25", 24.99, 0)], 25), null);
  assert.deepEqual(over([day("2026-11-24", 0.5, 0)], 0.5), { date: "2026-11-24", depth: 0.5, ahead: false });
  assert.equal(over([day("2026-11-24", 0.4, 0)], 0.5), null);
});

test("firstOver is null when no day from today on reaches the limit", () => {
  assert.equal(over([day("2026-11-24", 5, 0), day("2026-11-25", 6, 0), day("2026-11-26", 7, 0)], 8), null);
  assert.equal(over([], 5), null);
  assert.equal(over([day("2026-11-24", 0, 0)], 1), null);
});

test("firstOver: a day with no depth is skipped, not read as zero or as over", () => {
  assert.deepEqual(over([day("2026-11-24", null, 3), day("2026-11-25", null, 9), day("2026-11-26", 30, 0)], 20), { date: "2026-11-26", depth: 30, ahead: true });
  assert.equal(over([day("2026-11-24", null, 3), day("2026-11-25", -5, 3), day("2026-11-26", NaN, 0), day("2026-11-27", 9999, 0)], 1), null);
});

test("firstOver: days before today are history and are ignored", () => {
  assert.equal(over([day("2026-11-20", 80, 0), day("2026-11-23", 90, 0), day("2026-11-24", 5, 0)], 50), null);
  assert.deepEqual(over([day("2026-11-23", 90, 0), day("2026-11-24", 5, 0), day("2026-11-26", 60, 0)], 50), { date: "2026-11-26", depth: 60, ahead: true });
  // today may be missing from the days: only the later days are looked at
  assert.deepEqual(over([day("2026-11-23", 90, 0), day("2026-11-25", 55, 0)], 50), { date: "2026-11-25", depth: 55, ahead: true });
  assert.equal(over([day("2026-12-31", 90, 0), day("2027-01-01", 5, 0)], 50, "2027-01-01"), null);
});

test("firstOver: a limit that is not a number above 0 gives null", () => {
  const snow = readSnow(answer({ days: [day("2026-11-24", 30, 0), day("2026-11-25", 40, 0)] }));
  for (const limit of [0, -1, -0.5, NaN, Infinity, -Infinity, "20", "", null, undefined, true, [], [20], {}, 5n, () => 20, Symbol("s")]) {
    assert.equal(firstOver(snow, limit), null, String(typeof limit === "symbol" ? "symbol" : limit));
  }
  assert.equal(firstOver(snow), null);
  assert.deepEqual(firstOver(snow, 0.001), { date: "2026-11-24", depth: 30, ahead: false });
});

test("firstOver is null for an answer that is not one, and never throws", () => {
  assert.equal(firstOver(NO, 5), null);
  assert.equal(firstOver(readSnow({ ok: false }), 5), null);
  for (const bad of [null, undefined, [], "x", 5, {}, { ok: true }, { ok: true, today: "2026-11-24" }, { ok: true, today: "2026-11-24", days: "x" },
    { ok: true, today: 5, days: [{ date: "2026-11-24", depth: 99 }] }, { ok: "yes", today: "2026-11-24", days: [{ date: "2026-11-24", depth: 99 }] },
    { ok: true, today: "2026-11-24", days: [null, 5, "x", [], { date: 5, depth: 99 }, { depth: 99 }, { date: "2026-11-24", depth: "99" }] }]) {
    assert.doesNotThrow(() => firstOver(bad, 5));
    assert.equal(firstOver(bad, 5), null, JSON.stringify(bad));
  }
  const rough = { ok: true, today: "2026-11-24", days: [null, 5, "x", { date: "2026-11-25", depth: "9" }, { date: "2026-11-26", depth: 9 }] };
  assert.deepEqual(firstOver(rough, 5), { date: "2026-11-26", depth: 9, ahead: true });
  assert.equal(firstOver({ ok: true, today: "2026-11-24", get days() { throw new Error("no"); } }, 5), null);
  assert.equal(firstOver({ ok: true, today: "2026-11-24", days: [{ get date() { throw new Error("no"); } }] }, 5), null);
});

test("firstOver does not change what it is given", () => {
  const snow = readSnow(answer({ days: [day("2026-11-26", 40, 0), day("2026-11-24", 5, 0)] }));
  const copy = JSON.stringify(snow);
  firstOver(snow, 10);
  assert.equal(JSON.stringify(snow), copy);
  const r = firstOver(snow, 10);
  r.date = "x";
  assert.equal(JSON.stringify(snow), copy);       // the result is a new object, not a row of the answer
});
