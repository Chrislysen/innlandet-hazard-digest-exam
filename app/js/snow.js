// Modelled snow depth for a place, from NVE's snow model (seNorge): a value for every 1 km square of Norway, for past days and about
// nine days ahead. The numbers are NVE's own, shown as given: nothing here predicts or judges. The page asks its own server for one
// square (UTM zone 33, metres); the server asks NVE. Pure functions, so node can test them. Never throws on bad input.

const RAD = Math.PI / 180;
const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
const isNum = v => typeof v === "number" && Number.isFinite(v);

// ---- from latitude and longitude to the grid ---------------------------------------------------------------------
// UTM zone 33N on the GRS80 ellipsoid (EUREF89, the same as WGS84 for this purpose). The Kruger series stays accurate to well under
// a metre also 3 to 8 degrees from the central meridian, where the older short formulas drift.
const A_ELL = 6378137, F_ELL = 1 / 298.257222101;
const K0 = 0.9996, E0 = 500000, LON0 = 15;
const N = F_ELL / (2 - F_ELL);
const A_KR = (A_ELL / (1 + N)) * (1 + N ** 2 / 4 + N ** 4 / 64);
const ALPHA = [
  N / 2 - (2 / 3) * N ** 2 + (5 / 16) * N ** 3 + (41 / 180) * N ** 4,
  (13 / 48) * N ** 2 - (3 / 5) * N ** 3 + (557 / 1440) * N ** 4,
  (61 / 240) * N ** 3 - (103 / 140) * N ** 4,
  (49561 / 161280) * N ** 4,
];

