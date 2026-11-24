// Which buildings touch NVE's calculated flood areas. Pure geometry (no DOM, no map), so node runs the same code in the tests.
// A building "touches" an area when its centre or one of its sampled corners lies inside it. That is a statement about
// two map layers lying on top of each other, not about water depth or damage.
import { inBBox, polygonsOf } from "./geo.js";

export const MAX_CORNERS = 12;

function bboxOfRing(ring) {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
  for (const p of ring) { if (p[0] < w) w = p[0]; if (p[0] > e) e = p[0]; if (p[1] < s) s = p[1]; if (p[1] > n) n = p[1]; }
  return [w, s, e, n];
}

// NVE's areas have tens of thousands of corners, and thousands of buildings are tested against them. The walls of an area
// are therefore sorted into horizontal bands once, so a point is only compared with the walls at its own latitude.
function bandsOf(poly, bbox) {
  let walls = 0;
  for (const ring of poly) walls += ring.length;
  const nb = Math.max(1, Math.min(512, Math.round(walls / 8)));
  const s = bbox[1], height = bbox[3] - bbox[1] || 1e-12, rows = Array.from({ length: nb }, () => []);
  const band = lat => Math.max(0, Math.min(nb - 1, Math.floor((lat - s) / height * nb)));
  for (const ring of poly) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const a = ring[j], b = ring[i];
      if (a[1] === b[1]) continue;  // a wall along the latitude is never crossed by a ray along the latitude
      for (let k = band(Math.min(a[1], b[1])), end = band(Math.max(a[1], b[1])); k <= end; k++) rows[k].push(a[0], a[1], b[0], b[1]);
    }
  }
  return { rows, band };
}

// even-odd rule over all rings of the area, so ground enclosed by the area (a hole) is outside
export function insideZone(z, lon, lat) {
  if (!inBBox(lon, lat, z.bbox)) return false;
  const e = z.bands.rows[z.bands.band(lat)];
  let inside = false;
  for (let i = 0; i < e.length; i += 4) {
    const y1 = e[i + 1], y2 = e[i + 3];
    if ((y1 > lat) !== (y2 > lat) && lon < (e[i + 2] - e[i]) * (lat - y1) / (y2 - y1) + e[i]) inside = !inside;
  }
  return inside;
}

// FeatureCollection of zones (properties.return_period) -> one entry per polygon: [{ y, bbox, poly, bands }]
export function zoneIndex(fc) {
  const out = [];
  for (const f of (fc && fc.features) || []) {
    const y = f && f.properties ? f.properties.return_period : null;
    if (!f || !f.geometry || typeof y !== "number") continue;
    for (const poly of polygonsOf(f.geometry)) {
      if (!poly[0] || poly[0].length < 4) continue;
      const bbox = bboxOfRing(poly[0]);
      out.push({ y, bbox, poly, bands: bandsOf(poly, bbox) });
    }
  }
  return out;
}

// the centre and up to MAX_CORNERS corners of every outer ring -> { pts: [[lon, lat], ...], bbox } (null for an empty shape)
export function samplePoints(geometry) {
  const pts = [];
  for (const poly of polygonsOf(geometry)) {
    const ring = poly[0] || [];
    const closed = ring.length > 1 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1];
    const n = closed ? ring.length - 1 : ring.length;
    if (n < 1) continue;
    let sx = 0, sy = 0;
    for (let i = 0; i < n; i++) { sx += ring[i][0]; sy += ring[i][1]; }
    pts.push([sx / n, sy / n]);
    const stride = Math.max(1, Math.ceil(n / MAX_CORNERS));
    for (let i = 0; i < n; i += stride) pts.push(ring[i]);
  }
  return pts.length ? { pts, bbox: bboxOfRing(pts) } : null;
}

// The smallest flood size whose area the building touches, among the sizes up to `step` (20 | 200 | 1000): the band the
// building stands in. 0 when it touches none of them.
export function reachedBy(geometry, index, step) {
  if (!geometry || !index || !index.length || !step) return 0;
  const s = samplePoints(geometry);
  if (!s) return 0;
  const b = s.bbox;
  let best = 0;
  for (const z of index) {
    if (z.y > step || (best && z.y >= best) || b[0] > z.bbox[2] || b[2] < z.bbox[0] || b[1] > z.bbox[3] || b[3] < z.bbox[1]) continue;
    for (const p of s.pts) if (insideZone(z, p[0], p[1])) { best = z.y; break; }
  }
  return best;
}

// step 20 | 200 | 1000: areas of that return period and of the smaller ones count, as they are drawn on the map
export const touchesZones = (geometry, index, step) => reachedBy(geometry, index, step) > 0;

// A ring moved outwards by `m` metres (inwards for a negative `m`), corner by corner along the bisector of the two walls
// that meet there. Sharp corners are limited so they are not shot far out. -> closed ring, or null for a shape without area
export function growRing(ring, m) {
  const pts = [];
  for (const p of ring || []) { const q = pts[pts.length - 1]; if (!q || q[0] !== p[0] || q[1] !== p[1]) pts.push(p); }
  if (pts.length > 1 && pts[0][0] === pts[pts.length - 1][0] && pts[0][1] === pts[pts.length - 1][1]) pts.pop();
  const n = pts.length;
  if (n < 3) return null;
  const lon0 = pts[0][0], lat0 = pts[0][1], kx = 111320 * Math.cos(lat0 * Math.PI / 180), ky = 110540;
  const P = pts.map(([x, y]) => [(x - lon0) * kx, (y - lat0) * ky]);
  let area = 0;
  for (let i = 0; i < n; i++) { const a = P[i], b = P[(i + 1) % n]; area += a[0] * b[1] - b[0] * a[1]; }
  if (Math.abs(area) < 1e-6) return null;
  const s = area > 0 ? 1 : -1;  // counter-clockwise rings have their outside to the right of each wall
  const normal = (a, b) => { const ex = b[0] - a[0], ey = b[1] - a[1], l = Math.hypot(ex, ey); return [s * ey / l, -s * ex / l]; };
  const out = [];
  for (let i = 0; i < n; i++) {
    const n1 = normal(P[(i + n - 1) % n], P[i]), n2 = normal(P[i], P[(i + 1) % n]);
    let bx = n1[0] + n2[0], by = n1[1] + n2[1];
    const l = Math.hypot(bx, by);
    if (l < 1e-9) { bx = n1[0]; by = n1[1]; } else { bx /= l; by /= l; }
    const d = m / Math.max(0.35, bx * n1[0] + by * n1[1]);
    out.push([lon0 + (P[i][0] + bx * d) / kx, lat0 + (P[i][1] + by * d) / ky]);
  }
  out.push(out[0]);
  return out;
}

// A building outline grown by `m` metres: the outer wall moves out and courtyards shrink, so the result encloses every wall
// of the original. Drawn slightly taller than the building, it covers it without two surfaces lying in the same plane.
export function growPolygon(poly, m) {
  const outer = growRing(poly && poly[0], m);
  if (!outer) return null;
  const rings = [outer];
  for (let k = 1; k < poly.length; k++) { const h = growRing(poly[k], -m); if (h) rings.push(h); }
  return rings;
}
