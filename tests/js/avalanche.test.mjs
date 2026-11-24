import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readAvalanche, avalancheToday, assessed } from "../../app/js/avalanche.js";

const JOTUN = { id: 3028, name: "Jotunheimen", type: "A" };
const row = (date, level, name = null, main = null) => ({ date, level, name, main });
const answer = (over = {}) => ({
  ok: true, retrieved: "2026-11-24T17:30:39Z", source: "NVE Varsom snøskredvarsel",
  credit: "Varsler fra Snøskredvarslingen i Norge og www.varsom.no", today: "2026-11-24", region: { ...JOTUN },
  days: [row("2026-11-24", 3, "3 Betydelig", "Krevende forhold."), row("2026-11-25", 2, "2 Moderat", "Heller gunstige forhold."),
    row("2026-11-26", 0, null, "Ikke vurdert")],
  ...over,
});
const NO = { ok: false };

test("readAvalanche reads the documented answer as NVE gives it", () => {
  assert.deepEqual(readAvalanche(answer()), {
    ok: true, today: "2026-11-24", retrieved: "2026-11-24T17:30:39Z", region: JOTUN,
    days: [
      { date: "2026-11-24", level: 3, name: "3 Betydelig", main: "Krevende forhold.", ahead: false },
      { date: "2026-11-25", level: 2, name: "2 Moderat", main: "Heller gunstige forhold.", ahead: true },
      { date: "2026-11-26", level: 0, name: null, main: "Ikke vurdert", ahead: true },
    ],
  });
});

test("readAvalanche: level 0 stays 0, with NVE's own words; it is not turned into a danger level", () => {
  const r = readAvalanche(answer({ days: [row("2026-11-24", 0, null, "Ikke vurdert"), row("2026-11-25", 0, null, "Ikke vurdert")] }));
  assert.deepEqual(r.days.map(d => d.level), [0, 0]);
  assert.deepEqual(r.days.map(d => d.main), ["Ikke vurdert", "Ikke vurdert"]);
  assert.deepEqual(r.days.map(d => d.name), [null, null]);
  assert.deepEqual(r.region, JOTUN);
  assert.equal(r.days.some(assessed), false);
});

test("readAvalanche: every level 0 to 5 is kept as given", () => {
  const days = [0, 1, 2, 3, 4, 5].map(l => row(`2026-11-${20 + l}`, l, `${l} x`, "t"));
  assert.deepEqual(readAvalanche(answer({ days })).days.map(d => d.level), [0, 1, 2, 3, 4, 5]);
});

test("readAvalanche: a level that is not a whole number 0..5 drops the day", () => {
  const bad = [-1, 6, 7, 10, 2.5, 0.1, NaN, Infinity, -Infinity, "3", "0", "", null, undefined, true, false, [], [3], {}, 3n, () => 3];
  for (const lv of bad) {
    const r = readAvalanche(answer({ days: [row("2026-11-24", 2, "2 Moderat", "x"), { date: "2026-11-25", level: lv, name: "n", main: "m" }] }));
    assert.deepEqual(r.days.map(d => d.date), ["2026-11-24"], String(typeof lv === "bigint" ? lv : lv));
  }
  // a dropped row does not block a good row for the same date
  const r = readAvalanche(answer({ days: [{ date: "2026-11-24", level: 9 }, row("2026-11-24", 4, "4 Stor", "x")] }));
  assert.deepEqual(r.days.map(d => [d.date, d.level]), [["2026-11-24", 4]]);
  // a row with no level key at all
  assert.deepEqual(readAvalanche(answer({ days: [{ date: "2026-11-24", name: "n", main: "m" }] })).days, []);
});

