import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fold, prepare, search, typeLabel, loadPlaces } from "../../app/js/places.js";
import { pointInGeometry } from "../../app/js/geo.js";

const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const COLUMNS = ["name", "type", "municipality_id", "lat", "lon"];
const doc = rows => ({ retrieved: "2026-11-24T00:00:00+00:00", columns: COLUMNS,
  types: { kommune: { nb: "Kommune", en: "Municipality" }, by: { nb: "By", en: "Town" }, tettsted: { nb: "Tettsted", en: "Built-up area" },
    grend: { nb: "Grend", en: "Hamlet" } }, rows });
const near = (a, b, tol) => assert.ok(Math.abs(a - b) <= tol, `${a} vs ${b}`);
const names = (ix, q, n) => search(ix, q, n).map(r => r.name);

test("fold: case, Norwegian letters both ways, spaces and hyphens", () => {
  assert.equal(fold("Øyer"), "oyer");
  assert.equal(fold("oeyer"), "oyer");
  assert.equal(fold("Åseral"), fold("aaseral"));
  assert.equal(fold("Åseral"), fold("aseral"));
  assert.equal(fold("Ærø"), fold("aero"));
  assert.equal(fold("  Nord   Aurdal "), "nord aurdal");
  assert.equal(fold("Nord-Aurdal"), "nord aurdal");
  assert.equal(fold("Müller"), "muller");
  assert.equal(fold(""), "");
});

test("search is case-insensitive and finds either spelling of the Norwegian letters", () => {
  const ix = prepare(doc([["Øyer", "kommune", "3440", 61.26, 10.42], ["Åseral", "grend", "9999", 58.6, 7.4],
    ["Ærøy", "grend", "3401", 60, 12], ["Nord-Aurdal", "kommune", "3451", 60.9, 9.4]]));
  for (const q of ["øyer", "ØYER", "oyer", "Oyer", "oeyer"]) assert.deepEqual(names(ix, q), ["Øyer"], q);
  for (const q of ["åseral", "aseral", "aaseral", "ÅSERAL"]) assert.deepEqual(names(ix, q), ["Åseral"], q);
  for (const q of ["ærøy", "aeroy", "aeroey"]) assert.deepEqual(names(ix, q), ["Ærøy"], q);
  for (const q of ["nord aurdal", "Nord-Aurdal", "nord   aurdal", "  nord aurdal  "]) assert.deepEqual(names(ix, q), ["Nord-Aurdal"], q);
});

test("results carry name, type, municipality, lat and lon, as copies", () => {
  const ix = prepare(doc([["Rena", "tettsted", "3422", 61.13222, 11.37156]]));
  const [r] = search(ix, "rena");
  assert.deepEqual(r, { name: "Rena", type: "tettsted", municipality_id: "3422", lat: 61.13222, lon: 11.37156 });
  r.name = "changed";
  assert.equal(search(ix, "rena")[0].name, "Rena");
});

test("ranking: exact, starts with, a word starts with, substring", () => {
  const ix = prepare(doc([["Boss", "grend", "1", 60, 10], ["Ytre Os", "grend", "1", 60, 10], ["Osen", "grend", "1", 60, 10],
    ["Os", "grend", "1", 60, 10], ["Nes i Os-dalen", "grend", "1", 60, 10]]));
  assert.deepEqual(names(ix, "os"), ["Os", "Osen", "Ytre Os", "Nes i Os-dalen", "Boss"]);
});

