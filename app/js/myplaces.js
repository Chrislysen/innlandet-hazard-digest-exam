// "My places": a few named places a person has saved on this device, the warning for the municipality of each, and what changed
// since the person last looked. Pure logic: the screen reads and writes the storage and gives the time in as an ISO string.
// What is saved never leaves the device. This module never throws on bad input; text from storage is treated as hostile.
import { haversine } from "./geo.js";
import { outlook, validLatLon } from "./standpoint.js";

export const STORE_KEY = "farevarsel.places.v1";
export const MAX_PLACES = 12;
export const NAME_MAX = 40;
export const SAME_SPOT_M = 30;       // a second pin this close to a saved place is the same place
const MAX_TEXT = 200000;             // stored text longer than this is not read
const SIG_MAX = 80;                  // a stored signature is short; anything longer is not one of ours
export const SNOW_LIMIT_MIN = 1;     // the snow depth (cm) a person may ask to be told about: whole centimetres from 1 to 1000
export const SNOW_LIMIT_MAX = 1000;
const STATION_MAX = 20;              // a gauging station id such as "2.145.0" is short; anything longer is not one
const RIVER_SIZES = ["qm", "q5", "q50"];   // NVE's flood sizes for a station, smallest first, as in river.js: mean, 5-year, 50-year

// store: { v: 1, places: [place], seen: { [scope]: { [placeId]: signature } } }
// place: { id, name, lat, lon, muni, muniName, added, snowLimit, river }   muni = municipality id, added = ISO time the place was saved,
//   snowLimit = the depth in cm the person chose to be told about, or null (never set by us)
//   river = { station, size } when the person chose one of NVE's flood sizes at a gauging station to be told about, else null
const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
const isText = v => typeof v === "string" && v !== "";
const getOwn = (o, k) => (isObj(o) && Object.hasOwn(o, k) ? o[k] : undefined);
// a plain assignment of the key "__proto__" would change the prototype instead of adding a key
const setOwn = (o, k, v) => Object.defineProperty(o, k, { value: v, enumerable: true, writable: true, configurable: true });
const placesOf = store => (isObj(store) && Array.isArray(store.places) ? store.places.filter(p => isObj(p) && isText(p.id)) : []);
const seenMap = store => (isObj(store) && isObj(store.seen) ? store.seen : {});
const validLimit = v => Number.isInteger(v) && v >= SNOW_LIMIT_MIN && v <= SNOW_LIMIT_MAX;
const validStation = v => typeof v === "string" && v.length <= STATION_MAX && /^\d+\.\d+\.\d+$/.test(v);
const validSize = v => typeof v === "string" && RIVER_SIZES.includes(v);
// a stored river limit -> a new { station, size }, or null for anything else
const readRiver = r => {
  const station = getOwn(r, "station"), size = getOwn(r, "size");
  return validStation(station) && validSize(size) ? { station, size } : null;
};

export const emptyStore = () => ({ v: 1, places: [], seen: {} });

// Control characters become nothing, other white space one space; what is left is cut to NAME_MAX characters (not UTF-16 halves)
export function cleanName(raw) {
  if (typeof raw !== "string") return "";
  const s = raw.replace(/\p{Cc}/gu, c => (/\s/.test(c) ? " " : "")).replace(/\s+/g, " ").trim();
  return Array.from(s).slice(0, NAME_MAX).join("").trim();
}

// text from storage (a string, null or garbage) -> a valid store; rows that cannot be used are dropped
export function parseStore(text) {
  const out = emptyStore();
  if (typeof text !== "string" || text.length > MAX_TEXT) return out;
  let doc;
  try { doc = JSON.parse(text); } catch (e) { return out; }
  if (!isObj(doc) || doc.v !== 1 || !Array.isArray(doc.places)) return out;
  const ids = new Set();
  for (const r of doc.places) {
    if (out.places.length >= MAX_PLACES) break;
    if (!isObj(r) || !isText(r.id) || ids.has(r.id) || !isText(r.muni) || !validLatLon(r.lat, r.lon)) continue;
    const name = cleanName(r.name);
    if (!name) continue;
    ids.add(r.id);
    out.places.push({ id: r.id, name, lat: r.lat, lon: r.lon, muni: r.muni,
      muniName: typeof r.muniName === "string" ? r.muniName : null, added: typeof r.added === "string" ? r.added : null,
      snowLimit: validLimit(r.snowLimit) ? r.snowLimit : null, river: readRiver(r.river) });
  }
  if (isObj(doc.seen)) {
    for (const [scope, rows] of Object.entries(doc.seen)) {
      if (!isObj(rows)) continue;
      const kept = {};
      for (const [id, sig] of Object.entries(rows)) {
        if (ids.has(id) && isText(sig) && sig.length <= SIG_MAX) setOwn(kept, id, sig);
      }
      setOwn(out.seen, scope, kept);
    }
  }
  return out;
}

export function serialise(store) {
  try {
    const text = JSON.stringify(store);
    if (typeof text === "string") return text;
  } catch (e) { /* a store that cannot be written is replaced by an empty one */ }
  return JSON.stringify(emptyStore());
}

