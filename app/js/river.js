// "River now": the flow measured at a nearby NVE gauging station, next to NVE's own flood sizes for that station (qm = the mean
// annual flow, q5 and q50 = the flows that come about once in 5 and once in 50 years). The numbers are NVE's, shown as given:
// nothing here predicts or judges. Pure functions, so node can test them. Never throws on bad input.
import { haversine } from "./geo.js";

export const STALE_HOURS = 6;                 // an older measurement is shown as old, not as "now"
const FUTURE_HOURS = 1;                       // a clock a little ahead is fine; further ahead than this is not a real "now"
const HOUR_MS = 3600000;
const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
const isNum = v => typeof v === "number" && Number.isFinite(v);
const isText = v => typeof v === "string" && v.trim() !== "";
const textOr = (v, other = null) => (isText(v) ? v.trim() : other);
const validPos = (lat, lon) => isNum(lat) && isNum(lon) && lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180;
export const SIZES = Object.freeze(["qm", "q5", "q50"]);    // NVE's flood sizes for a station, smallest first: mean, 5-year, 50-year
// the three sizes must be real flows that grow from one to the next; otherwise the station has no usable sizes
const sizesOk = s => isObj(s) && isNum(s.qm) && isNum(s.q5) && isNum(s.q50) && s.qm > 0 && s.qm < s.q5 && s.q5 < s.q50;

// the station file -> { retrieved, credit, sizes, stations: [{ id, name, river, muni, lat, lon, masl, qm, q5, q50 }] }, or null.
// Columns may come in any order. A row is kept only with an id, a valid position and 0 < qm < q5 < q50; a repeated id keeps its
// first row. A file with a missing column, or with no usable row, is not usable.
export function prepareRiver(doc) {
  try {
    if (!isObj(doc) || !Array.isArray(doc.columns) || !Array.isArray(doc.rows)) return null;
    const at = {};
    doc.columns.forEach((c, i) => { if (typeof c === "string" && !Object.hasOwn(at, c)) at[c] = i; });
    for (const c of ["id", "lat", "lon", "qm", "q5", "q50"]) if (!Object.hasOwn(at, c)) return null;
    const get = (row, c) => (Object.hasOwn(at, c) ? row[at[c]] : undefined);
    const ids = new Set(), stations = [];
    for (const row of doc.rows) {
      if (!Array.isArray(row)) continue;
      const id = get(row, "id"), lat = get(row, "lat"), lon = get(row, "lon");
      const qm = get(row, "qm"), q5 = get(row, "q5"), q50 = get(row, "q50");
      if (!isText(id) || ids.has(id.trim()) || !validPos(lat, lon) || !sizesOk({ qm, q5, q50 })) continue;
      ids.add(id.trim());
      const masl = get(row, "masl"), muni = get(row, "municipality_id");
      stations.push({ id: id.trim(), name: textOr(get(row, "name")), river: textOr(get(row, "river")), muni: textOr(muni),
        lat, lon, masl: isNum(masl) ? masl : null, qm, q5, q50 });
    }
    if (!stations.length) return null;
    const sizes = {};
    for (const k of SIZES) sizes[k] = isObj(doc.sizes) ? textOr(doc.sizes[k]) : null;
    return { retrieved: textOr(doc.retrieved), credit: textOr(doc.credit), sizes, stations };
  } catch (e) {
    return null;
  }
}

// up to n stations within maxM metres of the point, nearest first, each with `d` (metres); a tie goes to the lower id.
// Anything that is not a valid point, index, distance or count gives [].
export function stationsNear(index, lat, lon, maxM = 30000, n = 3) {
  try {
    if (!isObj(index) || !Array.isArray(index.stations) || !validPos(lat, lon)) return [];
    if (!isNum(maxM) || maxM < 0 || !Number.isInteger(n) || n < 1) return [];
    const found = [];
    for (const s of index.stations) {
      if (!isObj(s) || !isText(s.id) || !validPos(s.lat, s.lon)) continue;
      const d = haversine(lat, lon, s.lat, s.lon);
      if (d <= maxM) found.push({ ...s, d });
    }
    found.sort((a, b) => a.d - b.d || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    return found.slice(0, n);
  } catch (e) {
    return [];
  }
}

// "2026-11-24T16:00:00+00:00" -> milliseconds, or null for anything that is not a full date and time
const STAMP = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/;
function stampMs(v) {
  if (typeof v !== "string" || !STAMP.test(v)) return null;
  const ms = Date.parse(v);
  return Number.isFinite(ms) ? ms : null;
}

// the server's answer for one station -> { ok: true, station, flow, time, ageH, stale } or { ok: false }
//   flow = a finite number of at least 0, else null;  time = when it was measured, in ms, else null
//   ageH = hours from the measurement to nowMs (negative when it lies ahead), null when either is unknown
//   stale = no time, or older than STALE_HOURS, or more than an hour ahead of nowMs; also when nowMs is not a number,
//   because then nobody can say it is recent
export function readFlow(doc, nowMs) {
  try {
    if (!isObj(doc) || doc.ok !== true || !isText(doc.station)) return { ok: false };
    const flow = isNum(doc.flow) && doc.flow >= 0 ? doc.flow : null;
    const time = stampMs(doc.time);
    const age = time !== null && isNum(nowMs) ? nowMs - time : null;
    const stale = age === null || age > STALE_HOURS * HOUR_MS || age < -FUTURE_HOURS * HOUR_MS;
    return { ok: true, station: doc.station.trim(), flow, time, ageH: age === null ? null : age / HOUR_MS, stale };
  } catch (e) {
    return { ok: false };
  }
}

// The largest of NVE's sizes the flow has reached: { band: "below" | "qm" | "q5" | "q50", share: flow / qm to 2 decimals };
// null when there is no flow or the station has no usable sizes. A flow exactly at a size has reached it.
export function flowBand(flow, station) {
  try {
    if (!isNum(flow) || flow < 0 || !sizesOk(station)) return null;
    const band = flow >= station.q50 ? "q50" : flow >= station.q5 ? "q5" : flow >= station.qm ? "qm" : "below";
    return { band, share: Math.round((flow / station.qm) * 100) / 100 };
  } catch (e) {
    return null;
  }
}

// Has the flow reached the station's value for one of NVE's sizes (one of SIZES)? A flow exactly at the size has reached it.
// false for a flow that is not a finite number, a size that is not one of SIZES, and a station without usable sizes.
export function reached(flow, station, size) {
  try {
    if (!isNum(flow) || typeof size !== "string" || !SIZES.includes(size) || !sizesOk(station)) return false;
    return flow >= station[size];
  } catch (e) {
    return false;
  }
}
