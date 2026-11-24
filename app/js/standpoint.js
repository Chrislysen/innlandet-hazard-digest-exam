// What can be said about one position, computed in the browser from files in app/data and the exported feed. No DOM here:
// node runs the same code in scripts/check_standpoint.py. The position is never sent anywhere, stored or put in a request.
import { bearing, bboxDistance, destination, distanceToGeometry, inBBox, pointInGeometry, polygonsOf, project } from "./geo.js";

export const NEAR_ZONE_M = 15000;       // zones of municipalities this close are loaded too; farther edges are reported as "more than"
export const ZONE_PERIODS = [20, 200, 1000];
export const RADII_KM = [25, 50, 100];
export const PRESETS = {
  hamar: { lat: 60.79353, lon: 11.06359, bearing: 280, nb: "Hamar, ved Mjøsa", en: "Hamar, by Lake Mjøsa" },
  "hamar-centre": { lat: 60.7945, lon: 11.068, bearing: 255, nb: "Hamar sentrum", en: "Hamar centre" },
  lillehammer: { lat: 61.1153, lon: 10.4662, bearing: 175, nb: "Lillehammer sentrum", en: "Lillehammer centre" },
  gran: { lat: 60.4167, lon: 10.5, bearing: 270, nb: "Gran, Brandbu", en: "Gran, Brandbu" },
  lom: { lat: 61.8372, lon: 8.5667, bearing: 160, nb: "Lom", en: "Lom" },
};

export const validLatLon = (lat, lon) => Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;

// "hamar" | "60.79,11.07" | "1" (open the mode, no pin yet) -> { preset } | { lat, lon } | { blank: true } | null
export function parseStand(v) {
  if (v === null || v === undefined) return null;
  const s = String(v).trim();
  if (s === "1" || s === "") return { blank: true };
  if (Object.hasOwn(PRESETS, s.toLowerCase())) return { preset: s.toLowerCase() };
  const m = s.match(/^(-?\d{1,2}(?:\.\d+)?)\s*[,; ]\s*(-?\d{1,3}(?:\.\d+)?)$/);
  if (m && validLatLon(+m[1], +m[2])) return { lat: +m[1], lon: +m[2] };
  return null;
}

// ---- municipalities ---------------------------------------------------------------------------------------------
export function findMunicipality(lon, lat, munis) {
  for (const f of (munis && munis.features) || []) {
    const b = f.properties.bbox;
    if (inBBox(lon, lat, b) && pointInGeometry(lon, lat, f.geometry)) return { id: f.properties.id, name: f.properties.name };
  }
  return null;
}

export function municipalitiesNear(lat, lon, munis, limitM, exceptId = null) {  // [{ id, name, d }] sorted by distance
  const out = [];
  for (const f of (munis && munis.features) || []) {
    if (f.properties.id === exceptId) continue;
    const r = distanceToGeometry(lat, lon, f.geometry, limitM, f.properties.bbox);
    if (r && r.d <= limitM) out.push({ id: f.properties.id, name: f.properties.name, d: r.d });
  }
  return out.sort((a, b) => a.d - b.d);
}

// ---- warnings in the feed ---------------------------------------------------------------------------------------
// -> "none" (no feed) | "unable" | "pending" | "failed" | "approved"
export function feedKind(feed) {
  if (!feed) return "none";
  // "approved" here means facts that may be shown: an approved digest, or NVE's warnings read today without a summary ("live")
  if (feed.status === "approved" || feed.status === "live") return Array.isArray(feed.warnings) ? "approved" : "failed";
  return ["unable", "pending"].includes(feed.status) ? feed.status : "failed";
}

export function feedDays(feed) {
  const ds = new Set((feed && feed.covered_days) || []);
  for (const w of (feed && feed.warnings) || []) for (const d of w.days) ds.add(d.date);
  return [...ds].sort();
}

// highest level per municipality on a day (yellow 2 and above only): Map id -> { level, hazards: [hazard of the highest level] }
export function levelsOnDay(feed, day) {
  const out = new Map();
  if (feedKind(feed) !== "approved") return out;
  for (const w of feed.warnings) {
    const d = w.days.find(x => x.date === day);
    if (!d || d.level < 2) continue;
    const cur = out.get(w.municipality_id);
    if (!cur || d.level > cur.level) out.set(w.municipality_id, { level: d.level, hazards: [w.hazard] });
    else if (d.level === cur.level && !cur.hazards.includes(w.hazard)) cur.hazards.push(w.hazard);
  }
  return out;
}

