// Offline place search over app/data/places.json (written by scripts/fetch_places.py, from Kartverket's place names plus the
// 46 municipalities). Runs entirely in the browser: what the user types is never sent anywhere. No DOM access, so node can test it.
const MIN_QUERY = 2;
const collator = new Intl.Collator("nb");

let cache = null;
export function loadPlaces(getJSON) {  // fetched and parsed once; null when the file is missing or unreadable
  return cache || (cache = (async () => {
    try { return prepare(await getJSON("data/places.json")); } catch (e) { return null; }
  })());
}

// lower case, Norwegian letters folded so that either spelling finds the other (å and aa -> a, ø and oe -> o, æ -> ae), other
// diacritics dropped, hyphens and punctuation read as spaces, repeated spaces collapsed
export function fold(s) {
  return String(s).toLowerCase().replace(/æ/g, "ae").replace(/ø/g, "o").replace(/å/g, "a")
    .normalize("NFD").replace(/\p{M}+/gu, "").replace(/aa/g, "a").replace(/oe/g, "o")
    .replace(/[\s\-–—_.,'’/()]+/g, " ").trim();
}

// -> { retrieved, types, entries } or null when the document cannot be used. Rows that are not usable are skipped.
export function prepare(doc) {
  try {
    if (!doc || !Array.isArray(doc.columns) || !Array.isArray(doc.rows)) return null;
    const col = Object.fromEntries(doc.columns.map((c, i) => [c, i]));
    if (["name", "type", "municipality_id", "lat", "lon"].some(c => !(c in col))) return null;
    const types = doc.types && typeof doc.types === "object" ? doc.types : {};
    const prio = new Map(Object.keys(types).map((t, i) => [t, i]));  // the file lists the types town-like first
    const entries = [];
    for (const r of doc.rows) {
      if (!Array.isArray(r)) continue;
      const name = r[col.name], lat = r[col.lat], lon = r[col.lon];
      if (typeof name !== "string" || !Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      const key = fold(name);
      if (!key) continue;
      entries.push({ name, type: r[col.type], municipality_id: r[col.municipality_id], lat, lon, key,
        prio: prio.has(r[col.type]) ? prio.get(r[col.type]) : prio.size });
    }
    return entries.length ? { retrieved: doc.retrieved, types, entries } : null;
  } catch (e) { return null; }
}

export const typeLabel = (index, type, lang = "nb") => (index && index.types && index.types[type] && index.types[type][lang]) || type;

// best matches first: exact name, name starts with the query, a word of the name starts with it, then any substring; within a
// rank the more town-like type, then the shorter name, then Norwegian alphabetical order
export function search(index, query, limit = 8) {
  if (!index || !Array.isArray(index.entries) || typeof query !== "string" || query.trim().length < MIN_QUERY) return [];
  const q = fold(query), max = Number.isFinite(limit) ? Math.max(0, Math.floor(limit)) : 8;
  if (!q || !max) return [];
  const hits = [];
  for (const e of index.entries) {
    const i = e.key.indexOf(q);
    if (i < 0) continue;
    const rank = e.key === q ? 0 : i === 0 ? 1 : e.key.includes(" " + q) ? 2 : 3;
    hits.push({ e, rank });
  }
  hits.sort((a, b) => a.rank - b.rank || a.e.prio - b.e.prio || a.e.name.length - b.e.name.length
    || collator.compare(a.e.name, b.e.name) || collator.compare(String(a.e.municipality_id), String(b.e.municipality_id)));
  return hits.slice(0, max).map(({ e }) => ({ name: e.name, type: e.type, municipality_id: e.municipality_id, lat: e.lat, lon: e.lon }));
}
