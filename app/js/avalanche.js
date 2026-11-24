// NVE's avalanche warning (Varsom snøskredvarsel) for a place, per day: the warning region the place lies in, and for each day NVE's
// danger level, its own name for the level and its own main text. The text and numbers are NVE's, shown as given: nothing here
// predicts, judges or fills in. The page asks its own server with the centre of a 1 km square; the server asks NVE.
// Pure functions, so node can test them. Never throws on bad input.
//
// NVE's scale: 1 Liten, 2 Moderat, 3 Betydelig, 4 Stor, 5 Meget stor. Level 0 means NVE has not assessed the region that day.
// That is not "no danger", and nothing here turns it into a danger level.

const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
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

const isLevel = v => typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= 5;
const text = v => (typeof v === "string" && v.trim() ? v.trim() : null);

// the region NVE gave: { id, name, type: "A" | "B" | null }, or null when the server says the point lies in no region;
// undefined when the region is not usable at all
function readRegion(r) {
  if (r === null) return null;
  if (!isObj(r) || !Number.isInteger(r.id) || typeof r.name !== "string" || !r.name.trim()) return undefined;
  return { id: r.id, name: r.name.trim(), type: r.type === "A" || r.type === "B" ? r.type : null };
}

// the server's answer -> { ok: true, today, retrieved, region: { id, name, type } | null, days: [{ date, level, name, main, ahead }] },
// or { ok: false }. level is NVE's number 0..5 as given; a row whose level is anything else is dropped, as is a row with no real
// date. Days come sorted by date; a date given twice keeps its first usable row. name and main are NVE's texts, trimmed, or null
// when NVE gave none. ahead is true for a date after today. An answer with days but no region is not an answer.
export function readAvalanche(doc) {
  try {
    if (!isObj(doc) || doc.ok !== true || !isDay(doc.today) || !Array.isArray(doc.days)) return { ok: false };
    const region = readRegion(doc.region);
    if (region === undefined) return { ok: false };
    const today = doc.today;
    const seen = new Set(), days = [];
    for (const r of doc.days) {
      if (!isObj(r) || !isDay(r.date) || !isLevel(r.level) || seen.has(r.date)) continue;
      seen.add(r.date);
      days.push({ date: r.date, level: r.level, name: text(r.name), main: text(r.main), ahead: r.date > today });
    }
    if (region === null && days.length) return { ok: false };
    days.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    return {
      ok: true, today, retrieved: typeof doc.retrieved === "string" && doc.retrieved.trim() ? doc.retrieved.trim() : null,
      region, days,
    };
  } catch (e) {
    return { ok: false };
  }
}

// the entry for the answer's own today, or null (no answer, no such day)
export function avalancheToday(a) {
  try {
    if (!isObj(a) || a.ok !== true || !Array.isArray(a.days) || typeof a.today !== "string") return null;
    for (const d of a.days) if (isObj(d) && d.date === a.today) return d;
    return null;
  } catch (e) {
    return null;
  }
}

// true when NVE has assessed the day: a level from 1 to 5. Level 0 is "not assessed", which is not "no danger".
export function assessed(day) {
  try {
    return isObj(day) && Number.isInteger(day.level) && day.level >= 1 && day.level <= 5;
  } catch (e) {
    return false;
  }
}