export const warningsOf = (feed, id) => (feedKind(feed) === "approved" ? feed.warnings.filter(w => w.municipality_id === id) : []);

// the day to open on: the first day on which the municipality has a warning, else the day with most warned municipalities
export function defaultDay(feed, muniId) {
  const days = feedDays(feed);
  if (feedKind(feed) !== "approved" || !days.length) return days[0] || null;
  const own = days.find(d => levelsOnDay(feed, d).has(muniId));
  if (own) return own;
  let best = days[0], n = -1;
  for (const d of days) { const c = levelsOnDay(feed, d).size; if (c > n) { n = c; best = d; } }
  return best;
}

// What the feed says about one municipality over the days it covers, as one answer:
//   kind "none" (no feed) | "unable" | "pending" | "failed": the feed says nothing, which is never "no warning"
//   kind "outside": the point is in no municipality of the county
//   kind "clear": approved, and no day at yellow level or above
//   kind "now": a warning on the first covered day; kind "later": the first warning comes on a later day
// days: [{ date, level, hazards }] (level 0 = below yellow); first: the first warned day; top: the day with the highest level
export function outlook(feed, muniId) {
  const kind = feedKind(feed);
  if (kind !== "approved") return { kind, days: [] };
  if (!muniId) return { kind: "outside", days: [] };
  const days = feedDays(feed).map(date => {
    const lv = levelsOnDay(feed, date).get(muniId);
    return { date, level: lv ? lv.level : 0, hazards: lv ? [...lv.hazards].sort() : [] };
  });
  const first = days.find(d => d.level >= 2) || null;
  if (!first) return { kind: "clear", days };
  const top = days.reduce((a, d) => (d.level > a.level ? d : a), first);
  return { kind: first.date === days[0].date ? "now" : "later", days, first, top };
}

// ---- flood zones --------------------------------------------------------------------------------------------------
// ctx.zonesIndex: parsed app/data/floodzones/index.json (or { error } / null); ctx.loadZones(id) -> FeatureCollection (throws on failure)
// Per return period: { kind: "inside" | "outside" | "empty" | "unavailable" | "unknown", d, bearing, far }
//   empty = the checked dataset has no zone for this municipality and period ("verified-empty"), never "safe"; `near` when a
//   neighbouring municipality's zone lies within NEAR_ZONE_M
//   outside carries `at`, the nearest point of the area as [lon, lat]
//   unavailable = the data could not be fetched; unknown = no information in the index for this municipality
export async function zoneFacts(lat, lon, muniId, munis, ctx) {
  const res = { periods: {}, ids: [], geo: { type: "FeatureCollection", features: [] }, ownPeriods: [] };
  const idx = ctx.zonesIndex;
  const entry = muniId && idx && !idx.error && idx.municipalities ? idx.municipalities[muniId] : null;
  const kindAll = k => { for (const y of ZONE_PERIODS) res.periods[y] = { kind: k }; return res; };
  if (!muniId) return kindAll("unknown");
  if (!idx || idx.error) return kindAll("unavailable");
  if (!entry) return kindAll("unknown");
  const hasZones = e => e && (e.status === "available" || e.status === "partial");
  const near = municipalitiesNear(lat, lon, munis, NEAR_ZONE_M, muniId).filter(n => hasZones(idx.municipalities[n.id]));
  const ids = [...(hasZones(entry) ? [muniId] : []), ...near.map(n => n.id)];
  const files = await Promise.all(ids.map(async id => { try { return [id, await ctx.loadZones(id)]; } catch (e) { return [id, null]; } }));
  const ownFailed = hasZones(entry) && !files.find(([id]) => id === muniId)[1];
  const seen = new Set();
  for (const [id, fc] of files) {
    if (!fc) continue;
    res.ids.push(id);
    for (const f of fc.features) {
      const key = `${f.properties.return_period}:${f.properties.objectid}`;
      if (seen.has(key)) continue;
      seen.add(key);
      res.geo.features.push(f);
    }
  }
  for (const y of ZONE_PERIODS) {
    const st = (entry.periods && entry.periods[String(y)]) || entry.status;
    const feats = res.geo.features.filter(f => f.properties.return_period === y);
    if (st === "unavailable" || (ownFailed && !feats.length)) { res.periods[y] = { kind: "unavailable" }; continue; }
    if (!feats.length) { res.periods[y] = { kind: "empty" }; continue; }
    let best = null;
    for (const f of feats) {
      const r = distanceToGeometry(lat, lon, f.geometry, best ? best.d : Infinity);
      if (!r) continue;
      if (r.inside) { best = r; break; }
      if (!best || r.d < best.d) best = r;
    }
    if (!best) res.periods[y] = { kind: "empty" };
    else if (st === "verified-empty" && !best.inside) {  // the dataset has no zone here; only a zone of a neighbouring municipality is near
      res.periods[y] = best.d <= NEAR_ZONE_M ? { kind: "empty", near: { d: best.d, bearing: bearing(lat, lon, best.lat, best.lon) } } : { kind: "empty" };
      continue;
    } else if (best.inside) res.periods[y] = { kind: "inside" };
    else res.periods[y] = { kind: "outside", d: best.d, far: best.d > NEAR_ZONE_M, bearing: bearing(lat, lon, best.lat, best.lon), at: [best.lon, best.lat] };
    if (feats.length && ownFailed) res.periods[y].partial = true;
  }
  const own = idx.municipalities[muniId];
  res.ownPeriods = ZONE_PERIODS.filter(y => (!own.periods || own.periods[String(y)] === "available") && hasZones(own)
    && res.geo.features.some(f => f.properties.return_period === y));
  return res;
}