test("ranking inside a rank: municipality and town before smaller types, then shorter, then alphabetical", () => {
  const ix = prepare(doc([["Lia", "grend", "1", 60, 10], ["Lia", "kommune", "2", 60, 10], ["Lia", "tettsted", "3", 60, 10], ["Lia", "by", "4", 60, 10]]));
  assert.deepEqual(search(ix, "lia").map(r => r.type), ["kommune", "by", "tettsted", "grend"]);
  const starts = prepare(doc([["Granvollen", "grend", "1", 60, 10], ["Gran", "grend", "1", 60, 10], ["Granli", "grend", "1", 60, 10],
    ["Granheim", "grend", "1", 60, 10], ["Gransherad", "tettsted", "1", 60, 10], ["Grani", "grend", "1", 60, 10]]));
  assert.deepEqual(names(starts, "gran").slice(1), ["Gransherad", "Grani", "Granli", "Granheim", "Granvollen"]);
  const tie = prepare(doc([["Åxe", "grend", "1", 60, 10], ["Zxe", "grend", "1", 60, 10], ["Axe", "grend", "1", 60, 10]]));
  assert.deepEqual(names(tie, "xe"), ["Axe", "Zxe", "Åxe"]);                      // Norwegian collation: å after z
});

test("unknown place types sort after the listed ones", () => {
  const d = doc([["Lia", "mystery", "1", 60, 10], ["Lia", "grend", "2", 60, 10]]);
  assert.deepEqual(search(prepare(d), "lia").map(r => r.type), ["grend", "mystery"]);
});

test("limit: default 8, explicit, never more than there are", () => {
  const rows = Array.from({ length: 20 }, (_, i) => [`Sted ${String.fromCharCode(97 + i)}`, "grend", "1", 60, 10]);
  const ix = prepare(doc(rows));
  assert.equal(search(ix, "sted").length, 8);
  assert.equal(search(ix, "sted", 3).length, 3);
  assert.equal(search(ix, "sted", 50).length, 20);
  assert.equal(search(ix, "sted", 0).length, 0);
  assert.equal(search(ix, "sted", -4).length, 0);
  assert.equal(search(ix, "sted", NaN).length, 8);
  assert.equal(search(ix, "sted", 2.9).length, 2);
});

test("queries shorter than two characters return nothing; spaces do not count", () => {
  const ix = prepare(doc([["Ås", "grend", "1", 60, 10], ["Aa", "grend", "1", 60, 10], ["Oslo", "by", "1", 60, 10]]));
  for (const q of ["", " ", "   ", "o", " o ", "å", "  å"]) assert.deepEqual(search(ix, q), [], JSON.stringify(q));
  for (const q of [undefined, null, 42, {}, ["oslo"]]) assert.deepEqual(search(ix, q), []);
  assert.deepEqual(names(ix, " os "), ["Oslo"]);
  assert.deepEqual(names(ix, "ås"), ["Ås"]);
  assert.deepEqual(search(ix, "zzzz"), []);
});

test("prepare returns null for a missing or malformed document and never throws", () => {
  const bad = [undefined, null, 0, "text", [], {}, { columns: COLUMNS }, { rows: [] }, { columns: "name", rows: [] }, { columns: COLUMNS, rows: "x" },
    { columns: ["name", "type", "lat", "lon"], rows: [["A", "b", 1, 2]] }, { columns: COLUMNS, rows: [] },
    { columns: COLUMNS, rows: [null, 3, "x", [], ["A"], [1, "t", "1", 1, 1], ["B", "t", "1", "x", 1], ["C", "t", "1", 1, null], ["", "t", "1", 1, 1], ["  ", "t", "1", 1, 1]] },
    { columns: COLUMNS, rows: { length: 1 } }, { get columns() { throw new Error("boom"); }, rows: [] }];
  for (const d of bad) assert.equal(prepare(d), null, `bad document #${bad.indexOf(d)}`);
  for (const ix of [null, undefined, {}, { entries: "x" }, 5]) assert.deepEqual(search(ix, "oslo"), []);
});

test("rows that are not usable are skipped, the others still found", () => {
  const ix = prepare(doc([null, ["Bad", "grend", "1", "x", 10], ["Good", "grend", "1", 60.5, 10.5], 7, ["NoLon", "grend", "1", 60, undefined]]));
  assert.deepEqual(search(ix, "good"), [{ name: "Good", type: "grend", municipality_id: "1", lat: 60.5, lon: 10.5 }]);
  assert.deepEqual(search(ix, "bad"), []);
  assert.deepEqual(search(ix, "nolon"), []);
});

