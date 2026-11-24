// Geometry for the "Stand here" mode. Pure functions on WGS84 longitude/latitude in degrees; no DOM, so node can test them.
// Distances are on a sphere (R = 6371008.8 m). Point-to-polygon distances are measured in an azimuthal equidistant plane
// centred on the point, where distances from the centre are exact; edges are treated as straight lines in that plane.
export const R = 6371008.8;
const RAD = Math.PI / 180;

export function haversine(lat1, lon1, lat2, lon2) {
  const p1 = lat1 * RAD, p2 = lat2 * RAD, dp = p2 - p1, dl = (lon2 - lon1) * RAD;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

// initial bearing from point 1 to point 2, degrees clockwise from north, 0 <= b < 360
export function bearing(lat1, lon1, lat2, lon2) {
  const p1 = lat1 * RAD, p2 = lat2 * RAD, dl = (lon2 - lon1) * RAD;
  const y = Math.sin(dl) * Math.cos(p2), x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  return (Math.atan2(y, x) / RAD + 360) % 360;
}

export function destination(lat, lon, bearingDeg, dist) {  // -> [lon, lat]
  const p1 = lat * RAD, b = bearingDeg * RAD, c = dist / R;
  const p2 = Math.asin(Math.sin(p1) * Math.cos(c) + Math.cos(p1) * Math.sin(c) * Math.cos(b));
  const l2 = lon * RAD + Math.atan2(Math.sin(b) * Math.sin(c) * Math.cos(p1), Math.cos(c) - Math.sin(p1) * Math.sin(p2));
  return [((l2 / RAD + 540) % 360) - 180, p2 / RAD];
}

// azimuthal equidistant projection centred on (lat0, lon0): [east, north] in metres
export function project(lat0, lon0, lat, lon) {
  const p0 = lat0 * RAD, p = lat * RAD, dl = (lon - lon0) * RAD;
  const x = Math.cos(p) * Math.sin(dl), y = Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(dl);
  const s = Math.hypot(x, y);
  if (s < 1e-15) return [0, 0];
  const k = Math.atan2(s, Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(dl)) / s;
  return [R * k * x, R * k * y];
}

export function unproject(lat0, lon0, x, y) {  // -> [lon, lat]
  const d = Math.hypot(x, y);
  return d < 1e-9 ? [lon0, lat0] : destination(lat0, lon0, Math.atan2(x, y) / RAD, d);
}

// ---- point in polygon ------------------------------------------------------------------------------------------
// A ring is an array of [lon, lat]; closed or not. A polygon is [outer, ...holes]. A point on an edge counts as inside the
// ring (so inside the polygon unless it lies in a hole's interior).
function ringSide(x, y, ring) {  // 1 inside, 0 outside, 2 on the boundary
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi - y) * (xj - x) === (xi - x) * (yj - y) && Math.min(xi, xj) <= x && x <= Math.max(xi, xj)
      && Math.min(yi, yj) <= y && y <= Math.max(yi, yj)) return 2;
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside ? 1 : 0;
}

export function pointInRing(lon, lat, ring) { return ringSide(lon, lat, ring) > 0; }

export function pointInPolygon(lon, lat, poly) {
  if (!poly || !poly.length || ringSide(lon, lat, poly[0]) === 0) return false;
  for (let k = 1; k < poly.length; k++) if (ringSide(lon, lat, poly[k]) === 1) return false;
  return true;
}

export function polygonsOf(geom) {
  if (!geom) return [];
  if (geom.type === "Polygon") return [geom.coordinates];
  if (geom.type === "MultiPolygon") return geom.coordinates;
  return [];
}

export function pointInGeometry(lon, lat, geom) {
  return polygonsOf(geom).some(p => pointInPolygon(lon, lat, p));
}

export function bboxOfGeometry(geom) {  // [minLon, minLat, maxLon, maxLat]
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
  for (const poly of polygonsOf(geom)) for (const [x, y] of poly[0]) { if (x < a) a = x; if (x > c) c = x; if (y < b) b = y; if (y > d) d = y; }
  return [a, b, c, d];
}

export const inBBox = (lon, lat, b) => lon >= b[0] && lon <= b[2] && lat >= b[1] && lat <= b[3];