// true when the point is inside an area of this set or within `m` metres of one: the set says something about this spot
export const NEAR_SPOT_M = 2000;
export const zonesNear = (zones, m = NEAR_SPOT_M) => ZONE_PERIODS.some(y => {
  const z = zones && zones.periods ? zones.periods[y] : null;
  return !!z && (z.kind === "inside" || (z.kind === "outside" && z.d <= m));
});

// The answer for a chosen flood size. A larger flood covers at least what a smaller one covers, but NVE's stored areas are
// not always drawn that way: about 7 % of the 20-year area has no 200-year area over it, and many places have no 1000-year
// layer. So the areas for the chosen size AND for the smaller sizes count, as they are drawn on the map.
//   { kind: "inside", y }    y = the chosen size when its own area covers the spot, else the largest smaller size whose area does
//   { kind: "outside", y, d, far, bearing, at }    the nearest edge among those areas
//   { kind: "empty" | "unavailable" | "unknown", near }    nothing to say for this size here; null when no size is chosen
export function floodVerdict(zones, step) {
  if (!zones || !zones.periods || !step) return null;
  const all = ZONE_PERIODS.filter(y => y <= step).map(y => ({ y, z: zones.periods[y] })).filter(o => o.z);
  const inside = all.filter(o => o.z.kind === "inside").pop();  // the list runs from small to large
  if (inside) return { kind: "inside", y: inside.y };
  const outs = all.filter(o => o.z.kind === "outside");
  if (outs.length) {
    const b = outs.reduce((a, o) => (o.z.d < a.z.d ? o : a));
    return { kind: "outside", y: b.y, d: b.z.d, far: !!b.z.far, bearing: b.z.bearing, at: b.z.at };
  }
  const own = zones.periods[step] || { kind: "unknown" };
  return { kind: own.kind, near: own.near };
}

// The next flood size, larger than the chosen one, whose area covers the spot: what to say to someone who stands outside
// the chosen flood's area but inside a bigger flood's. null when there is none (or no size is chosen).
export function nextReach(zones, step) {
  if (!zones || !zones.periods || !step) return null;
  return ZONE_PERIODS.find(y => y > step && zones.periods[y] && zones.periods[y].kind === "inside") || null;
}

// flood sizes with at least one loaded area (the municipality's own or a neighbour's nearby): what can be drawn and chosen
export const availablePeriods = zones => ZONE_PERIODS.filter(y => ((zones && zones.geo && zones.geo.features) || []).some(f => f.properties.return_period === y));

