import test from "node:test";
import assert from "node:assert/strict";
import * as G from "../../app/js/geo.js";

const DEG = G.R * Math.PI / 180;  // metres per degree of arc
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg || ""} ${a} vs ${b} (tol ${tol})`);
const square = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]];

test("haversine: one degree of arc, symmetry, zero", () => {
  near(G.haversine(0, 0, 0, 1), DEG, 0.01);
  near(G.haversine(60, 10, 61, 10), DEG, 0.01);
  near(G.haversine(60, 10, 61, 10), G.haversine(61, 10, 60, 10), 1e-6);
  assert.equal(G.haversine(60.5, 11.2, 60.5, 11.2), 0);
  near(G.haversine(0, 0, 0, 180), Math.PI * G.R, 1e-3);
  near(G.haversine(60, 0, 60, 1), DEG * Math.cos(60 * Math.PI / 180), 40, "east-west degree at 60N is about half");
});

test("bearing: cardinal directions and range", () => {
  near(G.bearing(0, 0, 1, 0), 0, 1e-9);
  near(G.bearing(0, 0, 0, 1), 90, 1e-9);
  near(G.bearing(1, 0, 0, 0), 180, 1e-9);
  near(G.bearing(0, 1, 0, 0), 270, 1e-9);
  near(G.bearing(0, 0, 1, 1), 45, 0.01);
  const b = G.bearing(61, 10, 61, 9);
  assert.ok(b >= 0 && b < 360 && b > 260 && b < 280, `west-ish at 61N: ${b}`);
});

test("destination is the inverse of distance and bearing", () => {
  for (const [lat, lon, b, d] of [[60.8, 11.07, 0, 5000], [60.8, 11.07, 135, 34000], [61.5, 9, 270, 100000]]) {
    const [lo, la] = G.destination(lat, lon, b, d);
    near(G.haversine(lat, lon, la, lo), d, 1e-3);
    near((G.bearing(lat, lon, la, lo) - b + 540) % 360 - 180, 0, 1e-6);
  }
});

test("project: centre, north, east, round trip", () => {
  assert.deepEqual(G.project(60, 10, 60, 10), [0, 0]);
  const [x, y] = G.project(60, 10, 61, 10);
  near(x, 0, 1e-6); near(y, DEG, 0.01);
  const [x2, y2] = G.project(0, 0, 0, 1);
  near(x2, DEG, 0.01); near(y2, 0, 1e-6);
  for (const [la, lo] of [[60.8, 11.2], [61.9, 8.5], [60.0, 12.9]]) {
    const [px, py] = G.project(60.5, 10.5, la, lo);
    near(Math.hypot(px, py), G.haversine(60.5, 10.5, la, lo), 1e-3, "distance from the centre is exact");
    const [lo2, la2] = G.unproject(60.5, 10.5, px, py);
    near(lo2, lo, 1e-9); near(la2, la, 1e-9);
  }
});

test("pointInPolygon: square, boundary, hole", () => {
  const sq = [square(0, 0, 10, 10)];
  assert.ok(G.pointInPolygon(5, 5, sq));
  assert.ok(!G.pointInPolygon(11, 5, sq));
  assert.ok(!G.pointInPolygon(5, -0.001, sq));
  assert.ok(G.pointInPolygon(0, 5, sq), "a point on an edge counts as inside");
  assert.ok(G.pointInPolygon(10, 10, sq), "so does a vertex");
  const holed = [square(0, 0, 10, 10), square(4, 4, 6, 6)];
  assert.ok(G.pointInPolygon(2, 2, holed));
  assert.ok(!G.pointInPolygon(5, 5, holed), "inside the hole is outside the polygon");
  assert.ok(G.pointInPolygon(4, 5, holed), "on the hole's edge is not inside the hole");
  assert.ok(!G.pointInPolygon(5, 5, []));
});

test("pointInPolygon: concave ring (U shape) and an open ring", () => {
  const u = [[0, 0], [9, 0], [9, 9], [6, 9], [6, 3], [3, 3], [3, 9], [0, 9]];  // not closed on purpose
  assert.ok(G.pointInRing(1, 8, u));
  assert.ok(G.pointInRing(8, 8, u));
  assert.ok(!G.pointInRing(4.5, 8, u), "in the notch");
  assert.ok(G.pointInRing(4.5, 1, u));
});

test("pointInGeometry: MultiPolygon with a hole, Polygon, unsupported type", () => {
  const multi = { type: "MultiPolygon", coordinates: [[square(0, 0, 4, 4)], [square(10, 10, 20, 20), square(12, 12, 18, 18)]] };
  assert.ok(G.pointInGeometry(2, 2, multi));
  assert.ok(G.pointInGeometry(11, 11, multi));
  assert.ok(!G.pointInGeometry(15, 15, multi), "hole of the second polygon");
  assert.ok(!G.pointInGeometry(7, 7, multi), "between the two parts");
  assert.ok(G.pointInGeometry(1, 1, { type: "Polygon", coordinates: [square(0, 0, 2, 2)] }));
  assert.ok(!G.pointInGeometry(1, 1, { type: "Point", coordinates: [1, 1] }));
  assert.deepEqual(G.bboxOfGeometry(multi), [0, 0, 20, 20]);
});

test("distanceToGeometry: square on the equator", () => {
  const g = { type: "Polygon", coordinates: [square(0, 0, 1, 1)] };
  const east = G.distanceToGeometry(0.5, 1.1, g);
  assert.equal(east.inside, false);
  near(east.d, 0.1 * DEG, 2);
  near(east.lon, 1, 1e-4); near(east.lat, 0.5, 1e-4);
  const corner = G.distanceToGeometry(1.1, 1.1, g);
  near(corner.d, G.haversine(1.1, 1.1, 1, 1), 1, "nearest point is the corner");
  near(corner.lon, 1, 1e-6); near(corner.lat, 1, 1e-6);
  const inside = G.distanceToGeometry(0.5, 0.5, g);
  assert.deepEqual([inside.d, inside.inside], [0, true]);
  assert.equal(G.distanceToGeometry(0.5, 1.5, g, 10000), null, "beyond the limit");
  near(G.distanceToGeometry(0.5, 1.1, g, 20000).d, 0.1 * DEG, 2, "within the limit");
});

test("distanceToGeometry: inside a hole measures to the hole edge; multipolygon takes the nearest part", () => {
  const holed = { type: "Polygon", coordinates: [square(0, 0, 1, 1), square(0.4, 0.4, 0.6, 0.6)] };
  const r = G.distanceToGeometry(0.5, 0.5, holed);
  assert.equal(r.inside, false);
  near(r.d, 0.1 * DEG, 10);
  const multi = { type: "MultiPolygon", coordinates: [[square(0, 0, 1, 1)], [square(3, 0, 4, 1)]] };
  near(G.distanceToGeometry(0.5, 2.5, multi).d, 0.5 * DEG, 50, "the right part is nearer");
  near(G.distanceToGeometry(0.5, 1.9, multi).d, 0.9 * DEG, 50, "the left part is nearer");
});

test("distance in Norway: 1 degree of latitude south of a polygon edge, and east-west scaling", () => {
  const g = { type: "Polygon", coordinates: [square(10, 61, 11, 62)] };
  near(G.distanceToGeometry(60, 10.5, g).d, DEG, 250, "edges are straight in the projection, not parallels: 0.1 % at most");
  const e = G.distanceToGeometry(61.5, 12, g).d;
  near(e, G.haversine(61.5, 12, 61.5, 11), 30, "east-west distance follows the parallel (about)");
  near(e, DEG * Math.cos(61.5 * Math.PI / 180), 60);
});

test("bboxDistance never exceeds the true distance", () => {
  const g = { type: "Polygon", coordinates: [square(10, 61, 11, 62)] };
  const bb = G.bboxOfGeometry(g);
  for (const [la, lo] of [[60, 9], [63, 12.5], [61.5, 13], [59.5, 10.5]]) {
    assert.ok(G.bboxDistance(la, lo, bb) <= G.distanceToGeometry(la, lo, g).d + 1e-6, `${la},${lo}`);
  }
  assert.equal(G.bboxDistance(61.5, 10.5, bb), 0);
});

test("compass8 and roundDistance", () => {
  assert.equal(G.compass8(0), "N"); assert.equal(G.compass8(359), "N"); assert.equal(G.compass8(22.4), "N");
  assert.equal(G.compass8(22.6), "NE"); assert.equal(G.compass8(90), "E"); assert.equal(G.compass8(180), "S");
  assert.equal(G.compass8(270), "W"); assert.equal(G.compass8(-45), "NW");
  assert.deepEqual(G.roundDistance(87), { unit: "m", value: 90 });
  assert.deepEqual(G.roundDistance(622), { unit: "m", value: 600 });
  assert.deepEqual(G.roundDistance(980), { unit: "km", value: 1 });
  assert.deepEqual(G.roundDistance(3449), { unit: "km", value: 3.4 });
  assert.deepEqual(G.roundDistance(34400), { unit: "km", value: 34 });
});

test("the terrain tile and pixel of a point follow the web-mercator tile scheme", () => {
  assert.deepEqual(G.tileOf(0, 0, 0), { z: 0, x: 0, y: 0, px: 128, py: 128 });
  assert.deepEqual(G.tileOf(61.8372, 8.5667, 12), { z: 12, x: 2145, y: 1146, px: 120, py: 116 });     // Lom
  assert.deepEqual(G.tileOf(60.79353, 11.06359, 12), { z: 12, x: 2173, y: 1171, px: 225, py: 50 });   // Hamar, by the lake
  const edge = G.tileOf(89.9, 179.9999, 3);
  assert.ok(edge.x === 7 && edge.y === 0 && edge.px <= 255 && edge.py >= 0);
});

test("Terrarium pixels decode to metres above sea level", () => {
  assert.equal(G.terrariumHeight(128, 0, 0), 0);
  assert.equal(G.terrariumHeight(129, 120, 179), 376 + 179 / 256);       // the pixel of the Lom tile above: 376.7 m
  assert.equal(G.terrariumHeight(127, 255, 0), -1);
});
