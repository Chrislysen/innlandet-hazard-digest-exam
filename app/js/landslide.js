// NVE's registered landslide events (app/data/landslide/events.json, written by scripts/fetch_landslide_data.py): position,
// kind, year. Registered events only: many slides are never registered, so "none here" never means "safe here".
// No DOM access, so node can test it.
import { haversine } from "./geo.js";

let cache = null;
export function loadSlides(getJSON) {  // fetched and parsed once; null when the file is missing or unreadable
  return cache || (cache = (async () => {
    try { return prepare(await getJSON("data/landslide/events.json")); } catch (e) { return null; }
  })());
}

export function prepare(doc) {
  const col = Object.fromEntries(doc.columns.map((c, i) => [c, i]));
  const events = doc.events.map(e => ({ lon: e[col.lon], lat: e[col.lat], kind: e[col.kind], year: e[col.year],
    accuracy: e[col.position_accuracy], muni: e[col.municipality_id] }));
  return { retrieved: doc.retrieved, kinds: doc.kinds, events,
    geojson: { type: "FeatureCollection", features: events.map(e => ({ type: "Feature",
      geometry: { type: "Point", coordinates: [e.lon, e.lat] }, properties: { kind: e.kind, year: e.year } })) } };
}

function tally(list) {
  const years = list.map(e => e.year).filter(Number.isFinite);
  const kinds = {};
  for (const e of list) kinds[e.kind] = (kinds[e.kind] || 0) + 1;
  return { n: list.length, kinds, first: years.length ? Math.min(...years) : null, latest: years.length ? Math.max(...years) : null };
}

export const slidesInMunicipality = (slides, muniId) => tally(slides.events.filter(e => e.muni === muniId));

// events whose registered position is within each radius (metres) of the point; the registered accuracy is not applied
export function slidesNear(slides, lat, lon, radii = [1000, 5000]) {
  const max = Math.max(...radii), dLat = max / 111000, dLon = dLat / Math.max(0.2, Math.cos(lat * Math.PI / 180));
  const near = [];
  for (const e of slides.events) {
    if (Math.abs(e.lat - lat) > dLat || Math.abs(e.lon - lon) > dLon) continue;
    const d = haversine(lat, lon, e.lat, e.lon);
    if (d <= max) near.push({ ...e, d });
  }
  return Object.fromEntries(radii.map(r => [r, tally(near.filter(e => e.d <= r))]));
}
