import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MAX_CORNERS, growPolygon, growRing, insideZone, reachedBy, samplePoints, touchesZones, zoneIndex } from "../../app/js/wet.js";
import { distanceToEdges, pointInGeometry, pointInPolygon } from "../../app/js/geo.js";

const square = (lon, lat, half = 0.0001) => ({ type: "Polygon", coordinates: [[[lon - half, lat - half], [lon + half, lat - half],
  [lon + half, lat + half], [lon - half, lat + half], [lon - half, lat - half]]] });
const zone = (y, geometry) => ({ type: "Feature", properties: { return_period: y }, geometry });
// a 20-year area inside a larger 200-year area, with a hole in the larger one
const fc = { type: "FeatureCollection", features: [
  zone(20, square(11.0, 60.8, 0.001)),
  zone(200, { type: "Polygon", coordinates: [square(11.0, 60.8, 0.003).coordinates[0],
    [[11.0015, 60.8015], [11.0025, 60.8015], [11.0025, 60.8025], [11.0015, 60.8025], [11.0015, 60.8015]]] }),
  { type: "Feature", properties: {}, geometry: square(12, 61) },                    // no return period: ignored
  { type: "Feature", properties: { return_period: 20 }, geometry: null },           // no geometry: ignored
] };

test("the index has one entry per polygon and skips features it cannot use", () => {
  const idx = zoneIndex(fc);
  assert.equal(idx.length, 2);
  assert.deepEqual(idx.map(z => z.y), [20, 200]);
  assert.deepEqual(zoneIndex(null), []);
  assert.deepEqual(zoneIndex({ features: [{}] }), []);
  const multi = zoneIndex({ features: [zone(20, { type: "MultiPolygon", coordinates: [square(1, 1).coordinates, square(2, 2).coordinates] })] });
  assert.equal(multi.length, 2);
});

test("a building counts for the chosen flood size and every larger one, never for a smaller one", () => {
  const idx = zoneIndex(fc);
  const inBoth = square(11.0, 60.8), in200only = square(11.002, 60.799), outside = square(11.01, 60.81), inHole = square(11.002, 60.802);
  assert.equal(touchesZones(inBoth, idx, 20), true);
  assert.equal(touchesZones(inBoth, idx, 1000), true);
  assert.equal(touchesZones(in200only, idx, 20), false);
  assert.equal(touchesZones(in200only, idx, 200), true);
  assert.equal(touchesZones(in200only, idx, 1000), true);
  assert.equal(touchesZones(outside, idx, 1000), false);
  assert.equal(touchesZones(inHole, idx, 1000), false);          // dry ground enclosed by the area
  assert.equal(touchesZones(inBoth, idx, 0), false);             // no flood size chosen
  assert.equal(touchesZones(inBoth, [], 200), false);
  assert.equal(touchesZones(null, idx, 200), false);
  assert.equal(touchesZones({ type: "Point", coordinates: [11, 60.8] }, idx, 200), false);
});

test("a building that only reaches into the area with one corner still counts", () => {
  const idx = zoneIndex(fc);
  const straddling = square(11.0031, 60.8, 0.0002);              // centre just outside the 200-year edge at 11.003
  assert.equal(pointInGeometry(11.0031, 60.8, fc.features[1].geometry), false);
  assert.equal(touchesZones(straddling, idx, 200), true);
});

test("sampling keeps the centre and a bounded number of corners", () => {
  const ring = [];
  for (let i = 0; i < 200; i++) ring.push([11 + Math.cos(i / 200 * 2 * Math.PI) * 0.001, 60.8 + Math.sin(i / 200 * 2 * Math.PI) * 0.001]);
  ring.push(ring[0]);
  const s = samplePoints({ type: "Polygon", coordinates: [ring] });
  assert.ok(s.pts.length <= MAX_CORNERS + 1);
  assert.ok(Math.abs(s.pts[0][0] - 11) < 1e-9 && Math.abs(s.pts[0][1] - 60.8) < 1e-9);
  assert.equal(samplePoints({ type: "Polygon", coordinates: [[]] }), null);
});

test("with NVE's stored zones for Hamar, more ground counts as the chosen flood grows", () => {
  const raw = JSON.parse(readFileSync(new URL("../../app/data/floodzones/3403.geojson", import.meta.url), "utf8"));
  const idx = zoneIndex(raw);
  assert.ok(idx.length >= raw.features.length);
  const count = { 20: 0, 200: 0, 1000: 0 };
  for (let i = 0; i <= 40; i++) for (let j = 0; j <= 40; j++) {      // a grid of house-sized squares over the Hamar waterfront
    const b = square(11.03 + i * 0.002, 60.77 + j * 0.001, 0.00008);
    const hit = [20, 200, 1000].map(y => touchesZones(b, idx, y));
    assert.ok(!(hit[0] && !hit[1]) && !(hit[1] && !hit[2]));          // never in a smaller flood but not in a larger one
    hit.forEach((v, k) => { if (v) count[[20, 200, 1000][k]]++; });
  }
  assert.ok(count[20] > 0 && count[20] < count[200] && count[200] < count[1000], JSON.stringify(count));
  assert.equal(touchesZones(square(11.06359, 60.79353), idx, 20), true);   // the waterfront preset stands in the 20-year area
  assert.equal(touchesZones(square(9.0, 62.2), idx, 1000), false);
});