// WGS84/EUREF89 degrees -> { x, y } metres in UTM zone 33N, or null when the point is not a valid place on the earth. A point more
// than 90 degrees from the central meridian is not given a position either: the series means nothing out there.
export function toUtm33(lat, lon) {
  if (!isNum(lat) || !isNum(lon) || lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
  let dl = lon - LON0;
  if (dl > 180) dl -= 360;
  if (dl < -180) dl += 360;
  if (Math.abs(dl) > 90 || Math.abs(lat) > 89.9) return null;
  const phi = lat * RAD, lam = dl * RAD;
  const q = (2 * Math.sqrt(N)) / (1 + N);
  const t = Math.sinh(Math.atanh(Math.sin(phi)) - q * Math.atanh(q * Math.sin(phi)));
  const xi = Math.atan2(t, Math.cos(lam));
  const eta = Math.asinh(Math.sin(lam) / Math.hypot(t, Math.cos(lam)));
  let e = eta, n = xi;
  for (let j = 1; j <= 4; j++) {
    e += ALPHA[j - 1] * Math.cos(2 * j * xi) * Math.sinh(2 * j * eta);
    n += ALPHA[j - 1] * Math.sin(2 * j * xi) * Math.cosh(2 * j * eta);
  }
  const x = E0 + K0 * A_KR * e, y = K0 * A_KR * n;
  return isNum(x) && isNum(y) ? { x, y } : null;
}

// the centre of the 1 km square the point lies in (the model's grid lines are on whole kilometres in UTM 33); null for a bad point
export function cellOf(lat, lon) {
  const p = toUtm33(lat, lon);
  if (!p) return null;
  return { x: Math.floor(p.x / 1000) * 1000 + 500, y: Math.floor(p.y / 1000) * 1000 + 500 };
}

// ---- reading the server's answer ---------------------------------------------------------------------------------
const MAX_CM = 2000;   // no snow depth or fall is this large; a number above it is a fault in the data, so it is not shown
const DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

// "YYYY-MM-DD" that is a real calendar day, else false (31 February and the like are not days)
function isDay(v) {
  if (typeof v !== "string") return false;
  const m = DATE.exec(v);
  if (!m) return false;
  const y = +m[1], mo = +m[2], d = +m[3];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d;
}

const cm = v => (isNum(v) && v >= 0 && v <= MAX_CM ? v : null);

// the server's answer -> { ok: true, masl, today, retrieved, cell: {x, y}, days: [{ date, depth, fresh, ahead }] }, or { ok: false }.
// depth and fresh are centimetres, null when the answer has no usable number. Days come sorted by date; a date given twice keeps
// its first row; a row with no real date is dropped. An answer with no square or no days list is not an answer.
export function readSnow(doc) {
  try {
    if (!isObj(doc) || doc.ok !== true || !isDay(doc.today) || !Array.isArray(doc.days)) return { ok: false };
    const c = doc.cell;
    if (!isObj(c) || !isNum(c.x) || !isNum(c.y)) return { ok: false };
    const today = doc.today;
    const seen = new Set(), days = [];
    for (const r of doc.days) {
      if (!isObj(r) || !isDay(r.date) || seen.has(r.date)) continue;
      seen.add(r.date);
      days.push({ date: r.date, depth: cm(r.depth_cm), fresh: cm(r.new_cm), ahead: r.date > today });
    }
    days.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    return {
      ok: true, masl: isNum(c.masl) ? c.masl : null, today,
      retrieved: typeof doc.retrieved === "string" && doc.retrieved.trim() ? doc.retrieved.trim() : null,
      cell: { x: c.x, y: c.y }, days,
    };
  } catch (e) {
    return { ok: false };
  }
}

// What the screen says, from the days of a readSnow answer; null when there is nothing to say (no answer, or no day with a depth).
//   now        the depth today, else on the latest earlier day that has one (a later day is never "now")
//   peak       the highest depth on a day after today (the earliest such day on a tie)
//   freshAhead the new snow NVE gives for the days after today, added up, to one decimal
//   freshMax   the day after today with the most new snow, when that is more than 0
//   lastDate   the last day that has a depth
export function snowSummary(snow) {
  try {
    if (!isObj(snow) || snow.ok !== true || !Array.isArray(snow.days) || typeof snow.today !== "string") return null;
    const days = snow.days.filter(d => isObj(d) && typeof d.date === "string");
    if (!days.some(d => isNum(d.depth))) return null;
    const today = snow.today;
    let now = null, peak = null, freshMax = null, lastDate = "", sum = 0;
    for (const d of days) {
      if (isNum(d.depth) && d.date > lastDate) lastDate = d.date;
      if (d.date <= today) {
        if (isNum(d.depth) && (now === null || d.date > now.date)) now = { date: d.date, depth: d.depth };
        continue;
      }
      if (isNum(d.depth) && (peak === null || d.depth > peak.depth || (d.depth === peak.depth && d.date < peak.date))) {
        peak = { date: d.date, depth: d.depth };
      }
      if (isNum(d.fresh)) {
        sum += d.fresh;
        if (d.fresh > 0 && (freshMax === null || d.fresh > freshMax.cm || (d.fresh === freshMax.cm && d.date < freshMax.date))) {
          freshMax = { date: d.date, cm: d.fresh };
        }
      }
    }
    return { now, peak, freshAhead: Math.round(sum * 10) / 10, freshMax, lastDate };
  } catch (e) {
    return null;
  }
}

// The first day, from today on, whose depth NVE gives as at least the limit the person chose: { date, depth, ahead }, else null
// (no answer, a limit that is not a number above 0, or no such day). A day with no depth is skipped, never read as 0; a day
// before today is history and does not count. ahead = the day is after today.
export function firstOver(snow, limitCm) {
  try {
    if (!isObj(snow) || snow.ok !== true || !Array.isArray(snow.days) || typeof snow.today !== "string") return null;
    if (!isNum(limitCm) || limitCm <= 0) return null;
    let first = null;
    for (const d of snow.days) {
      if (!isObj(d) || typeof d.date !== "string" || d.date < snow.today || !isNum(d.depth) || d.depth < limitCm) continue;
      if (first === null || d.date < first.date) first = { date: d.date, depth: d.depth, ahead: d.date > snow.today };
    }
    return first;
  } catch (e) {
    return null;
  }
}