// ---- saving, renaming, removing -------------------------------------------------------------------------------------
// the saved place within m metres of the point (the nearest if there are several), else null
export function findNear(store, lat, lon, m = SAME_SPOT_M) {
  if (!validLatLon(lat, lon)) return null;
  const limit = Number.isFinite(m) ? m : SAME_SPOT_M;
  let best = null, bestD = Infinity;
  for (const p of placesOf(store)) {
    if (!validLatLon(p.lat, p.lon)) continue;
    const d = haversine(lat, lon, p.lat, p.lon);
    if (d <= limit && d < bestD) { best = p; bestD = d; }
  }
  return best;
}

// The id comes from the time it was saved, so the same input always gives the same id; a clash gets -2, -3, ...
function newId(store, nowIso) {
  const ms = typeof nowIso === "string" ? Date.parse(nowIso) : NaN;
  const base = "p" + (Number.isFinite(ms) ? ms.toString(36) : "0");
  const used = new Set(placesOf(store).map(p => p.id));
  let id = base;
  for (let n = 2; used.has(id); n++) id = `${base}-${n}`;
  return id;
}

// -> { store, place } or { store (the same object), error, place? }
// errors: "name" | "position" | "outside" | "duplicate" | "full"
export function addPlace(store, input, nowIso) {
  const { name, lat, lon, muni, muniName } = isObj(input) ? input : {};
  const clean = cleanName(name);
  if (!clean) return { store, error: "name" };
  if (!validLatLon(lat, lon)) return { store, error: "position" };
  if (!isText(muni)) return { store, error: "outside" };       // the app covers Innlandet only
  const same = findNear(store, lat, lon);
  if (same) return { store, error: "duplicate", place: same };
  const places = placesOf(store);
  if (places.length >= MAX_PLACES) return { store, error: "full" };
  const place = { id: newId(store, nowIso), name: clean, lat, lon, muni,
    muniName: typeof muniName === "string" ? muniName : null, added: typeof nowIso === "string" ? nowIso : null, snowLimit: null, river: null };
  return { store: { v: 1, places: [...places, place], seen: seenMap(store) }, place };
}

// -> { store } or { store (the same object), error: "name" | "missing" }; the name is checked first
export function renamePlace(store, id, name) {
  const clean = cleanName(name);
  if (!clean) return { store, error: "name" };
  const places = placesOf(store);
  if (!places.some(p => p.id === id)) return { store, error: "missing" };
  return { store: { v: 1, places: places.map(p => (p.id === id ? { ...p, name: clean } : p)), seen: seenMap(store) } };
}

// The snow depth the person wants to be told about, for one place. cm: null or "" clears it; a whole number from SNOW_LIMIT_MIN to
// SNOW_LIMIT_MAX, as a number or as a string of digits, sets it; anything else is not a limit.
// -> { store } or { store (the same object), error: "limit" | "missing" }; the limit is checked first
export function setSnowLimit(store, id, cm) {
  let limit;
  if (cm === null || cm === "") limit = null;
  else if (typeof cm === "number") limit = cm;
  else if (typeof cm === "string" && /^\d{1,4}$/.test(cm)) limit = Number(cm);
  else return { store, error: "limit" };
  if (limit !== null && !validLimit(limit)) return { store, error: "limit" };
  const places = placesOf(store);
  if (!places.some(p => p.id === id)) return { store, error: "missing" };
  return { store: { v: 1, places: places.map(p => (p.id === id ? { ...p, snowLimit: limit } : p)), seen: seenMap(store) } };
}

// The flood size the person wants to be told about, for one place: one of NVE's sizes at one gauging station.
// size: null, undefined or "" clears the limit (whatever the station is); a station id of the form 2.145.0 with "qm", "q5" or "q50" sets it;
// anything else is not a limit.
// -> { store } or { store (the same object), error: "limit" | "missing" }; the limit is checked first
export function setRiverLimit(store, id, station, size) {
  let river;
  if (size === null || size === undefined || size === "") river = null;
  else if (validStation(station) && validSize(size)) river = { station, size };
  else return { store, error: "limit" };
  const places = placesOf(store);
  if (!places.some(p => p.id === id)) return { store, error: "missing" };
  return { store: { v: 1, places: places.map(p => (p.id === id ? { ...p, river } : p)), seen: seenMap(store) } };
}

// the place goes, and so does what was seen about it, in every scope
export function removePlace(store, id) {
  const seen = {};
  for (const [scope, rows] of Object.entries(seenMap(store))) {
    const kept = {};
    if (isObj(rows)) for (const [pid, sig] of Object.entries(rows)) if (pid !== id) setOwn(kept, pid, sig);
    setOwn(seen, scope, kept);
  }
  return { v: 1, places: placesOf(store).filter(p => p.id !== id), seen };
}