// metres from a point to the nearest wall of a ring
const toWall = (p, ring) => distanceToEdges(p[1], p[0], { type: "Polygon", coordinates: [ring] }).d;

test("a grown outline lies outside the original by the stated distance, whichever way the ring is wound", () => {
  const ccw = square(11.0, 60.8, 0.0002).coordinates[0], cw = [...ccw].reverse();
  for (const ring of [ccw, cw]) {
    const g = growRing(ring, 0.5);
    assert.equal(g.length, ring.length);
    assert.deepEqual(g[0], g[g.length - 1]);
    for (const p of g.slice(0, -1)) {
      assert.equal(pointInPolygon(p[0], p[1], [ring]), false);
      const d = toWall(p, ring);
      assert.ok(d > 0.45 && d < 0.8, `corner is ${d} m from the wall`);      // 0.5 m off both walls is 0.71 m from the corner
    }
    for (const p of ring) assert.equal(pointInPolygon(p[0], p[1], [g]), true);
  }
});

test("the inner corner of an L-shaped building also moves away from the building", () => {
  const k = 0.0001, L = [[0, 0], [4, 0], [4, 2], [2, 2], [2, 4], [0, 4], [0, 0]].map(([x, y]) => [11 + x * k, 60.8 + y * k]);
  const g = growRing(L, 0.5);
  for (const p of L) assert.equal(pointInPolygon(p[0], p[1], [g]), true);
  for (const p of g.slice(0, -1)) assert.equal(pointInPolygon(p[0], p[1], [L]), false);
});

test("courtyards shrink, shapes without area are refused, and sharp corners are limited", () => {
  const outer = square(11.0, 60.8, 0.0004).coordinates[0], yard = [...square(11.0, 60.8, 0.0001).coordinates[0]].reverse();
  const g = growPolygon([outer, yard], 0.5);
  assert.equal(g.length, 2);
  for (const p of g[1].slice(0, -1)) assert.equal(pointInPolygon(p[0], p[1], [yard]), true);      // the new yard lies inside the old one
  for (const p of yard) assert.equal(pointInPolygon(p[0], p[1], [g[0], g[1]]), true);             // so the old yard wall is covered
  assert.equal(growRing([[11, 60.8], [11.001, 60.8], [11.002, 60.8], [11, 60.8]], 0.5), null);       // three points on a line
  assert.equal(growRing([[11, 60.8], [11, 60.8]], 0.5), null);
  assert.equal(growRing(null, 0.5), null);
  assert.equal(growPolygon([[]], 0.5), null);
  const spike = [[11, 60.8], [11.002, 60.80001], [11, 60.80002], [11, 60.8]];                        // a very thin triangle
  for (const p of growRing(spike, 0.5).slice(0, -1)) assert.ok(toWall(p, spike) < 2, "the tip is not shot far out");
});

test("the banded test agrees with the plain point-in-polygon test on NVE's stored zones", () => {
  const raw = JSON.parse(readFileSync(new URL("../../app/data/floodzones/3403.geojson", import.meta.url), "utf8"));
  const idx = zoneIndex(raw);
  let seed = 12345, checked = 0, inside = 0;
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  for (const z of idx) {
    const [w, s, e, n] = z.bbox;
    for (let i = 0; i < 60; i++) {
      const lon = w + (e - w) * (rnd() * 1.2 - 0.1), lat = s + (n - s) * (rnd() * 1.2 - 0.1);   // also a little outside the box
      const plain = pointInPolygon(lon, lat, z.poly);
      assert.equal(insideZone(z, lon, lat), plain, `${lon}, ${lat}`);
      checked++; if (plain) inside++;
    }
  }
  assert.ok(checked > 5000 && inside > 500 && inside < checked - 500, `${inside} of ${checked} inside`);
});

test("a building stands in the band of the smallest flood that reaches it", () => {
  const idx = zoneIndex(fc);                                             // a 20-year area inside a larger 200-year area
  const inBoth = square(11.0, 60.8), in200only = square(11.002, 60.799), outside = square(11.01, 60.81);
  assert.equal(reachedBy(inBoth, idx, 1000), 20);
  assert.equal(reachedBy(inBoth, idx, 20), 20);
  assert.equal(reachedBy(in200only, idx, 1000), 200);
  assert.equal(reachedBy(in200only, idx, 20), 0);                        // the chosen flood is too small to reach it
  assert.equal(reachedBy(outside, idx, 1000), 0);
  assert.equal(reachedBy(inBoth, [...idx].reverse(), 1000), 20);         // whatever order the areas come in
  assert.equal(reachedBy(inBoth, idx, 0), 0);
  assert.equal(reachedBy(null, idx, 200), 0);
});