test("readAvalanche: ahead means a date after today, and days come sorted", () => {
  const r = readAvalanche(answer({ days: [row("2026-11-26", 1), row("2026-11-24", 2), row("2026-11-25", 3), row("2026-11-23", 4)] }));
  assert.deepEqual(r.days.map(d => d.date), ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26"]);
  assert.deepEqual(r.days.map(d => d.ahead), [false, false, true, true]);
  const s = readAvalanche(answer({ today: "2026-12-31", days: [row("2027-01-01", 1), row("2026-12-31", 2), row("2026-12-30", 3)] }));
  assert.deepEqual(s.days.map(d => [d.date, d.ahead]), [["2026-12-30", false], ["2026-12-31", false], ["2027-01-01", true]]);
});

test("readAvalanche: a date given twice keeps its first usable row", () => {
  const r = readAvalanche(answer({ days: [row("2026-11-24", 3, "a", "first"), row("2026-11-24", 5, "b", "second"), row("2026-11-25", 0), row("2026-11-25", 4)] }));
  assert.deepEqual(r.days.map(d => [d.date, d.level, d.main]), [["2026-11-24", 3, "first"], ["2026-11-25", 0, null]]);
});

test("readAvalanche: a row with no real date is dropped", () => {
  const bad = ["", "2026-11-3", "2026/11/30", "30-11-2026", "2026-13-01", "2026-00-10", "2026-02-30", "2026-11-31", "2025-02-29",
    " 2026-11-30", "2026-11-30 ", "2026-11-30T00:00:00", "20261130", null, undefined, 20261130, {}, [], ["2026-11-30"], true];
  const days = [row("2026-11-24", 2), ...bad.map(d => ({ date: d, level: 1, name: "n", main: "m" })), { level: 1 }];
  assert.deepEqual(readAvalanche(answer({ days })).days.map(d => d.date), ["2026-11-24"]);
  assert.deepEqual(readAvalanche(answer({ days: [row("2028-02-29", 1)] })).days.map(d => d.date), ["2028-02-29"]);
});

test("readAvalanche: texts are NVE's, trimmed only; empty or not text becomes null", () => {
  const r = readAvalanche(answer({ days: [row("2026-11-24", 2, "  2 Moderat ", "\n Heller gunstige forhold.\n\n  Ny linje.  ")] }));
  assert.deepEqual([r.days[0].name, r.days[0].main], ["2 Moderat", "Heller gunstige forhold.\n\n  Ny linje."]);
  for (const v of ["", "   ", "\n", null, undefined, 5, true, {}, [], ["x"]]) {
    const d = readAvalanche(answer({ days: [{ date: "2026-11-24", level: 2, name: v, main: v }] })).days[0];
    assert.deepEqual([d.name, d.main], [null, null], String(v));
  }
});

test("readAvalanche: a point in no region is an answer with region null and no days", () => {
  const r = readAvalanche(answer({ region: null, days: [] }));
  assert.deepEqual(r, { ok: true, today: "2026-11-24", retrieved: "2026-11-24T17:30:39Z", region: null, days: [] });
  // days without a region are not an answer: the screen could not say which region they are for
  assert.deepEqual(readAvalanche(answer({ region: null })), NO);
  // rows that are all dropped leave nothing to contradict the null region
  assert.deepEqual(readAvalanche(answer({ region: null, days: [{ date: "x", level: 1 }] })).region, null);
});

test("readAvalanche: the region is id, name and type A or B; anything else is not a region", () => {
  assert.deepEqual(readAvalanche(answer({ region: { id: 3043, name: " Hedmark ", type: "B" } })).region, { id: 3043, name: "Hedmark", type: "B" });
  for (const t of ["C", "a", "", null, undefined, 10, 20, {}, []]) {
    assert.deepEqual(readAvalanche(answer({ region: { id: 3028, name: "J", type: t } })).region, { id: 3028, name: "J", type: null }, String(t));
  }
  for (const r of [undefined, "Jotunheimen", 5, [], {}, { id: 3028 }, { name: "J" }, { id: "3028", name: "J" }, { id: 3028.5, name: "J" },
    { id: NaN, name: "J" }, { id: 3028, name: "" }, { id: 3028, name: "  " }, { id: 3028, name: 5 }, { id: null, name: "J" }, [JOTUN]]) {
    assert.deepEqual(readAvalanche(answer({ region: r })), NO, JSON.stringify(r));
  }
  assert.deepEqual(readAvalanche({ ok: true, today: "2026-11-24", days: [] }), NO);   // no region key at all
});

test("readAvalanche: retrieved is the text or null", () => {
  for (const v of [undefined, null, 5, "", "  ", {}]) assert.equal(readAvalanche(answer({ retrieved: v })).retrieved, null, String(v));
  assert.equal(readAvalanche(answer({ retrieved: " 2026-11-24T17:30:39Z " })).retrieved, "2026-11-24T17:30:39Z");
});

test("readAvalanche: an answer that is not usable is { ok: false }", () => {
  assert.deepEqual(readAvalanche({ ok: false, error: "source_unavailable" }), NO);
  assert.deepEqual(readAvalanche({ ok: false, error: "busy" }), NO);
  assert.deepEqual(readAvalanche({ ok: false, error: "bad_square" }), NO);
  assert.deepEqual(readAvalanche(answer({ ok: false })), NO);
  assert.deepEqual(readAvalanche(answer({ ok: "true" })), NO);
  assert.deepEqual(readAvalanche(answer({ ok: 1 })), NO);
  assert.deepEqual(readAvalanche(answer({ ok: undefined })), NO);
  for (const t of [undefined, null, "", "2026-11-3", "2026-02-30", 20261124, "24 Nov 2026", {}, []]) {
    assert.deepEqual(readAvalanche(answer({ today: t })), NO, String(t));
  }
  for (const d of [undefined, null, "days", {}, 5, { length: 1, 0: row("2026-11-24", 1) }]) assert.deepEqual(readAvalanche(answer({ days: d })), NO, String(d));
});

test("readAvalanche never throws on hostile input", () => {
  const boom = () => { throw new Error("no"); };
  const hostile = [null, undefined, [], [answer()], "", "ok", JSON.stringify(answer()), 0, 1, NaN, true, () => 1, Symbol("s"), 5n,
    { ok: true }, { ok: true, today: "2026-11-24" }, { ok: true, today: "2026-11-24", days: null },
    answer({ days: [null, undefined, 5, "x", [], [row("2026-11-24", 1)], () => 0, { date: { toString: boom }, level: 1 }] }),
    answer({ days: [{ get date() { boom(); } }] }),
    answer({ days: [{ date: "2026-11-24", get level() { boom(); } }] }),
    answer({ days: [{ date: "2026-11-24", level: 1, get name() { boom(); } }] }),
    answer({ days: [{ date: "2026-11-24", level: 1, main: { toString: boom, valueOf: boom } }] }),
    answer({ region: { get id() { boom(); }, name: "J" } }),
    answer({ region: { id: 1, get name() { boom(); } } }),
    { ok: true, today: "2026-11-24", region: null, get days() { boom(); } },
    JSON.parse('{"__proto__": {"ok": true}, "today": "2026-11-24"}'),
    new Proxy({}, { get: boom, has: boom, ownKeys: boom }),
    answer({ days: [[[[[[]]]]], { date: [[["2026-11-24"]]], level: [[[1]]] }] })];
  for (const h of hostile) {
    let r;
    assert.doesNotThrow(() => { r = readAvalanche(h); });
    assert.equal(typeof r.ok, "boolean");
  }
  // junk rows among good ones are skipped; the good ones stay
  const r = readAvalanche(answer({ days: [null, 5, [], row("2026-11-24", 4), "x"] }));
  assert.deepEqual(r.days.map(d => d.level), [4]);
});

test("readAvalanche does not change the answer it is given, and shares nothing with it", () => {
  const a = answer({ days: [row("2026-11-26", 1, "n", "m"), row("2026-11-24", 2, "n", "m")] });
  const copy = JSON.stringify(a);
  const r = readAvalanche(a);
  assert.equal(JSON.stringify(a), copy);
  r.region.name = "changed";
  r.days[0].level = 5;
  assert.equal(JSON.stringify(a), copy);
});

test("avalancheToday gives the entry for today, or null", () => {
  const r = readAvalanche(answer());
  assert.deepEqual(avalancheToday(r), { date: "2026-11-24", level: 3, name: "3 Betydelig", main: "Krevende forhold.", ahead: false });
  assert.equal(avalancheToday(r), r.days[0]);
  // today not among the days (a later day is never "today")
  assert.equal(avalancheToday(readAvalanche(answer({ days: [row("2026-11-25", 2), row("2026-11-23", 2)] }))), null);
  assert.equal(avalancheToday(readAvalanche(answer({ region: null, days: [] }))), null);
  // today's entry may be a day that was not assessed: it is still returned, with level 0
  const na = avalancheToday(readAvalanche(answer({ days: [row("2026-11-24", 0, null, "Ikke vurdert")] })));
  assert.equal(na.level, 0);
  assert.equal(assessed(na), false);
});

test("avalancheToday is null for anything that is not a read answer, and never throws", () => {
  for (const v of [null, undefined, NO, {}, [], "x", 5, true, { ok: true }, { ok: true, today: "2026-11-24" }, { ok: true, today: "2026-11-24", days: "x" },
    { ok: true, today: 5, days: [{ date: "2026-11-24" }] }, { ok: "yes", today: "2026-11-24", days: [{ date: "2026-11-24" }] },
    { ok: true, today: "2026-11-24", days: [null, 5, "x"] }, { ok: true, today: "2026-11-24", get days() { throw new Error("no"); } },
    new Proxy({}, { get() { throw new Error("no"); } })]) {
    let r;
    assert.doesNotThrow(() => { r = avalancheToday(v); });
    assert.equal(r, null);
  }
});

test("assessed is true for levels 1 to 5 and false for 0 and for anything else", () => {
  for (const l of [1, 2, 3, 4, 5]) assert.equal(assessed({ level: l }), true, String(l));
  for (const l of [0, -1, 6, 2.5, NaN, Infinity, "3", "0", null, undefined, true, [], {}, [3]]) assert.equal(assessed({ level: l }), false, String(l));
  for (const d of [null, undefined, {}, [], "x", 3, true, [{ level: 3 }], () => 3, { get level() { throw new Error("no"); } }]) {
    let r;
    assert.doesNotThrow(() => { r = assessed(d); });
    assert.equal(r, false);
  }
  assert.equal(assessed(), false);
});