// ---- what the feed says about a place ---------------------------------------------------------------------------------
// -> { kind, level, date, topDate, hazards, days }
//   kind and days as outlook() gives them; level = the highest level over the days ("now" and "later" only, else 0)
//   date = the first day at yellow or above, topDate = the day of the highest level (both null when there is none)
//   hazards = the hazards on all days at yellow or above, sorted
export function statusOf(place, feed) {
  try {
    const o = outlook(feed, isObj(place) && isText(place.muni) ? place.muni : null);
    const warned = o.days.filter(d => d.level >= 2);
    const live = o.kind === "now" || o.kind === "later";
    return { kind: o.kind, level: live ? Math.max(...o.days.map(d => d.level)) : 0, date: warned.length ? warned[0].date : null,
      topDate: o.top ? o.top.date : null, hazards: [...new Set(warned.flatMap(d => d.hazards))].sort(), days: o.days };
  } catch (e) {
    return { kind: "failed", level: 0, date: null, topDate: null, hazards: [], days: [] };   // a feed we cannot read says nothing
  }
}

// What to remember about a status, so that a later look can tell whether anything changed. null when nothing is known: a feed
// that is missing, pending or unreadable is not news about a place and must never be taken for "the warning has ended".
export function signature(status) {
  if (!isObj(status)) return null;
  if (status.kind === "clear") return "clear";
  if (status.kind !== "now" && status.kind !== "later") return null;
  return `w:${status.level}:${status.date}:${(Array.isArray(status.hazards) ? status.hazards : []).join("+")}`;
}

const readSig = s => {
  if (s === "clear") return { clear: true };
  const m = typeof s === "string" ? /^w:(\d+):([^:]*):(.*)$/.exec(s) : null;
  return m ? { clear: false, level: +m[1] } : null;           // anything else was not written by us: as if nothing was seen
};

// -> [{ id, kind, level, date, hazards, was }] in the order of the saved places
// kind = "new" | "raised" | "lowered" | "moved" | "ended"
// A place seen for the first time in this scope that is clear is not news; neither is an unknown status.
export function changesSince(store, scope, statuses) {
  const out = [];
  if (!isText(scope)) return out;
  const earlier = getOwn(seenMap(store), scope);
  for (const p of placesOf(store)) {
    const st = getOwn(statuses, p.id), cur = signature(st);
    if (cur === null) continue;
    const raw = getOwn(earlier, p.id), prev = readSig(raw);
    if (raw === cur) continue;
    const was = prev ? raw : null;
    const hazards = Array.isArray(st.hazards) ? [...st.hazards] : [];
    const row = kind => out.push({ id: p.id, kind, level: st.level, date: st.date, hazards, was });
    if (st.kind === "clear") {
      if (prev && !prev.clear) out.push({ id: p.id, kind: "ended", level: 0, date: null, hazards: [], was });
    } else if (!prev || prev.clear) row("new");
    else if (st.level > prev.level) row("raised");
    else if (st.level < prev.level) row("lowered");
    else row("moved");
  }
  return out;
}

// what was recorded for a place in a scope (a signature, or any other short mark the screen keeps), else null
export function seenOf(store, scope, id) {
  const v = getOwn(getOwn(seenMap(store), scope), id);
  return typeof v === "string" && v !== "" ? v : null;
}

// Record marks for saved places: sigs is { [placeId]: string | null }. Ids that are not saved places are ignored. A mark that is
// null, empty, too long or not a string leaves what was recorded: looking at a place while the feed is down must not turn
// "orange" into "nothing seen". An empty or non-string scope changes nothing.
export function withSeen(store, scope, sigs) {
  if (!isText(scope)) return store;
  const seen = {};
  for (const [s, rows] of Object.entries(seenMap(store))) setOwn(seen, s, isObj(rows) ? { ...rows } : {});
  const mine = isObj(getOwn(seen, scope)) ? getOwn(seen, scope) : {};
  for (const p of placesOf(store)) {
    const sig = getOwn(sigs, p.id);
    if (isText(sig) && sig.length <= SIG_MAX) setOwn(mine, p.id, sig);
  }
  setOwn(seen, scope, mine);
  return { v: 1, places: placesOf(store), seen };
}

// Record what is shown now, for the places in `statuses`; an unknown status gives no signature and leaves what was recorded
export function markSeen(store, scope, statuses) {
  const sigs = {};
  for (const p of placesOf(store)) setOwn(sigs, p.id, signature(getOwn(statuses, p.id)));
  return withSeen(store, scope, sigs);
}

// highest level first, then the earliest first warned day, then the name in Norwegian order
// a place without a status counts as clear
export function byConcern(places, statuses) {
  const level = p => { const s = getOwn(statuses, p.id); return isObj(s) && Number.isFinite(s.level) ? s.level : 0; };
  const date = p => { const s = getOwn(statuses, p.id); return isObj(s) && typeof s.date === "string" ? s.date : null; };
  const list = (Array.isArray(places) ? places : []).filter(p => isObj(p));
  return list.sort((a, b) => {
    const da = date(a), db = date(b);
    return level(b) - level(a) || (da === db ? 0 : da === null ? 1 : db === null ? -1 : da < db ? -1 : 1)
      || String(a.name).localeCompare(String(b.name), "nb");
  });
}