// zones: NVE's areas for today's climate; climate: NVE's areas calculated with a climate surcharge, a separate set with its
// own index (index.climate) and files. Some places have only one of the two. Without a climate index nothing is known.
export async function standFacts(lat, lon, munis, ctx) {
  const muni = findMunicipality(lon, lat, munis), id = muni && muni.id, idx = ctx.zonesIndex;
  const cidx = idx && !idx.error ? idx.climate || { municipalities: {} } : idx;
  const loadClimate = ctx.loadClimateZones || (async () => { throw new Error("no climate zones"); });
  const [zones, climate] = await Promise.all([zoneFacts(lat, lon, id, munis, ctx),
    zoneFacts(lat, lon, id, munis, { zonesIndex: cidx, loadZones: loadClimate })]);
  return { lat, lon, muni, zones, climate };
}

// ---- "Around you": municipalities with a warning on a day, by distance and direction --------------------------------
// levels: Map id -> { level, hazards }. -> [{ id, name, level, hazards, d, inside, bearing, point }] by level, then distance
// `kept`: an optional Map the caller owns for ONE point; distances found are stored in it per radius and reused
export function around(lat, lon, munis, levels, radiusM, kept = null) {
  const out = [];
  for (const f of munis.features) {
    const lv = levels.get(f.properties.id);
    if (!lv) continue;
    const key = `${radiusM}:${f.properties.id}`;
    const r = kept && kept.has(key) ? kept.get(key) : distanceToGeometry(lat, lon, f.geometry, radiusM, f.properties.bbox);
    if (kept) kept.set(key, r);
    if (!r || r.d > radiusM) continue;
    out.push({ id: f.properties.id, name: f.properties.name, level: lv.level, hazards: lv.hazards, d: r.d, inside: !!r.inside,
      bearing: r.inside ? null : bearing(lat, lon, r.lat, r.lon), point: r.inside ? [lon, lat] : [r.lon, r.lat] });
  }
  return out.sort((a, b) => b.level - a.level || a.d - b.d);
}

// The dial: every municipality near the pin in an azimuthal equidistant projection centred on the pin (metres east/north),
// so shapes are not simplified into sectors. Rim arcs give the directions in which a municipality lies.
// The geometry depends only on the place and the radius, so it is worked out once and reused when the day changes:
// -> [{ id, name, inside, rings, arc: { from, to } | null }]
export function dialGeometry(lat, lon, munis, radiusM) {
  const out = [], rim = [];
  for (let a = 0; a < 360; a += 2) rim.push([a, ...destination(lat, lon, a, radiusM)]);
  for (const f of munis.features) {
    const bb = f.properties.bbox;
    if (bboxDistance(lat, lon, bb) > radiusM) continue;
    const inside = inBBox(lon, lat, bb) && pointInGeometry(lon, lat, f.geometry);
    const rings = polygonsOf(f.geometry).map(p => p.map(ring => ring.map(([x, y]) => project(lat, lon, y, x))));
    const bs = [];
    for (const [a, x, y] of rim) if (inBBox(x, y, bb) && pointInGeometry(x, y, f.geometry)) bs.push(a);
    if (!inside) for (const p of rings.flat(2)) if (Math.hypot(p[0], p[1]) <= radiusM) bs.push((Math.atan2(p[0], p[1]) * 180 / Math.PI + 360) % 360);
    out.push({ id: f.properties.id, name: f.properties.name, inside, rings, arc: bs.length ? coverArc(bs) : null });
  }
  return out;
}

// levels: Map id -> { level, hazards }. -> { shapes: [{ id, name, level, inside, rings }], arcs: [{ id, level, from, to }] }
export function dialModel(lat, lon, munis, levels, radiusM, geometry = dialGeometry(lat, lon, munis, radiusM)) {
  const shapes = [], arcs = [];
  for (const g of geometry) {
    const lv = levels.get(g.id);
    shapes.push({ id: g.id, name: g.name, level: lv ? lv.level : 0, inside: g.inside, rings: g.rings });
    if (lv && g.arc) arcs.push({ id: g.id, level: lv.level, ...g.arc });
  }
  return { shapes, arcs };
}

function coverArc(bs) {  // smallest arc [from, to] (degrees, from..from+span) covering the bearings
  const s = [...new Set(bs.map(b => Math.round(b * 10) / 10))].sort((a, b) => a - b);
  if (s.length === 1) return { from: s[0] - 1, to: s[0] + 1 };
  let gap = -1, at = 0;
  for (let i = 0; i < s.length; i++) {
    const g = (s[(i + 1) % s.length] - s[i] + 360) % 360 || 360;
    if (g > gap) { gap = g; at = i; }
  }
  const from = s[(at + 1) % s.length];
  return { from, to: from + 360 - gap };
}
