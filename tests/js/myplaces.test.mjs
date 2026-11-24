import test from "node:test";
import assert from "node:assert/strict";
import { STORE_KEY, MAX_PLACES, NAME_MAX, SAME_SPOT_M, SNOW_LIMIT_MIN, SNOW_LIMIT_MAX, emptyStore, parseStore, serialise, cleanName,
  findNear, addPlace, renamePlace, setSnowLimit, setRiverLimit, removePlace, statusOf, signature, changesSince, markSeen, seenOf, withSeen,
  byConcern } from "../../app/js/myplaces.js";

const deepFreeze = o => {
  if (o && typeof o === "object" && !Object.isFrozen(o)) { Object.freeze(o); Object.values(o).forEach(deepFreeze); }
  return o;
};
const clone = o => JSON.parse(JSON.stringify(o));
const T0 = "2026-11-24T10:00:00.000Z";
const T0_ID = "p" + Date.parse(T0).toString(36);
const CABIN = { name: "Cabin", lat: 61.1153, lon: 10.4662, muni: "3405", muniName: "Lillehammer" };
const HOUSE = { name: "Parents", lat: 60.7945, lon: 11.068, muni: "3403", muniName: "Hamar" };
const M10 = 0.00009, M100 = 0.0009;                  // degrees of latitude: about 10 m and 100 m

const DAYS = ["2026-11-24", "2026-11-25", "2026-11-26"];
const warn = (muni, hazard, levels) => ({ municipality_id: muni, municipality: muni, hazard, max_level: Math.max(...levels),
  days: levels.map((level, i) => ({ date: DAYS[i], level })) });
const feed = (...warnings) => ({ status: "approved", covered_days: DAYS, warnings });
const place = (id, name, extra = {}) => ({ id, name, lat: 61, lon: 10, muni: "3405", muniName: "Lillehammer", added: T0, ...extra });
const storeOf = (...places) => ({ v: 1, places, seen: {} });
const UNKNOWN = [null, undefined, { status: "unable" }, { status: "pending" }, { status: "approved" }, { status: "weird", warnings: [] }];

// a store of n places far apart, saved one millisecond apart
function many(n) {
  let s = emptyStore();
  for (let i = 0; i < n; i++) {
    const r = addPlace(s, { name: `Place ${i}`, lat: 60 + i * 0.01, lon: 10, muni: "3405" }, new Date(Date.parse(T0) + i).toISOString());
    assert.equal(r.error, undefined);
    s = r.store;
  }
  return s;
}

test("constants", () => {
  assert.equal(STORE_KEY, "farevarsel.places.v1");
  assert.equal(MAX_PLACES, 12);
  assert.equal(NAME_MAX, 40);
  assert.equal(SAME_SPOT_M, 30);
  assert.equal(SNOW_LIMIT_MIN, 1);
  assert.equal(SNOW_LIMIT_MAX, 1000);
});

test("emptyStore gives a fresh valid store each time", () => {
  assert.deepEqual(emptyStore(), { v: 1, places: [], seen: {} });
  assert.notEqual(emptyStore(), emptyStore());
  assert.notEqual(emptyStore().places, emptyStore().places);
});

// ---- names --------------------------------------------------------------------------------------------------------------
test("cleanName: trim, collapse white space, drop control characters, cut", () => {
  assert.equal(cleanName("  Cabin  "), "Cabin");
  assert.equal(cleanName("Mum   and\t dad\n\nhouse"), "Mum and dad house");
  assert.equal(cleanName("Ca\u0007bin\u0000\u001b"), "Cabin");
  assert.equal(cleanName("a\u0001 \u0002 b"), "a b");
  assert.equal(cleanName("Hytta på Øyer"), "Hytta på Øyer");
  assert.equal(cleanName("x".repeat(500)), "x".repeat(NAME_MAX));
  assert.equal(cleanName("x".repeat(NAME_MAX)), "x".repeat(NAME_MAX));
  assert.equal(cleanName("ab ".repeat(30)).length <= NAME_MAX, true);
  assert.equal(cleanName("x".repeat(NAME_MAX - 1) + " yyyy"), "x".repeat(NAME_MAX - 1));      // no trailing space is left behind
});

