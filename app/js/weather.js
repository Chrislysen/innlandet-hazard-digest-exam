// Official weather danger warnings from the Norwegian Meteorological Institute (MET, MetAlerts 2.0 GeoJSON). Names, levels,
// periods and texts are MET's own: nothing here predicts or judges. Pure functions (the time comes in as milliseconds), so
// node can test them. Never throws on bad input.
import { pointInGeometry, bboxOfGeometry, inBBox } from "./geo.js";

// MET event values (the `event` property) that are about snow. The other values MET lists are blowingSnow, forestFire, gale,
// ice, icing, lightning, polarLow, rain, rainFlood, stormSurge and wind. "ice" is slippery roads and "icing" is ice on vessels:
// neither is snow.
export const SNOW_EVENTS = Object.freeze(["snow", "blowingSnow"]);
export const isSnow = event => typeof event === "string" && SNOW_EVENTS.includes(event);

const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
const isNum = v => typeof v === "number" && Number.isFinite(v);
const text = v => (typeof v === "string" ? v.trim() : "");
const COLOURS = { yellow: 2, orange: 3, red: 4 };
const HOUR = 3600000;
const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/;
const validLat = v => isNum(v) && v >= -90 && v <= 90;
const validLon = v => isNum(v) && v >= -180 && v <= 180;

// MET writes the level as "2; yellow; Moderate" (number; colour; severity). The colour decides; green and anything else is no warning.
function levelOf(v) {
  if (typeof v !== "string") return null;
  for (const part of v.split(";")) {
    const level = COLOURS[part.trim().toLowerCase()];
    if (level) return level;
  }
  return null;
}

function timeOf(v) {
  if (typeof v !== "string" || !ISO.test(v.trim())) return null;
  const ms = Date.parse(v.trim());
  return Number.isFinite(ms) ? ms : null;
}

// the start and end of an alert, in ms: MET's `when.interval` ([start, end] as ISO times); the end may be missing (null).
// For the app's labelled example only: `when.from_offset_h` and `when.to_offset_h` are hours from `baseMs`.
function intervalOf(when, baseMs) {
  if (!isObj(when)) return null;
  if (Array.isArray(when.interval)) {
    const from = timeOf(when.interval[0]);
    if (from === null) return null;
    const end = when.interval[1];
    if (end === undefined || end === null) return { from, to: null };
    const to = timeOf(end);
    return to === null ? null : { from, to };               // an end that is not a time makes the whole interval unusable
  }
  if (isNum(baseMs) && isNum(when.from_offset_h)) {
    const from = baseMs + when.from_offset_h * HOUR;
    return { from, to: isNum(when.to_offset_h) ? baseMs + when.to_offset_h * HOUR : null };
  }
  return null;
}

// a clean copy of a Polygon or MultiPolygon with [lon, lat] positions only, or null when any part of it is unusable
function cleanGeometry(g) {
  if (!isObj(g) || (g.type !== "Polygon" && g.type !== "MultiPolygon") || !Array.isArray(g.coordinates)) return null;
  const polys = g.type === "Polygon" ? [g.coordinates] : g.coordinates;
  if (!polys.length) return null;
  const out = [];
  for (const poly of polys) {
    if (!Array.isArray(poly) || !poly.length) return null;
    const rings = [];
    for (const ring of poly) {
      if (!Array.isArray(ring) || ring.length < 3) return null;
      const r = [];
      for (const p of ring) {
        if (!Array.isArray(p) || !validLon(p[0]) || !validLat(p[1])) return null;
        r.push([p[0], p[1]]);
      }
      rings.push(r);
    }
    out.push(rings);
  }
  return g.type === "Polygon" ? { type: "Polygon", coordinates: out[0] } : { type: "MultiPolygon", coordinates: out };
}

// One MET feature -> an alert, or the reason it is dropped.
function toAlert(f, i, baseMs) {
  if (!isObj(f) || !isObj(f.properties)) return { why: "shape" };
  const p = f.properties;
  if ((typeof p.status === "string" && p.status.trim().toLowerCase() !== "actual") || (typeof p.type === "string" && p.type.trim().toLowerCase() === "cancel")) return { why: "status" };
  const level = levelOf(p.awareness_level);
  if (level === null) return { why: "level" };
  const when = intervalOf(f.when, baseMs);
  if (!when || (when.to !== null && when.to < when.from)) return { why: "time" };
  const geometry = cleanGeometry(f.geometry);
  if (!geometry) return { why: "geometry" };
  const event = text(p.event);
  return { alert: {
    id: text(p.id) || `feature-${i}`, event, snow: isSnow(event), level, from: when.from, to: when.to,
    title: text(p.title), description: text(p.description), consequences: text(p.consequences), instruction: text(p.instruction),
    name: text(p.eventAwarenessName), area: text(p.area), geometry, bbox: bboxOfGeometry(geometry),  // name: MET's own word for the event
  } };
}

// MET FeatureCollection -> { ok: true, changed, alerts, dropped, droppedWhy }, or { ok: false } when it is not a FeatureCollection.
// A feature is dropped (and counted) when it is not a feature, is not an actual alert (a test or a cancellation), has no level
// that is yellow, orange or red, has no start time, or has no usable Polygon/MultiPolygon area.
export function parseAlerts(doc, opts) {
  try {
    if (!isObj(doc) || doc.type !== "FeatureCollection" || !Array.isArray(doc.features)) return { ok: false };
    const baseMs = isObj(opts) ? opts.baseMs : undefined;
    const alerts = [], droppedWhy = { shape: 0, status: 0, level: 0, time: 0, geometry: 0 };
    for (let i = 0; i < doc.features.length; i++) {
      let r;
      try { r = toAlert(doc.features[i], i, baseMs); } catch (e) { r = { why: "shape" }; }
      if (r.alert) alerts.push(r.alert); else droppedWhy[r.why]++;
    }
    const changed = typeof doc.lastChange === "string" && doc.lastChange.trim() ? doc.lastChange.trim() : null;
    return { ok: true, changed, alerts, dropped: doc.features.length - alerts.length, droppedWhy };
  } catch (e) {
    return { ok: false };
  }
}

// The alerts whose area contains the point and that have not ended at nowMs (one that starts later is kept), highest level first,
// then earliest start. A bad point or time gives [].
export function alertsAt(alerts, lat, lon, nowMs) {
  if (!Array.isArray(alerts) || !validLat(lat) || !validLon(lon) || !isNum(nowMs)) return [];
  const hit = [];
  for (const a of alerts) {
    try {
      if (!isObj(a) || !isNum(a.from) || (a.to !== null && !(a.to > nowMs))) continue;
      if (a.bbox && !inBBox(lon, lat, a.bbox)) continue;
      if (pointInGeometry(lon, lat, a.geometry)) hit.push(a);
    } catch (e) { /* a malformed alert never matches */ }
  }
  return hit.sort((x, y) => y.level - x.level || x.from - y.from || (x.id < y.id ? -1 : x.id > y.id ? 1 : 0));
}