// lower bound (metres, slightly under-estimated) of the distance from a point to a bbox, used only to skip work
export function bboxDistance(lat, lon, b) {
  const dx = Math.max(b[0] - lon, 0, lon - b[2]) * RAD * R * Math.cos(Math.min(Math.max(Math.abs(lat), Math.abs(b[1]), Math.abs(b[3])), 89) * RAD);
  const dy = Math.max(b[1] - lat, 0, lat - b[3]) * RAD * R;
  return Math.hypot(dx, dy) * 0.97;
}

// ---- distance to polygon edges ---------------------------------------------------------------------------------
function segNearest(ax, ay, bx, by) {  // nearest point to the origin on segment a-b: [x, y, squared distance]
  const dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy;
  const t = l2 === 0 ? 0 : Math.max(0, Math.min(1, -(ax * dx + ay * dy) / l2));
  const x = ax + t * dx, y = ay + t * dy;
  return [x, y, x * x + y * y];
}

// nearest point on the edges of any ring of the geometry: { d metres, lon, lat }. Ignores whether the point is inside.
export function distanceToEdges(lat, lon, geom, limit = Infinity) {
  let best = limit * limit, bx = 0, by = 0, found = false;
  for (const poly of polygonsOf(geom)) {
    for (const ring of poly) {
      let [px, py] = project(lat, lon, ring[0][1], ring[0][0]);
      for (let i = 1; i < ring.length; i++) {
        const [qx, qy] = project(lat, lon, ring[i][1], ring[i][0]);
        const r = segNearest(px, py, qx, qy);
        if (r[2] < best) { best = r[2]; bx = r[0]; by = r[1]; found = true; }
        px = qx; py = qy;
      }
    }
  }
  if (!found) return null;
  const [nlon, nlat] = unproject(lat, lon, bx, by);
  return { d: Math.sqrt(best), lon: nlon, lat: nlat };
}

// distance from the point to the geometry: 0 and inside=true when the point is inside, otherwise the distance to the
// nearest edge and the nearest point; null when nothing is within `limit` metres. `bbox` is optional (precomputed).
export function distanceToGeometry(lat, lon, geom, limit = Infinity, bbox = null) {
  const bb = bbox || bboxOfGeometry(geom);
  if (inBBox(lon, lat, bb) && pointInGeometry(lon, lat, geom)) return { d: 0, inside: true, lon, lat };
  if (limit < Infinity && bboxDistance(lat, lon, bb) > limit) return null;
  const e = distanceToEdges(lat, lon, geom, limit);
  return e ? { d: e.d, inside: false, lon: e.lon, lat: e.lat } : null;
}

// ---- direction and distance wording ----------------------------------------------------------------------------
export const COMPASS8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
export const compassIndex = deg => Math.round((((deg % 360) + 360) % 360) / 45) % 8;
export const compass8 = deg => COMPASS8[compassIndex(deg)];

// rounded for reading: nearest 10 m under 100 m, 50 m under 1 km, 0.1 km under 10 km, whole km above
export function roundDistance(m) {
  if (m < 100) return { unit: "m", value: Math.round(m / 10) * 10 };
  if (m < 975) return { unit: "m", value: Math.round(m / 50) * 50 };
  if (m < 10000) return { unit: "km", value: Math.round(m / 100) / 10 };
  return { unit: "km", value: Math.round(m / 1000) };
}

// ---- terrain tiles (Terrarium encoding) ---------------------------------------------------------------------------------
// the web-mercator tile that holds a point at zoom z, and the pixel inside it: { z, x, y, px, py }
export function tileOf(lat, lon, z, size = 256) {
  const n = 2 ** z, la = Math.max(-85.0511, Math.min(85.0511, lat)) * Math.PI / 180;
  const fx = ((lon + 180) / 360) * n, fy = (1 - Math.asinh(Math.tan(la)) / Math.PI) / 2 * n;
  const x = Math.max(0, Math.min(n - 1, Math.floor(fx))), y = Math.max(0, Math.min(n - 1, Math.floor(fy)));
  return { z, x, y, px: Math.max(0, Math.min(size - 1, Math.floor((fx - x) * size))), py: Math.max(0, Math.min(size - 1, Math.floor((fy - y) * size))) };
}
// metres above sea level from one Terrarium pixel
export const terrariumHeight = (r, g, b) => r * 256 + g + b / 256 - 32768;