test("cleanName: cuts by characters, never in the middle of one", () => {
  const cut = cleanName("a".repeat(NAME_MAX - 1) + "\u{1F600}\u{1F600}");
  assert.equal(Array.from(cut).length, NAME_MAX);
  assert.equal(cut.endsWith("\u{1F600}"), true);
  assert.equal(/[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/.test(cut), false);
});

test("cleanName: nothing left gives an empty string; anything that is not text too", () => {
  for (const v of ["", "   ", "\n\t ", "\u0000\u0001\u0002", " \u0007 "]) assert.equal(cleanName(v), "", JSON.stringify(v));
  for (const v of [undefined, null, 5, NaN, {}, [], ["Cabin"], true]) assert.equal(cleanName(v), "");
});

// ---- reading and writing the stored text ----------------------------------------------------------------------------------
test("parseStore: text that is not a store gives an empty store", () => {
  const bad = [undefined, null, 5, {}, [], "", " ", "not json", "{", "null", "5", "true", '"x"', "[]", "[1,2]", '[{"v":1,"places":[]}]', "{}",
    '{"v":1}', '{"v":2,"places":[]}', '{"v":"1","places":[]}', '{"v":1,"places":{}}', '{"v":1,"places":"x"}', '{"v":1,"places":null}',
    '{"places":[]}', "[".repeat(100000), "{".repeat(1000), '{"v":1,"places":[' + "[".repeat(50000)];
  for (const t of bad) assert.deepEqual(parseStore(t), emptyStore(), String(t).slice(0, 40));
});

test("parseStore: a valid but empty or junk-filled document gives an empty store", () => {
  assert.deepEqual(parseStore('{"v":1,"places":[]}'), emptyStore());
  assert.deepEqual(parseStore('{"v":1,"places":[[[[]]],null,5,"x",{"a":{"b":{"c":[1,2,3]}}}],"seen":{"live":{"p":{"q":[]}}}}'),
    { v: 1, places: [], seen: { live: {} } });
});

test("parseStore: very long text is not read", () => {
  const ok = JSON.stringify({ v: 1, places: [place("a", "Cabin")], seen: {} });
  assert.equal(parseStore(ok + " ".repeat(199999 - ok.length)).places.length, 1);          // 199,999 characters: read
  assert.equal(parseStore(ok + " ".repeat(200000 - ok.length)).places.length, 1);          // 200,000: still read
  assert.deepEqual(parseStore(ok + " ".repeat(200001 - ok.length)), emptyStore());         // 200,001: not read
  assert.deepEqual(parseStore("x".repeat(5e6)), emptyStore());
});

test("parseStore: rows are kept only with an id, a name, a position on earth and a municipality", () => {
  const good = place("a", "Cabin");
  const rows = [null, 5, "x", [], {}, [good], good, { ...good, id: "" }, { ...good, id: 5 }, { ...good, id: null }, { ...good, id: undefined },
    { ...good, id: "b", name: "" }, { ...good, id: "c", name: "   " }, { ...good, id: "d", name: "\u0001\u0002" }, { ...good, id: "e", name: 5 },
    { ...good, id: "f", name: null }, { ...good, id: "g", lat: "61" }, { ...good, id: "h", lon: "10" }, { ...good, id: "i", lat: null },
    { ...good, id: "j", lat: 91 }, { ...good, id: "k", lat: -91 }, { ...good, id: "l", lon: 181 }, { ...good, id: "m", lon: -181 },
    { ...good, id: "n", lat: [61] }, { ...good, id: "o", lat: {} }, { ...good, id: "p", muni: "" }, { ...good, id: "q", muni: 3405 },
    { ...good, id: "r", muni: null }, { ...good, id: "s", muni: undefined }];
  const text = JSON.stringify({ v: 1, places: rows, seen: {} });
  assert.deepEqual(parseStore(text).places.map(p => p.id), ["a"]);
});

test("parseStore: NaN, Infinity and strings as coordinates drop the row", () => {
  const row = (lat, lon) => `{"id":"x","name":"Cabin","lat":${lat},"lon":${lon},"muni":"3405"}`;
  for (const [lat, lon] of [["1e999", "10"], ["61", "1e999"], ["-1e999", "10"], ["NaN", "10"], ["61", "Infinity"], ['"61"', "10"], ["61", '"10"'],
    ["null", "10"], ["true", "10"], ["[]", "10"]]) {
    assert.equal(parseStore(`{"v":1,"places":[${row(lat, lon)}],"seen":{}}`).places.length, 0, `${lat}, ${lon}`);
  }
  assert.equal(parseStore(`{"v":1,"places":[${row("61", "10")}],"seen":{}}`).places.length, 1);
  assert.equal(parseStore(`{"v":1,"places":[${row("90", "-180")}],"seen":{}}`).places.length, 1);      // the edges are valid
});

test("parseStore: a name is stored cleaned; muniName and added are kept only as text", () => {
  const rows = [{ id: "a", name: "  Ca\u0007bin\n house  ", lat: 61, lon: 10, muni: "3405", muniName: 5, added: {} },
    { id: "b", name: "x".repeat(300), lat: 61, lon: 10, muni: "3405", muniName: "Lillehammer", added: T0 },
    { id: "c", name: "Hytta", lat: 61, lon: 10, muni: "3405", extra: "dropped" }];
  const [a, b, c] = parseStore(JSON.stringify({ v: 1, places: rows })).places;
  assert.deepEqual(a, { id: "a", name: "Cabin house", lat: 61, lon: 10, muni: "3405", muniName: null, added: null, snowLimit: null, river: null });
  assert.deepEqual(b, { id: "b", name: "x".repeat(NAME_MAX), lat: 61, lon: 10, muni: "3405", muniName: "Lillehammer", added: T0, snowLimit: null,
    river: null });
  assert.deepEqual(c, { id: "c", name: "Hytta", lat: 61, lon: 10, muni: "3405", muniName: null, added: null, snowLimit: null, river: null });
});

test("parseStore: a repeated id keeps the first row only", () => {
  const rows = [place("a", "First"), place("b", "Second"), place("a", "Third"), place("a", "Fourth")];
  assert.deepEqual(parseStore(JSON.stringify({ v: 1, places: rows })).places.map(p => p.name), ["First", "Second"]);
});

test("parseStore: at most MAX_PLACES rows, the first ones; unusable rows do not count", () => {
  const rows = [null, ...Array.from({ length: MAX_PLACES + 8 }, (_, i) => place(`id${i}`, `Place ${i}`))];
  const got = parseStore(JSON.stringify({ v: 1, places: rows })).places;
  assert.equal(got.length, MAX_PLACES);
  assert.deepEqual(got.map(p => p.id), Array.from({ length: MAX_PLACES }, (_, i) => `id${i}`));
});

test("parseStore: seen is kept only as scope -> kept place -> non-empty text of at most 80 characters", () => {
  const doc = { v: 1, places: [place("a", "Cabin"), place("b", "House")], seen: {
    live: { a: "clear", b: "x".repeat(80), gone: "clear", c: "w:3:2026-11-24:flood" },
    tooLong: { a: "x".repeat(81), b: "" }, notText: { a: 5, b: null }, junk: "x", list: ["clear"], nothing: null, nested: { a: { b: "clear" } },
    empty: {} } };
  assert.deepEqual(parseStore(JSON.stringify(doc)).seen, { live: { a: "clear", b: "x".repeat(80) }, tooLong: {}, notText: {}, nested: {}, empty: {} });
  for (const seen of ["x", 5, null, [], [{ a: "clear" }], true]) assert.deepEqual(parseStore(JSON.stringify({ v: 1, places: [], seen })).seen, {});
  assert.deepEqual(parseStore('{"v":1,"places":[]}').seen, {});
});

test("parseStore: the keys __proto__ and constructor are plain data", () => {
  const text = '{"v":1,"places":[{"id":"__proto__","name":"A","lat":61,"lon":10,"muni":"3405"},{"id":"constructor","name":"B","lat":61,"lon":11,"muni":"3405"}],' +
    '"seen":{"__proto__":{"__proto__":"clear","constructor":"w:2:2026-11-24:flood","other":"clear"},"toString":{"constructor":"clear"}}}';
  const s = parseStore(text);
  assert.equal(Object.getPrototypeOf(s.seen), Object.prototype);
  assert.equal({}.other, undefined);
  assert.equal(seenOf(s, "__proto__", "__proto__"), "clear");
  assert.equal(seenOf(s, "__proto__", "constructor"), "w:2:2026-11-24:flood");
  assert.equal(seenOf(s, "__proto__", "other"), null);
  assert.equal(seenOf(s, "toString", "constructor"), "clear");
  assert.equal(seenOf(s, "hasOwnProperty", "constructor"), null);
  assert.deepEqual(parseStore(serialise(s)), s);
});

test("serialise and parseStore round-trip to an equal store", () => {
  let s = many(3);
  s = markSeen(s, "live", { [s.places[0].id]: { kind: "clear" }, [s.places[1].id]: { kind: "now", level: 3, date: "2026-11-24", hazards: ["flood"] } });
  s = withSeen(s, "alerts", { [s.places[2].id]: "a:1" });
  s = markSeen(s, "example: Hamar", { [s.places[0].id]: { kind: "clear" } });
  const back = parseStore(serialise(s));
  assert.deepEqual(back, s);
  assert.deepEqual(parseStore(serialise(back)), s);
  assert.equal(typeof serialise(s), "string");
  assert.deepEqual(parseStore(serialise(emptyStore())), emptyStore());
  const p = addPlace(emptyStore(), { name: "Æ", lat: 61, lon: 10, muni: "3405" }).store;                   // muniName and added are null
  assert.deepEqual(parseStore(serialise(p)), p);
});

test("serialise always returns text that parseStore can read, even for junk", () => {
  const loop = {}; loop.self = loop;
  for (const v of [undefined, null, 5, "x", loop, () => 1, Symbol("x"), 10n]) {
    const text = serialise(v);
    assert.equal(typeof text, "string");
    assert.doesNotThrow(() => parseStore(text));
  }
  assert.deepEqual(parseStore(serialise(loop)), emptyStore());
  assert.deepEqual(parseStore(serialise(undefined)), emptyStore());
});

// ---- finding and adding ---------------------------------------------------------------------------------------------------
test("findNear: the nearest saved place within the distance, else null", () => {
  const s = storeOf(place("far", "Far", { lat: 61, lon: 10 }), place("a", "A", { lat: 60, lon: 10 }), place("b", "B", { lat: 60.0002, lon: 10 }));
  assert.equal(findNear(s, 60.00015, 10).id, "b");          // 7 m from B, 15 m from A
  assert.equal(findNear(s, 60.00005, 10).id, "a");
  assert.equal(findNear(s, 60.0001, 10, 12) !== null, true);  // 11 m from both: either is fine, but one is found
  assert.equal(findNear(s, 60.5, 10), null);
  assert.equal(findNear(s, 60.00015, 10, 5), null);
  assert.equal(findNear(s, 60.00015, 10, 5000).id, "b");
  assert.equal(findNear(emptyStore(), 60, 10), null);
  assert.equal(findNear(s, 60, 10), s.places[1]);
});

test("findNear: the default distance is SAME_SPOT_M, and it never throws", () => {
  const s = storeOf(place("a", "A", { lat: 61, lon: 10 }));
  assert.equal(findNear(s, 61 + SAME_SPOT_M / 111195 * 0.9, 10).id, "a");
  assert.equal(findNear(s, 61 + SAME_SPOT_M / 111195 * 1.2, 10), null);
  assert.equal(findNear(s, 61 + M10, 10, NaN).id, "a");
  assert.equal(findNear(s, 61 + M100, 10, NaN), null);
  for (const [lat, lon] of [[NaN, 10], [61, Infinity], ["61", 10], [null, null], [undefined, undefined], [91, 10], [61, 181]]) {
    assert.equal(findNear(s, lat, lon), null);
  }
  for (const bad of [undefined, null, 5, "x", [], {}, { places: "x" }, { places: [null, 5, "x", {}, { id: "z", lat: "a" }] }]) assert.equal(findNear(bad, 61, 10), null);
});

test("addPlace: saves the place with a clean name, the municipality and the time", () => {
  const r = addPlace(emptyStore(), { ...CABIN, name: "  My   cabin\u0007 " }, T0);
  assert.equal(r.error, undefined);
  assert.deepEqual(r.place, { id: T0_ID, name: "My cabin", lat: 61.1153, lon: 10.4662, muni: "3405", muniName: "Lillehammer", added: T0,
    snowLimit: null, river: null });
  assert.deepEqual(r.store, { v: 1, places: [r.place], seen: {} });
  const two = addPlace(r.store, HOUSE, "2026-11-24T10:00:01.000Z");
  assert.deepEqual(two.store.places.map(p => p.name), ["My cabin", "Parents"]);
  assert.equal(two.place, two.store.places[1]);
});

test("addPlace: muniName that is not text becomes null; added is the time as given or null", () => {
  assert.equal(addPlace(emptyStore(), { ...CABIN, muniName: 7 }, T0).place.muniName, null);
  assert.equal(addPlace(emptyStore(), { ...CABIN, muniName: undefined }, T0).place.muniName, null);
  assert.equal(addPlace(emptyStore(), CABIN, "not a time").place.added, "not a time");
  assert.equal(addPlace(emptyStore(), CABIN, undefined).place.added, null);
  assert.equal(addPlace(emptyStore(), CABIN, 12345).place.added, null);
});

test("addPlace: each error leaves the very same store", () => {
  const s = storeOf(place("a", "Cabin", { lat: 61.1153, lon: 10.4662 }));
  let r = addPlace(s, { ...HOUSE, name: "   " }, T0);
  assert.deepEqual([r.error, r.store, r.place], ["name", s, undefined]);
  r = addPlace(s, { ...HOUSE, name: "\u0001" }, T0);
  assert.equal(r.error, "name");
  r = addPlace(s, { ...HOUSE, name: undefined }, T0);
  assert.equal(r.error, "name");
  for (const [lat, lon] of [[NaN, 10], [60, Infinity], ["60", 10], [undefined, 10], [null, null], [91, 10], [60, -181]]) {
    r = addPlace(s, { ...HOUSE, lat, lon }, T0);
    assert.deepEqual([r.error, r.store], ["position", s], `${lat}, ${lon}`);
  }
  for (const muni of [undefined, null, "", 3403, {}]) {
    r = addPlace(s, { ...HOUSE, muni }, T0);
    assert.deepEqual([r.error, r.store, r.place], ["outside", s, undefined], String(muni));
  }
  r = addPlace(s, { ...CABIN, name: "Again" }, T0);
  assert.deepEqual([r.error, r.store, r.place], ["duplicate", s, s.places[0]]);
});

test("addPlace: the checks come in the order name, position, outside, duplicate, full", () => {
  const s = many(MAX_PLACES);
  const at = s.places[0];
  assert.equal(addPlace(s, { name: "", lat: NaN, lon: NaN }, T0).error, "name");
  assert.equal(addPlace(s, { name: "A", lat: NaN, lon: 10, muni: "" }, T0).error, "position");
  assert.equal(addPlace(s, { name: "A", lat: at.lat, lon: at.lon, muni: "" }, T0).error, "outside");
  assert.equal(addPlace(s, { name: "A", lat: at.lat, lon: at.lon, muni: "3405" }, T0).error, "duplicate");
  assert.equal(addPlace(s, { name: "A", lat: 50, lon: 10, muni: "3405" }, T0).error, "full");
});

test("addPlace: the same spot is a duplicate at 10 m and a new place at 100 m", () => {
  const s = addPlace(emptyStore(), CABIN, T0).store;
  const ten = addPlace(s, { ...CABIN, name: "Again", lat: CABIN.lat + M10 }, "2026-11-24T10:00:01Z");
  assert.equal(ten.error, "duplicate");
  assert.equal(ten.place, s.places[0]);
  assert.equal(ten.store, s);
  const west = addPlace(s, { ...CABIN, name: "West", lon: CABIN.lon - M10 }, "2026-11-24T10:00:02Z");
  assert.equal(west.error, "duplicate");
  const hundred = addPlace(s, { ...CABIN, name: "Next door", lat: CABIN.lat + M100 }, "2026-11-24T10:00:03Z");
  assert.equal(hundred.error, undefined);
  assert.equal(hundred.store.places.length, 2);
  assert.equal(findNear(s, CABIN.lat + M10, CABIN.lon).id, s.places[0].id);
  assert.equal(findNear(s, CABIN.lat + M100, CABIN.lon), null);
});

test("addPlace: the twelfth place is saved and the thirteenth is refused", () => {
  const s = many(MAX_PLACES - 1);
  const r = addPlace(s, { name: "Last", lat: 50, lon: 10, muni: "3405" }, "2027-01-01T00:00:00Z");
  assert.equal(r.error, undefined);
  assert.equal(r.store.places.length, MAX_PLACES);
  const full = addPlace(r.store, { name: "Too many", lat: 51, lon: 10, muni: "3405" }, "2027-01-02T00:00:00Z");
  assert.deepEqual([full.error, full.store, full.place], ["full", r.store, undefined]);
});

test("addPlace: ids come from the time, and a clash gets -2, -3, ...", () => {
  const a = addPlace(emptyStore(), CABIN, T0);
  assert.equal(a.place.id, T0_ID);
  assert.equal(addPlace(emptyStore(), CABIN, T0).place.id, T0_ID);                               // the same input, the same id
  assert.notEqual(addPlace(emptyStore(), CABIN, "2026-11-24T10:00:00.001Z").place.id, T0_ID);
  const b = addPlace(a.store, HOUSE, T0);
  assert.equal(b.place.id, `${T0_ID}-2`);
  const c = addPlace(b.store, { name: "Third", lat: 62, lon: 9, muni: "3405" }, T0);
  assert.equal(c.place.id, `${T0_ID}-3`);
  assert.equal(new Set(c.store.places.map(p => p.id)).size, 3);
  const gap = removePlace(c.store, `${T0_ID}-2`);                                                // a freed suffix is used again
  assert.equal(addPlace(gap, { name: "Fourth", lat: 63, lon: 9, muni: "3405" }, T0).place.id, `${T0_ID}-2`);
});

test("addPlace: a time that is not a time gives p0, with the same suffix rule", () => {
  for (const bad of [undefined, null, "", "yesterday", "2026-13-45", 5, {}]) {
    const r = addPlace(emptyStore(), CABIN, bad);
    assert.equal(r.place.id, "p0", String(bad));
  }
  const a = addPlace(emptyStore(), CABIN, "yesterday");
  const b = addPlace(a.store, HOUSE, undefined);
  const c = addPlace(b.store, { name: "Third", lat: 62, lon: 9, muni: "3405" }, "x");
  assert.deepEqual(c.store.places.map(p => p.id), ["p0", "p0-2", "p0-3"]);
});

test("addPlace never throws on bad input", () => {
  for (const input of [undefined, null, 5, "x", [], {}, { name: {} }, { name: "A", lat: {}, lon: [] }]) {
    for (const store of [emptyStore(), undefined, null, 5, {}, { places: "x" }]) {
      const r = addPlace(store, input, T0);
      assert.equal(typeof r.error, "string");
      assert.equal(r.store, store);
    }
  }
  const odd = addPlace({ places: "x" }, CABIN, T0);                                              // a store that is not one is started anew
  assert.equal(odd.error, undefined);
  assert.deepEqual(odd.store.places, [odd.place]);
});

// ---- renaming and removing ------------------------------------------------------------------------------------------------
test("renamePlace: a clean new name, nothing else changes", () => {
  const s = markSeen(many(2), "live", { [many(2).places[0].id]: { kind: "clear" } });
  const [a, b] = s.places;
  const r = renamePlace(s, a.id, "  New \n name\u0007 ");
  assert.equal(r.error, undefined);
  assert.deepEqual(r.store.places, [{ ...a, name: "New name" }, b]);
  assert.deepEqual(r.store.seen, s.seen);
  assert.notEqual(r.store, s);
  assert.equal(renamePlace(s, a.id, "x".repeat(99)).store.places[0].name, "x".repeat(NAME_MAX));
  assert.equal(renamePlace(s, a.id, a.name).error, undefined);
});

test("renamePlace: errors keep the same store; the name is checked first", () => {
  const s = many(1), id = s.places[0].id;
  for (const name of ["", "  ", "\u0001", undefined, null, 5, {}]) {
    const r = renamePlace(s, id, name);
    assert.deepEqual([r.error, r.store], ["name", s]);
  }
  for (const bad of ["nope", undefined, null, 5, {}]) {
    const r = renamePlace(s, bad, "Fine");
    assert.deepEqual([r.error, r.store], ["missing", s]);
  }
  assert.equal(renamePlace(s, "nope", "").error, "name");
  assert.equal(renamePlace(undefined, "a", "Fine").error, "missing");
  assert.equal(renamePlace({ places: "x" }, "a", "Fine").error, "missing");
});

// ---- the snow limit ---------------------------------------------------------------------------------------------------------
test("a new place has no snow limit", () => {
  assert.equal(addPlace(emptyStore(), CABIN, T0).place.snowLimit, null);
  assert.equal(many(3).places.every(p => p.snowLimit === null), true);
});

test("parseStore: a whole-number snow limit from 1 to 1000 is kept; anything else becomes null and the row stays", () => {
  const row = (id, snowLimit) => ({ ...place(id, "Cabin " + id), snowLimit });
  const keep = [1, 2, 30, 999, 1000, 50.0];
  const drop = [0, -1, 1001, 5000, 1e9, 0.5, 30.5, NaN, Infinity, -Infinity, "30", "", " 30", "abc", null, undefined, true, false, [], [30], {}, { v: 30 }];
  const text = JSON.stringify({ v: 1, places: keep.map((v, i) => row("k" + i, v)), seen: {} });
  assert.deepEqual(parseStore(text).places.map(p => p.snowLimit), [1, 2, 30, 999, 1000, 50]);
  for (const [i, v] of drop.entries()) {
    const one = parseStore(JSON.stringify({ v: 1, places: [row("d", v)], seen: {} }));
    assert.equal(one.places.length, 1, String(i));
    assert.equal(one.places[0].snowLimit, null, `${String(v)}`);
  }
  assert.equal(parseStore('{"v":1,"places":[{"id":"x","name":"A","lat":61,"lon":10,"muni":"3405","snowLimit":1e999}]}').places[0].snowLimit, null);
  assert.equal(parseStore('{"v":1,"places":[{"id":"x","name":"A","lat":61,"lon":10,"muni":"3405"}]}').places[0].snowLimit, null);   // an older store
});

test("setSnowLimit: a number or a string of digits from 1 to 1000 sets the limit, as a whole number", () => {
  const s = many(2), [a, b] = s.places.map(p => p.id);
  const r = setSnowLimit(s, a, 40);
  assert.equal(r.error, undefined);
  assert.deepEqual(r.store.places.map(p => p.snowLimit), [40, null]);
  assert.deepEqual(r.store.places.map(p => p.name), s.places.map(p => p.name));
  assert.equal(r.store.places[1], s.places[1]);                                                    // the other place is the same object
  assert.deepEqual(r.store.seen, s.seen);
  assert.notEqual(r.store, s);
  for (const [input, want] of [[1, 1], [1000, 1000], ["1", 1], ["1000", 1000], ["25", 25], ["007", 7], ["0999", 999], [50.0, 50]]) {
    const got = setSnowLimit(s, b, input);
    assert.equal(got.error, undefined, String(input));
    assert.equal(got.store.places[1].snowLimit, want, String(input));
    assert.equal(typeof got.store.places[1].snowLimit, "number");
  }
  assert.equal(setSnowLimit(r.store, a, 75).store.places[0].snowLimit, 75);                        // a new limit replaces the old one
});

test("setSnowLimit: null or an empty string clears the limit", () => {
  const s = many(2), [a, b] = s.places.map(p => p.id);
  const set = setSnowLimit(setSnowLimit(s, a, 40).store, b, 60).store;
  for (const clear of [null, ""]) {
    const r = setSnowLimit(set, a, clear);
    assert.equal(r.error, undefined);
    assert.deepEqual(r.store.places.map(p => p.snowLimit), [null, 60]);
  }
  assert.deepEqual(setSnowLimit(s, a, null).store, s);                                             // clearing what is not set changes nothing
});

test("setSnowLimit: anything else is a limit error and gives the very same store", () => {
  const s = many(1), id = s.places[0].id;
  const bad = [0, -1, 1001, 99999, 0.5, 30.5, NaN, Infinity, -Infinity, "0", "1001", "10000", "00000", "-5", "+5", "5.5", "5e1", "0x10", " 5", "5 ", " ",
    "abc", "5cm", "１２", undefined, true, false, [], [5], ["5"], {}, { v: 5 }, 5n, () => 5, Symbol("s")];
  for (const v of bad) {
    const r = setSnowLimit(s, id, v);
    assert.deepEqual([r.error, r.store], ["limit", s], String(typeof v === "symbol" ? "symbol" : v));
  }
});

test("setSnowLimit: an unknown place is missing, and the limit is checked first", () => {
  const s = many(2);
  for (const id of ["nope", undefined, null, 5, {}, ""]) {
    const r = setSnowLimit(s, id, 30);
    assert.deepEqual([r.error, r.store], ["missing", s]);
    assert.equal(setSnowLimit(s, id, null).error, "missing");
    assert.equal(setSnowLimit(s, id, "").error, "missing");
    assert.equal(setSnowLimit(s, id, 0).error, "limit");
  }
  for (const store of [undefined, null, 5, "x", [], {}, { places: "x" }]) {
    const r = setSnowLimit(store, "a", 30);
    assert.deepEqual([r.error, r.store], ["missing", store]);
  }
});

test("the snow limit survives serialise and parseStore, rename, seen marks and removing another place", () => {
  let s = many(3);
  const [a, b, c] = s.places.map(p => p.id);
  s = setSnowLimit(s, a, 30).store;
  s = setSnowLimit(s, c, 1000).store;
  assert.deepEqual(parseStore(serialise(s)), s);
  assert.deepEqual(parseStore(serialise(s)).places.map(p => p.snowLimit), [30, null, 1000]);
  const renamed = renamePlace(s, a, "New name").store;
  assert.deepEqual(renamed.places.map(p => p.snowLimit), [30, null, 1000]);
  const marked = markSeen(withSeen(renamed, "alerts", { [b]: "a:1" }), "live", { [a]: { kind: "clear" } });
  assert.deepEqual(marked.places.map(p => p.snowLimit), [30, null, 1000]);
  const without = removePlace(marked, b);
  assert.deepEqual(without.places.map(p => [p.id, p.snowLimit]), [[a, 30], [c, 1000]]);
  assert.deepEqual(removePlace(marked, a).places.map(p => p.snowLimit), [null, 1000]);
  assert.deepEqual(parseStore(serialise(without)), without);
  // a place saved later next to a place with a limit starts with none
  const more = addPlace(without, { name: "Third", lat: 50, lon: 10, muni: "3405" }, "2027-01-01T00:00:00Z");
  assert.deepEqual(more.store.places.map(p => p.snowLimit), [30, 1000, null]);
});

// ---- the river limit --------------------------------------------------------------------------------------------------------
const LOSNA = "2.145.0";
const STATIONS_OK = ["2.145.0", "12.70.0", "1.1.1", "0.0.0", "002.0145.00", "123.4.5", "1234567.1234567.1234"];                // the last has 20 characters
const STATIONS_BAD = ["", " ", "2.145", "2.145.0.1", "2145", "2.145.", ".145.0", "2..0", "..", "a.b.c", "2.a.0", "2.145.0 ", " 2.145.0", "2.145.0\n",
  "\n2.145.0", "2.145.0\n2.145.0", "-2.145.0", "+2.145.0", "2.-145.0", "2.1e2.0", "2.145.0x", "x2.145.0", "2,145,0", "2-145-0", "2/145/0", "2.145.0.",
  "２.１４５.０", "٢.١.٠", "1234567.1234567.12345", "1".repeat(21) + ".1.1", "1." + "1".repeat(40) + ".1",
  "constructor", "__proto__", "toString", 2.145, 2145, 0, NaN, null, undefined, true, false, [], [LOSNA], {}, { station: LOSNA }, { toString: () => LOSNA },
  5n, () => LOSNA, Symbol("s")];
const SIZES_OK = ["qm", "q5", "q50"];
const SIZES_BAD = ["q100", "Q5", "QM", "Q50", " qm", "qm ", "q 5", "q5\n", "mean", "flood", "q500", "q1", "q", "0", "1", "constructor", "__proto__",
  "toString", "length", "hasOwnProperty", 0, 1, 5, NaN, Infinity, true, false, [], ["qm"], [""], {}, { size: "qm" }, { toString: () => "qm" }, 5n, () => "qm",
  Symbol("qm")];
const label = v => (typeof v === "symbol" ? "symbol" : typeof v === "bigint" ? `${v}n` : typeof v === "function" ? "function" : JSON.stringify(v) ?? String(v));
const riverRow = (id, river) => ({ ...place(id, "Cabin " + id), river });
const parseRivers = rivers => parseStore(JSON.stringify({ v: 1, places: rivers.map((r, i) => riverRow("r" + i, r)), seen: {} })).places.map(p => p.river);

test("a new place has no river limit", () => {
  assert.equal(addPlace(emptyStore(), CABIN, T0).place.river, null);
  assert.equal(Object.hasOwn(addPlace(emptyStore(), CABIN, T0).place, "river"), true);
  assert.equal(many(3).places.every(p => p.river === null), true);
});

test("parseStore: a valid station and size is kept as a new object with exactly those two keys", () => {
  const text = JSON.stringify({ v: 1, places: [riverRow("a", { station: LOSNA, size: "qm" }), riverRow("b", { station: "12.70.0", size: "q5" }),
    riverRow("c", { station: "1234567.1234567.1234", size: "q50" })], seen: {} });
  const got = parseStore(text).places.map(p => p.river);
  assert.deepEqual(got, [{ station: LOSNA, size: "qm" }, { station: "12.70.0", size: "q5" }, { station: "1234567.1234567.1234", size: "q50" }]);
  for (const r of got) assert.deepEqual(Object.keys(r), ["station", "size"]);
  const doc = JSON.parse(text);
  const parsed = parseStore(JSON.stringify(doc));
  assert.notEqual(parsed.places[0].river, doc.places[0].river);
  // other keys inside the limit are dropped
  const extra = parseRivers([{ station: LOSNA, size: "q5", extra: 1, flow: 500 }])[0];
  assert.deepEqual(extra, { station: LOSNA, size: "q5" });
  assert.deepEqual(Object.keys(extra), ["station", "size"]);
  assert.equal(Object.getPrototypeOf(extra), Object.prototype);
});

test("parseStore: a river limit that is not valid becomes null and the row stays", () => {
  const bad = [undefined, null, "", "qm", LOSNA, `${LOSNA}:qm`, 0, 5, NaN, true, false, [], [LOSNA, "qm"], [{ station: LOSNA, size: "qm" }], {}, { station: LOSNA },
    { size: "qm" }, { station: LOSNA, size: null }, { station: null, size: "qm" }, { station: LOSNA, size: "" }, { station: "", size: "qm" },
    { station: 2145, size: "qm" }, { station: LOSNA, size: 1 }, { station: { id: LOSNA }, size: "qm" }, { station: LOSNA, size: { qm: true } },
    { station: [LOSNA], size: ["qm"] }, { river: { station: LOSNA, size: "qm" } }, { stations: LOSNA, sizes: "qm" }];
  const writable = v => !["bigint", "symbol", "function"].includes(typeof v);                  // JSON cannot hold the others
  for (const s of STATIONS_BAD.filter(writable)) bad.push({ station: s, size: "qm" });
  for (const z of SIZES_BAD.filter(writable)) bad.push({ station: LOSNA, size: z });
  const first = parseStore(JSON.stringify({ v: 1, places: bad.map((r, i) => riverRow("r" + i, r)), seen: {} })).places;
  assert.equal(first.length, MAX_PLACES);
  for (const p of first) assert.equal(p.river, null, p.id);
  // one at a time, so that the row limit does not hide any of them
  for (const [i, r] of bad.entries()) {
    const one = parseStore(JSON.stringify({ v: 1, places: [riverRow("x", r)], seen: {} }));
    assert.equal(one.places.length, 1, String(i));
    assert.equal(one.places[0].river, null, JSON.stringify(r));
    assert.equal(one.places[0].name, "Cabin x");
  }
  const old = '{"v":1,"places":[{"id":"x","name":"A","lat":61,"lon":10,"muni":"3405","snowLimit":30}]}';             // a store from before the river limit
  assert.deepEqual(parseStore(old).places[0], { id: "x", name: "A", lat: 61, lon: 10, muni: "3405", muniName: null, added: null, snowLimit: 30, river: null });
});

test("parseStore: a station id is digits.digits.digits of at most 20 characters, and a size is one of qm, q5, q50", () => {
  for (const s of STATIONS_OK) assert.deepEqual(parseRivers([{ station: s, size: "qm" }])[0], { station: s, size: "qm" }, s);
  assert.equal(STATIONS_OK.at(-1).length, 20);
  for (const s of STATIONS_BAD) if (typeof s === "string") assert.equal(parseRivers([{ station: s, size: "qm" }])[0], null, JSON.stringify(s));
  for (const z of SIZES_OK) assert.deepEqual(parseRivers([{ station: LOSNA, size: z }])[0], { station: LOSNA, size: z }, z);
  for (const z of SIZES_BAD) if (typeof z === "string") assert.equal(parseRivers([{ station: LOSNA, size: z }])[0], null, JSON.stringify(z));
});

test("parseStore: a river limit with __proto__ or constructor keys is plain data and gives null unless it has its own two keys", () => {
  const text = (river) => `{"v":1,"places":[{"id":"a","name":"A","lat":61,"lon":10,"muni":"3405","river":${river}}]}`;
  assert.equal(parseStore(text('{"__proto__":{"station":"2.145.0","size":"qm"}}')).places[0].river, null);
  assert.equal(parseStore(text('{"constructor":{"station":"2.145.0","size":"qm"}}')).places[0].river, null);
  assert.deepEqual(parseStore(text('{"__proto__":{"x":1},"station":"2.145.0","size":"qm"}')).places[0].river, { station: LOSNA, size: "qm" });
  assert.equal({}.station, undefined);
  assert.equal({}.size, undefined);
  assert.equal(parseStore(text('{"station":"__proto__","size":"constructor"}')).places[0].river, null);
});

test("setRiverLimit: a valid station and size sets the limit as a new object, nothing else changes", () => {
  const s = many(2), [a, b] = s.places.map(p => p.id);
  const r = setRiverLimit(s, a, LOSNA, "qm");
  assert.equal(r.error, undefined);
  assert.deepEqual(r.store.places.map(p => p.river), [{ station: LOSNA, size: "qm" }, null]);
  assert.deepEqual(Object.keys(r.store.places[0].river), ["station", "size"]);
  assert.deepEqual(r.store.places.map(p => p.name), s.places.map(p => p.name));
  assert.deepEqual(r.store.places.map(p => p.snowLimit), s.places.map(p => p.snowLimit));
  assert.equal(r.store.places[1], s.places[1]);                                                    // the other place is the same object
  assert.deepEqual(r.store.seen, s.seen);
  assert.equal(r.store.v, 1);
  assert.notEqual(r.store, s);
  assert.equal(s.places[0].river, null);
  for (const station of STATIONS_OK) for (const size of SIZES_OK) {
    const got = setRiverLimit(s, b, station, size);
    assert.equal(got.error, undefined, `${station} ${size}`);
    assert.deepEqual(got.store.places[1].river, { station, size });
  }
  // a new limit replaces the old one, the station and the size each
  const q5 = setRiverLimit(r.store, a, LOSNA, "q5").store;
  assert.deepEqual(q5.places[0].river, { station: LOSNA, size: "q5" });
  assert.deepEqual(setRiverLimit(q5, a, "12.70.0", "q5").store.places[0].river, { station: "12.70.0", size: "q5" });
  assert.deepEqual(r.store.places[0].river, { station: LOSNA, size: "qm" });                     // the earlier store is as it was
});

test("setRiverLimit: the limit does not share its object with the input or with an earlier limit", () => {
  const s = many(2), [a, b] = s.places.map(p => p.id);
  const one = setRiverLimit(s, a, LOSNA, "qm").store;
  const two = setRiverLimit(one, b, LOSNA, "qm").store;
  assert.notEqual(two.places[0].river, two.places[1].river);
  two.places[1].river.size = "q50";
  assert.deepEqual(two.places[0].river, { station: LOSNA, size: "qm" });
  assert.deepEqual(one.places[0].river, { station: LOSNA, size: "qm" });
});

test("setRiverLimit: a null, undefined or empty size clears the limit, whatever the station is", () => {
  const s = many(2), [a, b] = s.places.map(p => p.id);
  const set = setRiverLimit(setRiverLimit(s, a, LOSNA, "qm").store, b, "12.70.0", "q50").store;
  for (const clear of [null, undefined, ""]) {
    for (const station of [LOSNA, "12.70.0", null, undefined, "", "x", 5, {}, [], "2.145", STATIONS_BAD[5]]) {
      const r = setRiverLimit(set, a, station, clear);
      assert.equal(r.error, undefined, `${label(clear)} ${label(station)}`);
      assert.deepEqual(r.store.places.map(p => p.river), [null, { station: "12.70.0", size: "q50" }]);
      assert.equal(r.store.places[1], set.places[1]);
    }
  }
  assert.equal(setRiverLimit(set, a, LOSNA).error, undefined);                                    // no size at all clears
  assert.equal(setRiverLimit(set, a, LOSNA).store.places[0].river, null);
  assert.deepEqual(setRiverLimit(s, a, LOSNA, null).store, s);                                    // clearing what is not set changes nothing
  assert.deepEqual(setRiverLimit(set, a, null, null).store.places[0].river, null);
});

test("setRiverLimit: a station that is not an id of the form digits.digits.digits is a limit error and gives the very same store", () => {
  const s = many(1), id = s.places[0].id;
  for (const station of STATIONS_BAD) {
    for (const size of SIZES_OK) {
      const r = setRiverLimit(s, id, station, size);
      assert.deepEqual([r.error, r.store], ["limit", s], `${label(station)} ${size}`);
    }
  }
  assert.equal(setRiverLimit(s, id, "1234567.1234567.1234", "qm").error, undefined);              // 20 characters
  assert.equal(setRiverLimit(s, id, "1234567.1234567.12345", "qm").error, "limit");               // 21
});

test("setRiverLimit: a size that is not qm, q5 or q50 is a limit error and gives the very same store", () => {
  const s = many(1), id = s.places[0].id;
  for (const size of SIZES_BAD) {
    for (const station of [LOSNA, "12.70.0"]) {
      const r = setRiverLimit(s, id, station, size);
      assert.deepEqual([r.error, r.store], ["limit", s], `${station} ${label(size)}`);
    }
  }
  assert.deepEqual(setRiverLimit(s, id, "x", "q100").error, "limit");                              // both wrong
  assert.deepEqual(setRiverLimit(s, id, undefined, undefined).error, undefined);                   // this is a clear, not a limit
  assert.equal(setRiverLimit(s, id, LOSNA, "qm").store.places[0].river.size, "qm");
});

test("setRiverLimit: an unknown place is missing, and the limit is checked first", () => {
  const s = many(2);
  for (const id of ["nope", undefined, null, 5, {}, ""]) {
    const r = setRiverLimit(s, id, LOSNA, "qm");
    assert.deepEqual([r.error, r.store], ["missing", s]);
    assert.equal(setRiverLimit(s, id, LOSNA, null).error, "missing");
    assert.equal(setRiverLimit(s, id, null, "").error, "missing");
    assert.equal(setRiverLimit(s, id, LOSNA, "q100").error, "limit");
    assert.equal(setRiverLimit(s, id, "x", "qm").error, "limit");
  }
  for (const store of [undefined, null, 5, "x", [], {}, { places: "x" }]) {
    const r = setRiverLimit(store, "a", LOSNA, "qm");
    assert.deepEqual([r.error, r.store], ["missing", store]);
    assert.deepEqual([setRiverLimit(store, "a", LOSNA, "nope").error, setRiverLimit(store, "a", LOSNA, "nope").store], ["limit", store]);
    assert.equal(setRiverLimit(store, "a", LOSNA, null).error, "missing");
  }
});

test("setRiverLimit: a place saved by an older version, with no river field, can be given one", () => {
  const old = storeOf(place("a", "Cabin"), place("b", "House"));
  assert.equal(Object.hasOwn(old.places[0], "river"), false);
  const r = setRiverLimit(old, "a", LOSNA, "q50");
  assert.deepEqual(r.store.places[0].river, { station: LOSNA, size: "q50" });
  assert.equal(r.store.places[1], old.places[1]);
  assert.equal(setRiverLimit(old, "a", LOSNA, null).store.places[0].river, null);
});

test("the river limit survives serialise and parseStore, rename, seen marks, the snow limit and removing another place", () => {
  let s = many(3);
  const [a, b, c] = s.places.map(p => p.id);
  s = setRiverLimit(s, a, LOSNA, "qm").store;
  s = setRiverLimit(s, c, "12.70.0", "q50").store;
  const want = [{ station: LOSNA, size: "qm" }, null, { station: "12.70.0", size: "q50" }];
  assert.deepEqual(s.places.map(p => p.river), want);
  assert.deepEqual(parseStore(serialise(s)), s);
  assert.deepEqual(parseStore(serialise(s)).places.map(p => p.river), want);
  assert.deepEqual(parseStore(serialise(parseStore(serialise(s)))), s);
  const renamed = renamePlace(s, a, "New name").store;
  assert.deepEqual(renamed.places.map(p => p.river), want);
  const marked = markSeen(withSeen(renamed, "alerts", { [b]: "a:1" }), "live", { [a]: { kind: "clear" } });
  assert.deepEqual(marked.places.map(p => p.river), want);
  const snowy = setSnowLimit(marked, a, 30).store;
  assert.deepEqual(snowy.places.map(p => [p.snowLimit, p.river]), [[30, want[0]], [null, null], [null, want[2]]]);
  const cleared = setSnowLimit(snowy, a, null).store;
  assert.deepEqual(cleared.places.map(p => p.river), want);
  const without = removePlace(snowy, b);
  assert.deepEqual(without.places.map(p => [p.id, p.river]), [[a, want[0]], [c, want[2]]]);
  assert.deepEqual(removePlace(snowy, a).places.map(p => p.river), [null, want[2]]);
  assert.deepEqual(parseStore(serialise(without)), without);
  // the river limit does not touch the snow limit, and a place saved later starts with none
  const both = setRiverLimit(snowy, a, LOSNA, "q5").store;
  assert.deepEqual(both.places.map(p => p.snowLimit), [30, null, null]);
  assert.deepEqual(setRiverLimit(both, a, null, null).store.places.map(p => [p.snowLimit, p.river]), [[30, null], [null, null], [null, want[2]]]);
  const more = addPlace(without, { name: "Third", lat: 50, lon: 10, muni: "3405" }, "2027-01-01T00:00:00Z");
  assert.deepEqual(more.store.places.map(p => p.river), [want[0], want[2], null]);
});

test("a stored river limit that is hostile is dropped on reading, and the rest of the store is kept", () => {
  const rows = [riverRow("a", { station: LOSNA, size: "qm" }), riverRow("b", { station: LOSNA, size: "huge" }), riverRow("c", "2.145.0"),
    { ...place("d", "Plain"), river: undefined }, riverRow("e", { station: "12.70.0", size: "q5" })];
  const s = parseStore(JSON.stringify({ v: 1, places: rows, seen: { live: { a: "clear", b: "clear" } } }));
  assert.deepEqual(s.places.map(p => [p.id, p.river]), [["a", { station: LOSNA, size: "qm" }], ["b", null], ["c", null], ["d", null],
    ["e", { station: "12.70.0", size: "q5" }]]);
  assert.deepEqual(s.seen, { live: { a: "clear", b: "clear" } });
  assert.deepEqual(parseStore(serialise(s)), s);
});

test("setRiverLimit does not change what it is given, and never throws", () => {
  const s = markSeen(many(2), "live", { [many(2).places[0].id]: { kind: "clear" } });
  const a = s.places[0].id;
  const set = setRiverLimit(s, a, LOSNA, "qm").store;
  const before = clone({ s, set });
  deepFreeze(s); deepFreeze(set);
  assert.doesNotThrow(() => {
    setRiverLimit(s, a, LOSNA, "q5");
    setRiverLimit(s, a, LOSNA, null);
    setRiverLimit(s, a, "x", "qm");
    setRiverLimit(s, "nope", LOSNA, "qm");
    setRiverLimit(set, a, "12.70.0", "q50");
    setRiverLimit(set, a, null, "");
  });
  assert.deepEqual(clone({ s, set }), before);
  const boom = () => { throw new Error("no"); };
  for (const bad of [{ toString: boom, valueOf: boom }, { get station() { return boom(); } }, new Proxy({}, { get: boom }), Symbol("s"), 10n, () => 1]) {
    assert.doesNotThrow(() => setRiverLimit(s, a, bad, "qm"));
    assert.doesNotThrow(() => setRiverLimit(s, a, LOSNA, bad));
    assert.doesNotThrow(() => setRiverLimit(s, bad, LOSNA, "qm"));
  }
  for (const bad of [{ toString: boom, valueOf: boom }, Symbol("s"), 10n, () => 1]) assert.doesNotThrow(() => setRiverLimit(bad, a, LOSNA, "qm"));
});

test("removePlace: the place and what was seen about it, in every scope", () => {
  let s = many(3);
  const [a, b, c] = s.places.map(p => p.id);
  s = markSeen(s, "live", { [a]: { kind: "clear" }, [b]: { kind: "clear" }, [c]: { kind: "clear" } });
  s = markSeen(s, "example: Hamar", { [a]: { kind: "clear" }, [b]: { kind: "clear" } });
  s = withSeen(s, "alerts", { [a]: "a:2", [c]: "a:1" });
  const r = removePlace(s, a);
  assert.deepEqual(r.places.map(p => p.id), [b, c]);
  assert.deepEqual(r.seen, { live: { [b]: "clear", [c]: "clear" }, "example: Hamar": { [b]: "clear" }, alerts: { [c]: "a:1" } });
  for (const scope of Object.keys(r.seen)) assert.equal(seenOf(r, scope, a), null);
  assert.notEqual(r, s);
  assert.deepEqual(parseStore(serialise(r)), r);
});

test("removePlace: an unknown id gives an equal new store; junk does not throw", () => {
  const s = markSeen(many(2), "live", { [many(2).places[0].id]: { kind: "clear" } });
  const r = removePlace(s, "nope");
  assert.deepEqual(r, s);
  assert.notEqual(r, s);
  for (const bad of [undefined, null, 5, "x", [], {}, { places: "x", seen: 5 }]) assert.deepEqual(removePlace(bad, "a"), emptyStore());
  assert.deepEqual(removePlace(s, undefined).places, s.places);
});

// ---- what the feed says ---------------------------------------------------------------------------------------------------
test("statusOf: a warning from the first day is kind now, with level, days and hazards", () => {
  const f = feed(warn("3405", "flood", [3, 1, 0]), warn("3405", "landslide", [0, 2, 0]), warn("3403", "flood", [4, 4, 4]));
  const st = statusOf(place("a", "Cabin"), f);
  assert.equal(st.kind, "now");
  assert.equal(st.level, 3);
  assert.equal(st.date, "2026-11-24");
  assert.equal(st.topDate, "2026-11-24");
  assert.deepEqual(st.hazards, ["flood", "landslide"]);
  assert.deepEqual(st.days, [{ date: "2026-11-24", level: 3, hazards: ["flood"] }, { date: "2026-11-25", level: 2, hazards: ["landslide"] },
    { date: "2026-11-26", level: 0, hazards: [] }]);
});

test("statusOf: a warning that starts later is kind later; the top day is the first one with the highest level", () => {
  const later = statusOf(place("a", "Cabin"), feed(warn("3405", "flood", [0, 2, 3])));
  assert.deepEqual([later.kind, later.level, later.date, later.topDate], ["later", 3, "2026-11-25", "2026-11-26"]);
  const tie = statusOf(place("a", "Cabin"), feed(warn("3405", "flood", [2, 3, 3])));
  assert.deepEqual([tie.kind, tie.level, tie.date, tie.topDate], ["now", 3, "2026-11-24", "2026-11-25"]);
  const red = statusOf(place("a", "Cabin"), feed(warn("3405", "landslide", [0, 0, 4]), warn("3405", "flood", [0, 0, 4])));
  assert.deepEqual([red.level, red.hazards], [4, ["flood", "landslide"]]);
});

test("statusOf: green days are not a warning; another municipality's warning is not mine", () => {
  for (const f of [feed(), feed(warn("3405", "flood", [1, 1, 1])), feed(warn("3403", "flood", [4, 4, 4]))]) {
    const st = statusOf(place("a", "Cabin"), f);
    assert.deepEqual([st.kind, st.level, st.date, st.topDate, st.hazards], ["clear", 0, null, null, []]);
    assert.equal(st.days.length, 3);
  }
});

test("statusOf: a feed that says nothing is never clear", () => {
  for (const f of UNKNOWN) {
    const st = statusOf(place("a", "Cabin"), f);
    assert.equal(["none", "unable", "pending", "failed"].includes(st.kind), true, JSON.stringify(f));
    assert.deepEqual([st.level, st.date, st.topDate, st.hazards, st.days], [0, null, null, [], []]);
  }
  assert.equal(statusOf(place("a", "Cabin"), null).kind, "none");
  assert.equal(statusOf(place("a", "Cabin"), { status: "unable" }).kind, "unable");
  assert.equal(statusOf(place("a", "Cabin"), { status: "pending" }).kind, "pending");
  assert.equal(statusOf(place("a", "Cabin"), { status: "approved" }).kind, "failed");
});

test("statusOf: a place outside the county, and a feed that cannot be read", () => {
  const f = feed(warn("3405", "flood", [3, 3, 3]));
  for (const p of [place("a", "Out", { muni: "" }), place("a", "Out", { muni: null }), { id: "a" }, null, undefined, 5]) {
    assert.equal(statusOf(p, f).kind, "outside");
  }
  for (const broken of [{ status: "approved", warnings: [{ municipality_id: "3405", days: 5 }] }, { status: "approved", warnings: [null] },
    { status: "approved", warnings: [{ municipality_id: "3405" }] }]) {
    const st = statusOf(place("a", "Cabin"), broken);
    assert.deepEqual([st.kind, st.level, st.date, st.hazards, st.days], ["failed", 0, null, [], []]);
  }
});

test("signature: a short text for a warning and for clear, null when nothing is known", () => {
  const warned = statusOf(place("a", "Cabin"), feed(warn("3405", "flood", [3, 1, 0]), warn("3405", "landslide", [0, 2, 0])));
  assert.equal(signature(warned), "w:3:2026-11-24:flood+landslide");
  assert.equal(signature(statusOf(place("a", "Cabin"), feed(warn("3405", "flood", [0, 2, 0])))), "w:2:2026-11-25:flood");
  assert.equal(signature(statusOf(place("a", "Cabin"), feed())), "clear");
  assert.equal(signature({ kind: "now", level: 3, date: "2026-11-24", hazards: [] }), "w:3:2026-11-24:");
  for (const f of [...UNKNOWN, { status: "approved", warnings: [{ municipality_id: "3405", days: 5 }] }]) assert.equal(signature(statusOf(place("a", "Cabin"), f)), null);
  assert.equal(signature(statusOf(place("a", "Out", { muni: "" }), feed())), null);
  for (const kind of ["none", "unable", "pending", "failed", "outside"]) assert.equal(signature({ kind, level: 3, date: "2026-11-24", hazards: ["flood"] }), null);
  for (const bad of [undefined, null, 5, "clear", [], {}, { kind: "weird" }]) assert.equal(signature(bad), null);
});

// ---- what changed ---------------------------------------------------------------------------------------------------------
const ONE = storeOf(place("a", "Cabin"));
const FEEDS = {
  yellow: feed(warn("3405", "flood", [2, 0, 0])),
  orange: feed(warn("3405", "flood", [3, 0, 0])),
  later: feed(warn("3405", "flood", [0, 3, 0])),
  slide: feed(warn("3405", "landslide", [3, 0, 0])),
  both: feed(warn("3405", "flood", [3, 0, 0]), warn("3405", "landslide", [2, 0, 0]), warn("3405", "landslide", [0, 2, 0])),
  clear: feed(),
};
const now = (name, p = ONE.places[0]) => statusOf(p, FEEDS[name]);
const seenAs = (name, scope = "live") => markSeen(ONE, scope, { a: now(name) });
const kinds = (store, name, scope = "live") => changesSince(store, scope, { a: now(name) }).map(c => c.kind);

test("changesSince: every kind of change", () => {
  assert.deepEqual(kinds(seenAs("clear"), "orange"), ["new"]);
  assert.deepEqual(kinds(seenAs("yellow"), "orange"), ["raised"]);
  assert.deepEqual(kinds(seenAs("orange"), "yellow"), ["lowered"]);
  assert.deepEqual(kinds(seenAs("orange"), "later"), ["moved"]);          // same level, the first day differs
  assert.deepEqual(kinds(seenAs("orange"), "slide"), ["moved"]);          // same level, the hazard differs
  assert.deepEqual(kinds(seenAs("orange"), "both"), ["moved"]);           // same level, one more hazard
  assert.deepEqual(kinds(seenAs("orange"), "clear"), ["ended"]);
  assert.deepEqual(kinds(seenAs("yellow"), "clear"), ["ended"]);
});

test("changesSince: nothing when nothing changed", () => {
  for (const name of Object.keys(FEEDS)) assert.deepEqual(kinds(seenAs(name), name), [], name);
});

test("changesSince: what a row says", () => {
  assert.deepEqual(changesSince(seenAs("clear"), "live", { a: now("orange") }),
    [{ id: "a", kind: "new", level: 3, date: "2026-11-24", hazards: ["flood"], was: "clear" }]);
  assert.deepEqual(changesSince(seenAs("yellow"), "live", { a: now("later") }),
    [{ id: "a", kind: "raised", level: 3, date: "2026-11-25", hazards: ["flood"], was: "w:2:2026-11-24:flood" }]);
  assert.deepEqual(changesSince(seenAs("orange"), "live", { a: now("yellow") }),
    [{ id: "a", kind: "lowered", level: 2, date: "2026-11-24", hazards: ["flood"], was: "w:3:2026-11-24:flood" }]);
  assert.deepEqual(changesSince(seenAs("orange"), "live", { a: now("both") }),
    [{ id: "a", kind: "moved", level: 3, date: "2026-11-24", hazards: ["flood", "landslide"], was: "w:3:2026-11-24:flood" }]);
  assert.deepEqual(changesSince(seenAs("orange"), "live", { a: now("clear") }),
    [{ id: "a", kind: "ended", level: 0, date: null, hazards: [], was: "w:3:2026-11-24:flood" }]);
});

test("changesSince: seen for the first time in a scope, a warning is new and clear is nothing", () => {
  assert.deepEqual(changesSince(ONE, "live", { a: now("orange") }),
    [{ id: "a", kind: "new", level: 3, date: "2026-11-24", hazards: ["flood"], was: null }]);
  assert.deepEqual(kinds(ONE, "later"), ["new"]);
  assert.deepEqual(kinds(ONE, "clear"), []);
  assert.deepEqual(kinds(emptyStore(), "clear"), []);
});

test("changesSince: an unknown feed is no news and does not touch what was seen", () => {
  const warned = seenAs("orange");
  for (const f of UNKNOWN) {
    const st = statusOf(ONE.places[0], f);
    assert.deepEqual(changesSince(warned, "live", { a: st }), [], JSON.stringify(f));
    assert.deepEqual(markSeen(warned, "live", { a: st }), warned, JSON.stringify(f));
    assert.deepEqual(changesSince(ONE, "live", { a: st }), []);
    assert.deepEqual(markSeen(ONE, "live", { a: st }).seen, { live: {} });
    assert.equal(seenOf(markSeen(ONE, "live", { a: st }), "live", "a"), null);
  }
});

test("changesSince: warning, then unknown, then the same warning reports nothing", () => {
  let s = seenAs("orange");
  s = markSeen(s, "live", { a: statusOf(ONE.places[0], { status: "unable" }) });
  s = markSeen(s, "live", { a: statusOf(ONE.places[0], null) });
  assert.equal(seenOf(s, "live", "a"), "w:3:2026-11-24:flood");
  assert.deepEqual(kinds(s, "orange"), []);
});

test("changesSince: warning, then unknown, then clear reports ended", () => {
  let s = seenAs("orange");
  s = markSeen(s, "live", { a: statusOf(ONE.places[0], { status: "pending" }) });
  assert.deepEqual(kinds(s, "clear"), ["ended"]);
  assert.deepEqual(kinds(s, "yellow"), ["lowered"]);
});

test("changesSince: a status that came before an unknown one: clear, unknown, warning is new", () => {
  let s = seenAs("clear");
  s = markSeen(s, "live", { a: statusOf(ONE.places[0], { status: "unable" }) });
  assert.equal(seenOf(s, "live", "a"), "clear");
  assert.deepEqual(kinds(s, "orange"), ["new"]);
});

test("changesSince: scopes are kept apart", () => {
  const s = markSeen(ONE, "live", { a: now("orange") });
  assert.deepEqual(kinds(s, "orange", "live"), []);
  assert.deepEqual(kinds(s, "orange", "example: Hamar"), ["new"]);
  const both = markSeen(s, "example: Hamar", { a: now("clear") });
  assert.deepEqual(kinds(both, "orange", "live"), []);
  assert.deepEqual(kinds(both, "orange", "example: Hamar"), ["new"]);
  assert.equal(seenOf(both, "live", "a"), "w:3:2026-11-24:flood");
  assert.equal(seenOf(both, "example: Hamar", "a"), "clear");
  assert.deepEqual(kinds(both, "clear", "live"), ["ended"]);
  assert.deepEqual(kinds(both, "clear", "example: Hamar"), []);
});

test("changesSince: rows follow the order of the saved places and only places that are saved", () => {
  const s = storeOf(place("z", "Zed"), place("a", "Ann"), place("m", "Mid"));
  const st = id => statusOf(s.places.find(p => p.id === id) || place(id, id), FEEDS.orange);
  const rows = changesSince(s, "live", { m: st("m"), ghost: st("ghost"), a: st("a"), z: st("z") });
  assert.deepEqual(rows.map(r => r.id), ["z", "a", "m"]);
  assert.deepEqual(changesSince(s, "live", { ghost: st("ghost") }), []);
});

test("changesSince: a place with no status is skipped; the others are still reported", () => {
  const s = storeOf(place("a", "Ann"), place("b", "Bo"));
  assert.deepEqual(changesSince(s, "live", { b: statusOf(s.places[1], FEEDS.orange) }).map(r => r.id), ["b"]);
});

test("changesSince: a stored mark that is not ours counts as nothing seen", () => {
  for (const mark of ["w:x", "x", "w:3", "w::", "clearly"]) {
    const s = withSeen(ONE, "live", { a: mark });
    assert.equal(seenOf(s, "live", "a"), mark);
    assert.deepEqual(changesSince(s, "live", { a: now("orange") }).map(c => [c.kind, c.was]), [["new", null]], mark);
    assert.deepEqual(changesSince(s, "live", { a: now("clear") }), [], mark);
  }
});

test("changesSince: junk gives no rows and no throw", () => {
  for (const scope of ["", undefined, null, 5, {}, []]) assert.deepEqual(changesSince(seenAs("clear"), scope, { a: now("orange") }), [], String(scope));
  for (const statuses of [undefined, null, 5, "x", [], {}, { a: null }, { a: 5 }, { a: { kind: "now" } }]) {
    assert.doesNotThrow(() => changesSince(ONE, "live", statuses));
  }
  for (const store of [undefined, null, 5, "x", [], {}, { places: "x" }, { places: [null, 5, {}], seen: 5 }]) {
    assert.deepEqual(changesSince(store, "live", { a: now("orange") }), []);
  }
});

test("changesSince: a hazards list in a row is a copy", () => {
  const st = now("orange");
  const [row] = changesSince(ONE, "live", { a: st });
  row.hazards.push("x");
  assert.deepEqual(st.hazards, ["flood"]);
});

// ---- markSeen, seenOf, withSeen ------------------------------------------------------------------------------------------
test("markSeen: stores the signature for each saved place in the scope", () => {
  const s = many(3);
  const [a, b, c] = s.places.map(p => p.id);
  const r = markSeen(s, "live", { [a]: { kind: "clear" }, [b]: { kind: "later", level: 2, date: "2026-11-26", hazards: ["landslide"] } });
  assert.deepEqual(r.seen, { live: { [a]: "clear", [b]: "w:2:2026-11-26:landslide" } });
  assert.deepEqual(r.places, s.places);
  assert.notEqual(r, s);
  assert.equal(seenOf(r, "live", c), null);
  const r2 = markSeen(r, "live", { [b]: { kind: "clear" }, [c]: { kind: "now", level: 4, date: "2026-11-24", hazards: ["flood"] } });
  assert.deepEqual(r2.seen, { live: { [a]: "clear", [b]: "clear", [c]: "w:4:2026-11-24:flood" } });          // updates only the ids given
});

test("markSeen: ids that are not saved places are ignored; an empty or non-text scope changes nothing", () => {
  const s = many(1), id = s.places[0].id;
  assert.deepEqual(markSeen(s, "live", { ghost: { kind: "clear" } }).seen, { live: {} });
  assert.deepEqual(markSeen(s, "live", { ghost: { kind: "clear" }, [id]: { kind: "clear" } }).seen, { live: { [id]: "clear" } });
  for (const scope of ["", undefined, null, 5, {}, []]) assert.equal(markSeen(s, scope, { [id]: { kind: "clear" } }), s);
  for (const statuses of [undefined, null, 5, "x", [], {}]) assert.deepEqual(markSeen(s, "live", statuses).seen, { live: {} });
});

test("seenOf: the stored text, or null", () => {
  const s = withSeen(many(2), "live", { [many(2).places[0].id]: "clear" });
  const [a, b] = s.places.map(p => p.id);
  assert.equal(seenOf(s, "live", a), "clear");
  assert.equal(seenOf(s, "live", b), null);
  assert.equal(seenOf(s, "other", a), null);
  assert.equal(seenOf(s, "live", "ghost"), null);
  assert.equal(seenOf(s, "toString", "constructor"), null);
  for (const bad of [undefined, null, 5, "x", [], {}, { seen: 5 }, { seen: { live: 5 } }, { seen: { live: { a: 5 } } }, { seen: { live: { a: "" } } }]) {
    assert.equal(seenOf(bad, "live", "a"), null);
  }
  assert.equal(seenOf(s, undefined, a), null);
  assert.equal(seenOf(s, "live", undefined), null);
});

test("withSeen: stores marks of at most 80 characters for saved places", () => {
  const s = many(3);
  const [a, b, c] = s.places.map(p => p.id);
  const r = withSeen(s, "alerts", { [a]: "a:2:2026-11-25", [b]: "x".repeat(80), ghost: "a:1" });
  assert.deepEqual(r.seen, { alerts: { [a]: "a:2:2026-11-25", [b]: "x".repeat(80) } });
  assert.equal(seenOf(r, "alerts", a), "a:2:2026-11-25");
  assert.equal(seenOf(r, "alerts", c), null);
  assert.equal(seenOf(r, "alerts", "ghost"), null);
  assert.deepEqual(r.places, s.places);
  assert.notEqual(r, s);
});

test("withSeen: null, empty, too long and non-text marks leave what was stored", () => {
  const s = withSeen(many(1), "alerts", { [many(1).places[0].id]: "a:2" });
  const id = s.places[0].id;
  for (const mark of [null, undefined, "", "x".repeat(81), "x".repeat(5000), 5, true, {}, ["a:3"], NaN]) {
    assert.deepEqual(withSeen(s, "alerts", { [id]: mark }).seen, { alerts: { [id]: "a:2" } }, String(mark));
  }
  const fresh = withSeen(many(1), "alerts", { [id]: "x".repeat(81) });
  assert.deepEqual(fresh.seen, { alerts: {} });
  assert.equal(seenOf(fresh, "alerts", id), null);
});

test("withSeen: an empty or non-text scope returns the store unchanged", () => {
  const s = many(1), id = s.places[0].id;
  for (const scope of ["", undefined, null, 5, {}, [], true]) assert.equal(withSeen(s, scope, { [id]: "a:2" }), s);
});

test("withSeen: scopes are kept apart", () => {
  const s = many(1), id = s.places[0].id;
  let r = withSeen(s, "live", { [id]: "clear" });
  r = withSeen(r, "alerts", { [id]: "a:3" });
  r = withSeen(r, "example", { [id]: "w:2:2026-11-24:flood" });
  assert.deepEqual(r.seen, { live: { [id]: "clear" }, alerts: { [id]: "a:3" }, example: { [id]: "w:2:2026-11-24:flood" } });
  r = withSeen(r, "alerts", { [id]: "a:1" });
  assert.deepEqual([seenOf(r, "live", id), seenOf(r, "alerts", id), seenOf(r, "example", id)], ["clear", "a:1", "w:2:2026-11-24:flood"]);
});

test("withSeen: junk marks and stores do not throw", () => {
  const s = many(1);
  for (const sigs of [undefined, null, 5, "x", [], {}]) assert.deepEqual(withSeen(s, "live", sigs).seen, { live: {} });
  for (const store of [undefined, null, 5, "x", [], {}, { places: "x" }, { places: [], seen: 5 }, { places: [], seen: { live: 5 } }]) {
    assert.doesNotThrow(() => withSeen(store, "live", { a: "x" }));
    assert.deepEqual(withSeen(store, "live", { a: "x" }).places, []);
  }
});

test("seen marks of both kinds survive serialise and parseStore, and a removed place takes them along", () => {
  let s = many(2);
  const [a, b] = s.places.map(p => p.id);
  s = markSeen(s, "live", { [a]: { kind: "clear" }, [b]: { kind: "now", level: 3, date: "2026-11-24", hazards: ["flood"] } });
  s = withSeen(s, "alerts", { [a]: "a:2:2026-11-25:wind", [b]: "a:1" });
  s = withSeen(s, "live:alerts", { [a]: "x".repeat(80) });
  const back = parseStore(serialise(s));
  assert.deepEqual(back, s);
  assert.equal(seenOf(back, "alerts", a), "a:2:2026-11-25:wind");
  assert.equal(seenOf(back, "live", b), "w:3:2026-11-24:flood");
  assert.equal(seenOf(back, "live:alerts", a), "x".repeat(80));
  const gone = parseStore(serialise(removePlace(back, a)));
  for (const scope of ["live", "alerts", "live:alerts"]) assert.equal(seenOf(gone, scope, a), null);
  assert.equal(seenOf(gone, "alerts", b), "a:1");
});

// ---- order ----------------------------------------------------------------------------------------------------------------
test("byConcern: highest level, then the earliest warned day, then the name in Norwegian order", () => {
  const P = { se: place("se", "Åse"), zed: place("zed", "Zed"), anna: place("anna", "Anna"), bo: place("bo", "Bo"), cat: place("cat", "Cat"),
    dag: place("dag", "Dag"), aaa: place("aaa", "Aaa"), red: place("red", "Red") };
  const st = (level, date) => ({ kind: level ? "now" : "clear", level, date });
  const statuses = { se: st(2, "2026-11-25"), zed: st(2, "2026-11-25"), anna: st(3, "2026-11-26"), bo: st(3, "2026-11-25"),
    cat: st(3, "2026-11-25"), dag: st(0, null), red: st(4, "2026-11-26") };                      // aaa has no status at all
  const input = [P.dag, P.se, P.anna, P.cat, P.aaa, P.zed, P.bo, P.red];
  const out = byConcern(input, statuses);
  assert.deepEqual(out.map(p => p.id), ["red", "bo", "cat", "anna", "zed", "se", "dag", "aaa"]);   // Norwegian order: "aa" counts as å, after z
  assert.notEqual(out, input);
  assert.deepEqual(input.map(p => p.id), ["dag", "se", "anna", "cat", "aaa", "zed", "bo", "red"]);
  assert.equal(out[0], P.red);
  assert.deepEqual(byConcern([...input].reverse(), statuses).map(p => p.id), out.map(p => p.id));      // the order does not depend on the input order
});

test("byConcern: a place with a date comes before one of the same level without; identical places keep their order", () => {
  const a = place("a", "Same"), b = place("b", "Same"), c = place("c", "Other");
  const out = byConcern([a, b, c], { a: { level: 2, date: null }, b: { level: 2, date: "2026-11-25" }, c: { level: 2, date: "2026-11-25" } });
  assert.deepEqual(out.map(p => p.id), ["c", "b", "a"]);
  assert.deepEqual(byConcern([b, a], {}).map(p => p.id), ["b", "a"]);
  assert.deepEqual(byConcern([c, b], {}).map(p => p.id), ["c", "b"]);
  assert.deepEqual(byConcern([], {}), []);
});

test("byConcern: works on statuses from statusOf, and junk does not throw", () => {
  const s = storeOf(place("a", "Cabin", { muni: "3403" }), place("b", "House", { muni: "3405" }), place("c", "Hut", { muni: "9999" }));
  const f = feed(warn("3405", "flood", [0, 3, 0]), warn("3403", "flood", [2, 0, 0]));
  const statuses = Object.fromEntries(s.places.map(p => [p.id, statusOf(p, f)]));
  assert.deepEqual(byConcern(s.places, statuses).map(p => p.id), ["b", "a", "c"]);
  for (const places of [undefined, null, 5, "x", {}]) assert.deepEqual(byConcern(places, {}), []);
  assert.deepEqual(byConcern([null, 5, place("a", "A")], null).map(p => p.id), ["a"]);
  assert.doesNotThrow(() => byConcern(s.places, { a: null, b: 5, c: { level: "x", date: 5 } }));
});

// ---- inputs are never changed ---------------------------------------------------------------------------------------------
test("no function changes what it is given", () => {
  let s = many(3);
  const [a, b, c] = s.places.map(p => p.id);
  s = markSeen(s, "live", { [a]: { kind: "clear" }, [b]: { kind: "now", level: 3, date: "2026-11-24", hazards: ["flood"] } });
  s = withSeen(s, "alerts", { [a]: "a:2" });
  const f = feed(warn("3405", "flood", [3, 2, 0]), warn("3405", "landslide", [0, 2, 0]));
  const statuses = { [a]: statusOf(s.places[0], f), [b]: statusOf(s.places[1], f), [c]: statusOf(s.places[2], feed()) };
  const input = { name: " Another ", lat: 59, lon: 9, muni: "3405", muniName: "Lillehammer" };
  const text = serialise(s);
  const before = clone({ s, statuses, input, f });
  deepFreeze(s); deepFreeze(statuses); deepFreeze(input); deepFreeze(f);
  const places = s.places.slice();
  assert.doesNotThrow(() => {
    parseStore(text);
    serialise(s);
    findNear(s, 60, 10);
    addPlace(s, input, T0);
    addPlace(s, { ...input, lat: 60, lon: 10 }, T0);                  // a duplicate
    addPlace(many(MAX_PLACES), input, T0);                            // a full store
    renamePlace(s, a, "New");
    renamePlace(s, "nope", "New");
    setSnowLimit(s, a, 40);
    setSnowLimit(s, a, "");
    setSnowLimit(s, "nope", 40);
    setSnowLimit(s, a, 0);
    setRiverLimit(s, a, "2.145.0", "qm");
    setRiverLimit(s, a, "", null);
    setRiverLimit(s, "nope", "2.145.0", "q5");
    setRiverLimit(s, a, "x", "qm");
    removePlace(s, a);
    statusOf(s.places[0], f);
    signature(statuses[a]);
    changesSince(s, "live", statuses);
    changesSince(s, "new scope", statuses);
    markSeen(s, "live", statuses);
    markSeen(s, "new scope", statuses);
    withSeen(s, "alerts", { [b]: "a:3", [c]: "a:1" });
    withSeen(s, "new scope", { [b]: "a:3" });
    seenOf(s, "live", a);
    byConcern(s.places, statuses);
  });
  assert.deepEqual(clone({ s, statuses, input, f }), before);
  assert.deepEqual(s.places, places);
  const r = addPlace(s, input, T0);
  assert.equal(r.store.places[3], r.place);
  assert.equal(r.store.places[0], s.places[0]);                       // unchanged places are shared, never edited
});

test("nothing throws on bad input", () => {
  const junk = [undefined, null, 0, NaN, Infinity, "", "x", true, [], [null], {}, { places: [null] }, () => 1, Symbol("s"), 10n, { get id() { throw new Error("boom"); } }];
  const fns = [parseStore, serialise, cleanName, findNear, addPlace, renamePlace, setSnowLimit, setRiverLimit, removePlace, statusOf, signature, changesSince,
    markSeen, seenOf, withSeen, byConcern];
  for (const fn of fns) {
    for (const x of junk) {
      for (const y of junk) assert.doesNotThrow(() => fn(x, y, x), `${fn.name}(${String(typeof x)}, ${String(typeof y)})`);
    }
  }
});
