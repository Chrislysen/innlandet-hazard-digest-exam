import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { prepare, slidesInMunicipality, slidesNear } from "../../app/js/landslide.js";

const doc = { retrieved: "2026-11-23T00:00:00+00:00", kinds: { 142: "Flomskred", 144: "Jordskred" },
  columns: ["lon", "lat", "kind", "year", "position_accuracy", "municipality_id"],
  events: [[11.0, 60.8, 144, 2011, "10 m", "3403"], [11.0, 60.8045, 142, 2023, "Eksakt", "3403"], [11.0, 60.83, 144, null, null, "3411"]] };

test("events are counted per municipality with first and latest year", () => {
  const s = prepare(doc);
  assert.deepEqual(slidesInMunicipality(s, "3403"), { n: 2, kinds: { 142: 1, 144: 1 }, first: 2011, latest: 2023 });
  assert.equal(slidesInMunicipality(s, "3434").n, 0);
});

test("events near a point are counted by radius; a missing year is not invented", () => {
  const s = prepare(doc);
  const near = slidesNear(s, 60.8, 11.0);                 // the three events are 0 m, ~500 m and ~3.3 km away
  assert.equal(near[1000].n, 2);
  assert.equal(near[5000].n, 3);
  assert.equal(near[5000].latest, 2023);
  assert.equal(slidesNear(s, 61.5, 9.0)[5000].n, 0);
  assert.equal(slidesNear(s, 61.5, 9.0)[5000].latest, null);
});

test("the stored register matches its own per-municipality counts", () => {
  const raw = JSON.parse(readFileSync(new URL("../../app/data/landslide/events.json", import.meta.url), "utf8"));
  const s = prepare(raw);
  assert.equal(s.events.length, raw.counts.kept);
  for (const [id, n] of Object.entries(raw.counts.per_municipality)) assert.equal(slidesInMunicipality(s, id).n, n);
  assert.equal(s.geojson.features.length, raw.counts.kept);
});