test("typeLabel falls back to the code; the columns may come in any order", () => {
  const ix = prepare({ columns: ["lat", "lon", "municipality_id", "type", "name"], types: { by: { nb: "By", en: "Town" } }, rows: [[61, 9, "3437", "by", "Otta"]] });
  assert.deepEqual(search(ix, "otta"), [{ name: "Otta", type: "by", municipality_id: "3437", lat: 61, lon: 9 }]);
  assert.equal(typeLabel(ix, "by"), "By");
  assert.equal(typeLabel(ix, "by", "en"), "Town");
  assert.equal(typeLabel(ix, "grend", "en"), "grend");
  assert.equal(typeLabel(null, "by"), "by");
});

test("loadPlaces reads the file once and gives null when it cannot", async () => {
  let n = 0;
  const ix = await loadPlaces(async p => { n++; assert.equal(p, "data/places.json"); return doc([["Otta", "by", "3437", 61.77, 9.53]]); });
  assert.equal(search(ix, "otta").length, 1);
  assert.equal(await loadPlaces(async () => { throw new Error("again"); }), ix);
  assert.equal(n, 1);
});

// ---- the bundled file ----------------------------------------------------------------------------------------------
const real = read("../../app/data/places.json");
const munis = read("../../app/data/municipalities.geojson").features;
const byId = Object.fromEntries(munis.map(f => [f.properties.id, f]));
const ix = prepare(real);

test("bundled file: every place lies inside the municipality it names", () => {
  assert.ok(ix && ix.entries.length === real.rows.length, "all rows are usable");
  for (const e of ix.entries) {
    assert.ok(byId[e.municipality_id], `${e.name}: unknown municipality ${e.municipality_id}`);
    assert.ok(pointInGeometry(e.lon, e.lat, byId[e.municipality_id].geometry), `${e.name} is outside ${e.municipality_id}`);
  }
});

test("bundled file: well-known places are found in the municipality they belong to", () => {
  for (const [q, muni] of [["Rena", "Åmot"], ["Otta", "Sel"], ["Brandbu", "Gran"], ["Lillehammer", "Lillehammer"], ["Fagernes", "Nord-Aurdal"],
    ["Moelv", "Ringsaker"], ["Vinstra", "Nord-Fron"]]) {
    const hit = search(ix, q)[0];
    assert.ok(hit && fold(hit.name) === fold(q), `${q}: first hit ${hit && hit.name}`);
    const m = munis.find(f => f.properties.name === muni);
    assert.ok(m, `${muni} is one of the 46`);
    assert.equal(hit.municipality_id, m.properties.id, q);
    assert.ok(pointInGeometry(hit.lon, hit.lat, m.geometry), `${q} lies inside the ${muni} polygon`);
  }
});

test("bundled file: municipalities and towns come first; the Norwegian letters give the same answer", () => {
  const first = search(ix, "lillehammer")[0];
  assert.equal(first.type, "kommune");
  assert.equal(first.municipality_id, "3405");
  assert.deepEqual(search(ix, "oyer"), search(ix, "øyer"));
  assert.deepEqual(search(ix, "øyer")[0].municipality_id, "3440");
  assert.deepEqual(search(ix, "aamot"), search(ix, "Åmot"));
  assert.equal(search(ix, "åmot")[0].municipality_id, "3422");
  assert.deepEqual(search(ix, "REna"), search(ix, "rena"));
  assert.equal(search(ix, "gj", 5).length, 5);
});

test("bundled file: all 46 municipalities can be found by name", () => {
  for (const f of munis) {
    const hit = search(ix, f.properties.name, 20).find(r => r.type === "kommune" && r.municipality_id === f.properties.id);
    assert.ok(hit, f.properties.name);
    near(hit.lon, f.properties.center[0], 1e-5);
    near(hit.lat, f.properties.center[1], 1e-5);
  }
});

test("search is fast enough for every keystroke", () => {
  const t = performance.now();
  for (let i = 0; i < 500; i++) search(ix, i % 2 ? "st" : "grend");
  assert.ok(performance.now() - t < 1000, `500 searches took ${Math.round(performance.now() - t)} ms`);
});
