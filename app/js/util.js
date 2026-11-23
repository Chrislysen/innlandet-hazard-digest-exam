export const LEVEL_HEX = { 1: "#cfe8d4", 2: "#f2c94c", 3: "#f2994a", 4: "#eb5757" };
export const LEVEL_LINE = { 2: "#8a6d00", 3: "#9a4a00", 4: "#a11d1d" };
export const ZONE_HEX = { 20: "#08519c", 200: "#4292c6", 1000: "#9ecae1" };
export const ZONE_PERIODS = [20, 200, 1000];
export const SLIDE_HEX = "#5b2a86";  // registered landslide events: not a warning colour and not a flood-zone blue

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) el.append(k instanceof Node ? k : String(k));
  return el;
}

export class HttpError extends Error {
  constructor(url, status) { super(`${url}: ${status}`); this.status = status; }
}

export async function getJSON(url, signal) {
  const r = await fetch(url, { cache: "no-store", signal });
  if (!r.ok) throw new HttpError(url, r.status);
  return r.json();
}

export const locale = lang => (lang === "nb" ? "nb-NO" : "en-GB");
const noon = iso => new Date(iso + "T12:00:00");
export const fmtDay = (iso, lang) => noon(iso).toLocaleDateString(locale(lang), { weekday: "short", day: "numeric", month: "short" });
export const fmtDayLong = (iso, lang) => noon(iso).toLocaleDateString(locale(lang), { weekday: "long", day: "numeric", month: "long", year: "numeric" });
export const fmtDate = (iso, lang) => noon(iso).toLocaleDateString(locale(lang), { day: "numeric", month: "short", year: "numeric" });
export const fmtShort = (iso, lang) => noon(iso).toLocaleDateString(locale(lang), { day: "numeric", month: "short" });
export function fmtTime(iso, lang) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(d)) return iso;
  return d.toLocaleString(locale(lang), { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
export const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
