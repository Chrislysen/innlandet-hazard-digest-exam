"use strict";
// Phone view of the hazard digest. Every fact shown comes from feed/<scenario>.json (exported by
// `python -m hazard app export`) or data/ (fetched by scripts/fetch_map_data.py). Nothing is computed from free text.

const T = {
  nb: {
    appName: "Farevarsel Innlandet", now: "nå", flood: "Flom", landslide: "Jordskred", all: "Alle",
    search: "Søk etter kommune", warnings: n => `${n} varsel${n === 1 ? "" : "er"}`,
    highest: "høyeste nivå", tap: "Trykk for detaljer",
    replay: "ARKIVERT: alle varslene er datert før i dag. Dette er ikke et gjeldende varsel.",
    pendingTitle: "Venter på godkjenning", pending: "En oppsummering er laget og sjekket, men en person har ikke godkjent den ennå. Ingenting er sendt til telefoner.",
    failed: "Ingen oppsummering ble laget for denne kjøringen. Sjekk varsom.no.",
    noNew: "Ingen nye varsler", clearTitle: "Ingen varsler", unableNotif: "Kan ikke avgjøre farevarsler. Sjekk varsom.no.",
    byDay: "Nivå per dag", map: "Kart", summary: "Oppsummering", official: "Offisiell tekst fra NVE (norsk, uendret)",
    zones: "Flomsoner (NVE, beregnet)", zone: y => `Under vann ved ${y}-årsflom`,
    zoneNote: "Flomsonene viser beregnede områder for en gitt flomstørrelse. De er ikke en prognose, og varselnivået sier ikke hvilken sone som blir rammet.",
    noZones: "NVE har ikke flomsonekart for denne kommunen.",
    offline: "Uten nett: ingen bakgrunnskart eller terreng. Kommunegrense og flomsoner er lagret lokalt.",
    gauge: "Mjøsa ved Hamar: vannstand", gaugeNote: "Til sammenligning, ikke selve varselet. Høyder i meter over havet (NN2000). Varselets dager og topp Hans er døgnmiddel. Statistiske flomnivåer fra NVE-rapport 3/2025.",
    measured: "Målt nå", peak: "Topp Hans", during: "Varselets dager", mean: "Middelflom", yr: y => `${y}-årsflom`,
    prov: "Kilde og status", source: "Datakilde", run: "Kjøring", backend: "Tekst skrevet av", approved: "Godkjent av person",
    retrieved: "Kartdata hentet", unofficial: "", withheld: "Offisiell tekst holdt tilbake",
    tapDay: "Trykk på en dag for å vise nivået på kartet.", lockHint: "Trykk på varselet",
    emergency: "Ved fare for liv: ring 110/112.", templ: "mal (ingen KI)", claude: "KI-agent (Claude), sjekket av kode",
    reviewNote: "Teksten er maskinskrevet og bare sjekket for faktaene over; en person har lest den før publisering.",
    reason: "Teknisk grunn", st_pending: "venter på godkjenning", st_unable: "kan ikke avgjøres", st_failed: "feilet",
  },
  en: {
    appName: "Innlandet hazard alerts", now: "now", flood: "Flood", landslide: "Landslide", all: "All",
    search: "Search municipality", warnings: n => `${n} warning${n === 1 ? "" : "s"}`,
    highest: "highest level", tap: "Tap for details",
    replay: "ARCHIVED: every warning is dated before today. This is not a current warning.",
    pendingTitle: "Waiting for approval", pending: "A digest has been made and checked, but a person has not approved it yet. Nothing has been sent to phones.",
    failed: "No digest was produced for this run. Check varsom.no.",
    noNew: "No new alerts", clearTitle: "No warnings", unableNotif: "Unable to determine hazard warnings. Check varsom.no.",
    byDay: "Level by day", map: "Map", summary: "Summary", official: "Official NVE text (Norwegian, unaltered)",
    zones: "Flood zones (NVE, modelled)", zone: y => `Under water in a ${y}-year flood`,
    zoneNote: "Flood zones show modelled areas for a given flood size. They are not a forecast, and the warning level does not say which zone will be reached.",
    noZones: "NVE has no flood-zone map for this municipality.",
    offline: "Offline: no base map or terrain. Municipality outline and flood zones are stored locally.",
    gauge: "Lake Mjøsa at Hamar: water level", gaugeNote: "For comparison, not the warning itself. Heights in metres above sea level (NN2000). Warning days and the Hans peak are daily means. Statistical flood levels from NVE report 3/2025.",
    measured: "Measured now", peak: "Hans peak", during: "Warning days", mean: "Mean flood", yr: y => `${y}-year flood`,
    prov: "Source and status", source: "Data source", run: "Run", backend: "Text written by", approved: "Approved by a person",
    retrieved: "Map data retrieved", withheld: "Official text withheld",
    tapDay: "Tap a day to show its level on the map.", lockHint: "Tap the alert",
    emergency: "If life is at risk: call 110/112.", templ: "template (no AI)", claude: "AI agent (Claude), checked by code",
    reviewNote: "Machine-written text, checked only for the listed facts; a person read it before publication.",
    reason: "Technical reason", st_pending: "waiting for approval", st_unable: "unable to determine", st_failed: "failed",
  },
};
const LEVEL_HEX = { 2: "#f2c94c", 3: "#f2994a", 4: "#eb5757" };
const LEVEL_LINE = { 2: "#8a6d00", 3: "#9a4a00", 4: "#a11d1d" };
const ZONE_HEX = { 20: "#08519c", 200: "#4292c6", 1000: "#9ecae1" };
const TOPO = "https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/{z}/{y}/{x}.png";
const DEM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";

const S = { lang: "nb", index: null, slug: null, feed: null, screen: "lock", notified: false, warning: null, day: null,
  filter: "all", query: "", data: {} };
let map = null;

// ---- helpers --------------------------------------------------------------------------------------------------
function h(tag, attrs, ...kids) {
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
const t = key => T[S.lang][key];
const getJSON = async url => { const r = await fetch(url, { cache: "no-store" }); if (!r.ok) throw new Error(`${url}: ${r.status}`); return r.json(); };
function fmtDay(iso) {
  const d = new Date(iso + "T12:00:00");
  return d.toLocaleDateString(S.lang === "nb" ? "nb-NO" : "en-GB", { weekday: "short", day: "numeric", month: "short" });
}
const colourWord = d => S.lang === "nb" ? d.nb : d.en;
const hazardWord = hz => t(hz);

// ---- data -----------------------------------------------------------------------------------------------------
async function boot() {
  try { S.index = await getJSON("feed/index.json"); }
  catch (e) { S.index = { scenarios: [] }; }
  for (const [k, f] of [["sources", "data/sources.json"], ["mjosa", "data/mjosa.json"]]) {
    try { S.data[k] = await getJSON(f); } catch (e) { S.data[k] = null; }
  }
  renderScenarios();
  // deep links for the demo, e.g. #s=gran-2025-10-03&w=3446-flood&lang=en  or  #s=hamar-2023&notify=1
  const q = new URLSearchParams(location.hash.slice(1));
  if (q.get("lang") in T) S.lang = q.get("lang");
  const first = S.index.scenarios.find(s => s.slug === q.get("s")) || S.index.scenarios[0];
  if (first) {
    await choose(first.slug);
    const w = S.feed.warnings && S.feed.warnings.find(x => x.id === q.get("w"));
    if (w) { S.warning = w; S.day = q.get("day") || w.days.find(d => d.level === w.max_level).date; S.screen = "detail"; }
    else if (q.get("screen") === "list") S.screen = "list";
    S.notified = q.get("notify") === "1";
    render();
  } else render();
  document.getElementById("btn-notify").onclick = () => { S.screen = "lock"; S.notified = true; render(); };
  document.getElementById("btn-lock").onclick = () => { S.screen = "lock"; S.notified = false; render(); };
  document.getElementById("btn-device").onclick = notifyDevice;
}

async function choose(slug) {
  S.slug = slug;
  S.feed = await getJSON(`feed/${slug}.json`);
  S.screen = "lock"; S.notified = false; S.warning = null; S.filter = "all"; S.query = "";
  renderScenarios(); render();
}

function renderScenarios() {
  const ol = document.getElementById("scenarios");
  ol.replaceChildren(...S.index.scenarios.map(s => h("li", null,
    h("button", { type: "button", "aria-current": String(s.slug === S.slug), onclick: () => choose(s.slug) },
      h("span", null, s.title, " ", h("span", { class: `pill ${s.status}` }, s.status)), h("small", null, s.note)))));
  if (!S.index.scenarios.length) ol.append(h("li", { class: "note" },
    "No exported runs. Run: python -m hazard app run, approve, then python -m hazard app export."));
}

// ---- notification text: built only from structured fields ---------------------------------------------------------
function notification() {
  const f = S.feed;
  if (!f) return null;
  if (f.status === "unable") return { cls: "unable", title: S.lang === "nb" ? "Kan ikke avgjøres" : "Unable to determine", body: t("unableNotif") };
  if (f.status !== "approved" || !f.warnings.length) return null;  // nothing is pushed for pending, failed or all-clear
  const top = Math.max(...f.warnings.map(w => w.max_level));
  const topW = f.warnings.filter(w => w.max_level === top);
  const d = topW[0].days.find(x => x.level === top);
  const names = [...new Set(topW.map(w => w.municipality))];
  const hz = [...new Set(f.warnings.map(w => hazardWord(w.hazard).toLowerCase()))].join(S.lang === "nb" ? " og " : " and ");
  const more = names.length > 2 ? (S.lang === "nb" ? ` og ${names.length - 2} til` : ` and ${names.length - 2} more`) : "";
  const title = `${f.replay ? (S.lang === "nb" ? "ARKIVERT · " : "ARCHIVED · ") : ""}${t("warnings")(f.warnings.length)}: ${hz}`;
  const body = `${t("highest")} ${colourWord(d)} (${top}): ${names.slice(0, 2).join(", ")}${more}. ${t("tap")}.`;
  return { cls: "", title, body: body[0].toUpperCase() + body.slice(1) };
}

async function notifyDevice() {
  const note = document.getElementById("device-note");
  note.hidden = false;
  const n = notification();
  if (!n) { note.textContent = "Nothing to notify for this scenario."; return; }
  if (!("Notification" in window) || !window.isSecureContext) {
    note.textContent = "This browser only allows real notifications on https or localhost. The on-screen notification is used instead.";
    return;
  }
  const p = await Notification.requestPermission();
  if (p !== "granted") { note.textContent = "Notification permission was not given."; return; }
  new Notification(n.title, { body: n.body });
  note.textContent = "Sent.";
}

// ---- screens --------------------------------------------------------------------------------------------------
function render() {
  if (map) { map.remove(); map = null; }
  const scr = document.getElementById("screen");
  document.documentElement.lang = S.lang;
  const view = { lock: lockScreen, list: listScreen, detail: detailScreen }[S.screen]();
  scr.replaceChildren(...[view].flat());
  if (S.screen === "detail") mountMap();
}

function langToggle() {
  return h("div", { class: "lang", role: "group", "aria-label": "Language" },
    ...["nb", "en"].map(l => h("button", { type: "button", "aria-pressed": String(S.lang === l),
      onclick: () => { S.lang = l; render(); } }, l === "nb" ? "NO" : "EN")));
}

function lockScreen() {
  const now = new Date();
  const n = S.notified ? notification() : null;
  const open = () => { S.screen = "list"; render(); };
  return h("div", { class: "lock" },
    h("div", { class: "clock" }, now.toLocaleTimeString("nb-NO", { hour: "2-digit", minute: "2-digit" })),
    h("div", { class: "date" }, now.toLocaleDateString(S.lang === "nb" ? "nb-NO" : "en-GB", { weekday: "long", day: "numeric", month: "long" })),
    n ? h("button", { class: `notif ${n.cls}`, type: "button", onclick: open },
      h("span", { class: "app" }, h("span", null, t("appName")), h("span", null, t("now"))),
      h("b", null, n.title), h("span", null, n.body)) : null,
    !n ? h("p", { class: "quiet" }, S.notified && S.feed && S.feed.status === "pending" ? t("pendingTitle") : t("noNew")) : null,
    h("button", { class: "ghost", type: "button", style: "margin:1rem auto 0;color:#fff;border-color:#fff8", onclick: open },
      S.lang === "nb" ? "Åpne appen" : "Open the app"),
    h("p", { class: "hint" }, n ? t("lockHint") : ""), h("div", { style: "display:flex;justify-content:center" }, langToggle()));
}

function bar(title, back) {
  return h("header", { class: "bar" },
    back ? h("button", { class: "back", type: "button", "aria-label": "Back", onclick: back }, "‹") : null,
    h("h2", null, title), langToggle());
}

function banners(f) {
  return [
    f.label ? h("div", { class: "banner" }, h("b", null, f.label)) : null,
    f.replay ? h("div", { class: "banner replay" }, t("replay")) : null,
  ];
}

function listScreen() {
  const f = S.feed;
  const out = [bar(t("appName"), () => { S.screen = "lock"; render(); })];
  const body = h("div", { class: "body" });
  out.push(body);
  if (!f) { body.append(h("p", null, "No data.")); return out; }
  if (f.status === "unable") {
    body.append(...banners(f).filter(Boolean),
      h("div", { class: "unable-box", role: "alert" }, h("b", null, S.lang === "nb" ? f.text_nb : f.text_en),
        h("p", { class: "small" }, S.lang === "nb" ? f.text_en : f.text_nb)),
      h("details", { class: "card small" }, h("summary", null, t("reason")), h("p", null, f.reason || "")), provenance(f));
    return out;
  }
  if (f.status === "pending" || f.status === "failed") {
    body.append(h("div", { class: "card" }, h("h3", null, f.status === "pending" ? t("pendingTitle") : "—"),
      h("p", null, f.status === "pending" ? t("pending") : t("failed"))), provenance(f));
    return out;
  }
  body.append(...banners(f).filter(Boolean));
  if (!f.warnings.length) {
    const span = (f.covered_days || []).map(fmtDay).join(", ");
    body.append(h("div", { class: "clear-box" }, h("h3", null, t("clearTitle")),
      h("p", null, S.lang === "nb" ? `Ingen flom- eller jordskredvarsler på gult nivå eller høyere i Innlandet for ${span}.`
        : `No flood or landslide warnings at yellow level or above in Innlandet for ${span}.`)), provenance(f));
    return out;
  }
  const many = f.warnings.length > 6;
  if (many) {
    body.append(h("input", { class: "search", type: "search", placeholder: t("search"), value: S.query, "aria-label": t("search"),
      oninput: e => { S.query = e.target.value; drawList(); } }));
  }
  body.append(h("div", { class: "filters", role: "group" }, ...["all", "flood", "landslide"].map(k =>
    h("button", { type: "button", "aria-pressed": String(S.filter === k), onclick: () => { S.filter = k; render(); } }, t(k)))));
  const list = h("div", { style: "display:grid;gap:.5rem" });
  body.append(list, h("p", { class: "small muted" }, t("emergency")));
  function drawList() {
    const q = S.query.trim().toLowerCase();
    const ws = f.warnings.filter(w => (S.filter === "all" || w.hazard === S.filter) && (!q || w.municipality.toLowerCase().includes(q)));
    list.replaceChildren(...ws.map(w => h("button", { class: `warn-item l${w.max_level}`, type: "button",
      onclick: () => { S.warning = w; S.day = w.days.find(d => d.level === w.max_level).date; S.screen = "detail"; render(); } },
      h("span", { class: "top" }, h("b", null, w.municipality), h("span", { class: "muted small" }, hazardWord(w.hazard))),
      dayChips(w, false))));
    if (!ws.length) list.append(h("p", { class: "muted" }, "—"));
  }
  drawList();
  return out;
}

function dayChips(w, selectable) {
  return h("div", { class: "days", role: selectable ? "group" : null, "aria-label": t("byDay") }, ...w.days.map(d => {
    const label = [h("span", null, fmtDay(d.date), " "), h("span", { class: "lv" }, `${colourWord(d)} (${d.level})`)];
    return selectable
      ? h("button", { type: "button", class: `day l${d.level}`, "aria-pressed": String(S.day === d.date),
        onclick: () => { S.day = d.date; tintMap(); document.querySelectorAll("button.day").forEach(b =>
          b.setAttribute("aria-pressed", String(b.dataset.date === d.date))); }, "data-date": d.date }, ...label)
      : h("span", { class: `day l${d.level}` }, ...label);
  }));
}

function detailScreen() {
  const f = S.feed, w = S.warning;
  const zones = (S.data.sources && S.data.sources.flood_zones.municipalities || {})[w.municipality_id];
  const mj = S.data.mjosa;
  const showGauge = mj && w.hazard === "flood" && mj.municipalities.includes(w.municipality_id);
  const body = h("div", { class: "body" },
    ...banners(f).filter(Boolean),
    h("div", { class: "card" }, h("h3", null, t("byDay")), dayChips(w, true), h("p", { class: "small muted" }, t("tapDay"))),
    h("div", { class: "map", id: "map", role: "img", "aria-label": `${t("map")}: ${w.municipality}` }),
    h("div", { class: "legend", id: "legend" }),
    w.hazard === "flood" ? h("p", { class: "small muted", style: "margin:0" }, zones ? t("zoneNote") : t("noZones")) : null,
    h("div", { class: "card summary" }, h("h3", null, t("summary")),
      h("p", { lang: S.lang }, S.lang === "nb" ? w.text_nb : w.text_en),
      S.lang === "en" ? h("p", { class: "small muted" }, w.unofficial_en) : null,
      h("p", { class: "small muted" }, t("reviewNote"))),
    showGauge ? gauge(mj) : null,
    w.withheld ? h("div", { class: "banner" }, h("b", null, f.withheld_text)) : officialText(f, w),
    provenance(f, w));
  return [bar(`${w.municipality} · ${hazardWord(w.hazard)}`, () => { S.screen = "list"; render(); }), body];
}

function officialText(f, w) {
  if (!w.official.length) return null;
  return h("details", { class: "card official" }, h("summary", null, t("official")),
    ...w.official.map(o => h("div", null, h("p", { class: "small muted" }, o.dates.map(fmtDay).join(", ")),
      h("dl", null, ...Object.entries(f.official_labels).filter(([k]) => o[k]).flatMap(([k, lbl]) =>
        [h("dt", null, lbl), h("dd", { lang: "nb" }, o[k])])))));
}

function provenance(f, w) {
  const src = S.data.sources;
  const backend = f.backend === "template" ? t("templ") : f.backend === "claude" ? t("claude") : f.backend;
  const rows = [
    [t("source"), f.label || (f.mode === "live" ? "NVE Varsom API (live)" : f.source)],
    [t("run"), f.run],
    f.backend ? [t("backend"), backend] : null,
    f.status === "approved" ? [t("approved"), f.approved_at] : ["Status", t("st_" + f.status) || f.status],
    w ? ["", w.attribution] : null,
    src ? [t("retrieved"), src.retrieved] : null,
    src ? ["", [src.flood_zones.credit, src.water_level.credit, src.basemap.credit, src.terrain.credit].join(" · ")] : null,
  ].filter(Boolean);
  return h("div", { class: "card prov" }, h("h3", null, t("prov")),
    h("dl", null, ...rows.flatMap(([k, v]) => [h("dt", null, k), h("dd", null, v || "—")])));
}

// ---- Mjøsa gauge ----------------------------------------------------------------------------------------------
function gauge(mj) {
  const NS = "http://www.w3.org/2000/svg";
  const s = (tag, a, txt) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(a)) e.setAttribute(k, v); if (txt) e.textContent = txt; return e; };
  const lv = mj.statistical_levels_nn2000, lo = 122.6, hi = 129.3, W = 370, H = 290, top = 10, bot = H - 14;
  const y = v => bot - (v - lo) / (hi - lo) * (bot - top);
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": t("gauge") });
  svg.append(s("rect", { x: 40, y: top, width: 26, height: bot - top, rx: 4, fill: "#e8edf3" }));
  const water = mj.latest.nn2000;
  svg.append(s("rect", { x: 40, y: y(water), width: 26, height: bot - y(water), rx: 4, fill: "#4292c6" }));
  for (const [k, label] of [["mean", t("mean")], ["5", t("yr")(5)], ["20", t("yr")(20)], ["50", t("yr")(50)], ["200", t("yr")(200)], ["1000", t("yr")(1000)]]) {
    const yy = y(lv[k]);
    svg.append(s("line", { x1: 34, x2: 72, y1: yy, y2: yy, stroke: "#5b6474", "stroke-width": 1 }),
      s("text", { x: 30, y: yy + 4, "text-anchor": "end", "font-size": 10, fill: "#5b6474" }, lv[k].toFixed(1)),
      s("text", { x: 78, y: yy + 4, "font-size": 11, fill: "#1b2230" }, label));
  }
  const loc = S.lang === "nb" ? "nb-NO" : "en-GB";
  const day = iso => new Date(iso + "T12:00:00").toLocaleDateString(loc, { day: "numeric", month: "short", year: "numeric" });
  const short = iso => new Date(iso + "T12:00:00").toLocaleDateString(loc, { day: "numeric", month: "short" });
  const marks = [];
  const during = (S.warning.days || []).map(d => [d.date, (mj.daily_mean_nn2000 || {})[d.date]]).filter(([, v]) => v !== undefined);
  if (during.length) {  // the lake on the warning's own days, when NVE has measurements for them
    const vs = during.map(([, v]) => v), lo = Math.min(...vs), hi = Math.max(...vs);
    marks.push({ v: hi, colour: "#5b3fa0", l1: `${t("during")}: ${lo === hi ? hi.toFixed(2) : `${lo.toFixed(2)}–${hi.toFixed(2)}`}`,
      l2: during.length > 1 ? `${short(during[0][0])} – ${day(during[during.length - 1][0])}` : day(during[0][0]),
      band: [lo, hi] });
  }
  marks.push({ v: mj.hans_2023_peak.nn2000, colour: "#8f1c1c", l1: `${t("peak")}: ${mj.hans_2023_peak.nn2000.toFixed(2)}`,
    l2: day(mj.hans_2023_peak.date) });
  marks.push({ v: water, colour: "#08519c", l1: `${t("measured")}: ${water.toFixed(2)}`,
    l2: new Date(mj.latest.time).toLocaleString(loc, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) });
  // arrows sit at the true height; labels are pushed apart so they never overlap
  const placed = marks.map(m => ({ ...m, y: y(m.v), ly: y(m.v) })).sort((a, b) => a.y - b.y);
  for (let k = 1; k < placed.length; k++) placed[k].ly = Math.max(placed[k].ly, placed[k - 1].ly + 30);
  for (const m of placed) {
    if (m.band) svg.append(s("rect", { x: 40, y: y(m.band[1]), width: 26, height: Math.max(3, y(m.band[0]) - y(m.band[1])), rx: 3,
      fill: m.colour, opacity: 0.55 }));
    svg.append(s("line", { x1: 66, x2: 176, y1: m.y, y2: m.y, stroke: m.colour, "stroke-width": 1.5, "stroke-dasharray": "3 2" }),
      s("path", { d: `M176 ${m.y} l9 -5 v10 z`, fill: m.colour }),
      s("path", { d: `M185 ${m.y} L189 ${m.ly}`, stroke: m.colour, fill: "none" }),
      s("text", { x: 191, y: m.ly - 2, "font-size": 11, "font-weight": 600, fill: m.colour }, m.l1),
      s("text", { x: 191, y: m.ly + 11, "font-size": 10, fill: m.colour }, m.l2));
  }
  return h("div", { class: "card gauge" }, h("h3", null, t("gauge")), svg, h("p", { class: "small muted" }, t("gaugeNote")),
    h("p", { class: "small muted" }, mj.conversion));
}

// ---- map ------------------------------------------------------------------------------------------------------
async function mountMap() {
  const w = S.warning, el = document.getElementById("map");
  if (!el || !window.maplibregl) return;
  if (!S.data.munis) {
    try { S.data.munis = await getJSON("data/municipalities.geojson"); } catch (e) { S.data.munis = { features: [] }; }
  }
  const muni = S.data.munis.features.find(f => f.properties.id === w.municipality_id);
  const zonesKnown = (S.data.sources && S.data.sources.flood_zones.municipalities || {})[w.municipality_id];
  let zones = null;
  if (w.hazard === "flood" && zonesKnown) {
    try { zones = await getJSON(`data/floodzones/${w.municipality_id}.geojson`); } catch (e) { zones = null; }
  }
  if (S.warning !== w || !document.getElementById("map")) return;  // user navigated away while loading
  const online = navigator.onLine;
  const sources = {}, layers = [{ id: "bg", type: "background", paint: { "background-color": "#e4e8de" } }];
  if (online) {
    sources.topo = { type: "raster", tiles: [TOPO], tileSize: 256, maxzoom: 18, attribution: "© Kartverket" };
    sources.dem = { type: "raster-dem", tiles: [DEM], tileSize: 256, maxzoom: 14, encoding: "terrarium",
      attribution: "Terrain: Tilezen Joerd / AWS Open Data" };
    layers.push({ id: "topo", type: "raster", source: "topo" },
      { id: "shade", type: "hillshade", source: "dem", paint: { "hillshade-exaggeration": 0.35 } });
  }
  // everything goes into the initial style, so the outline and zones draw without waiting for terrain tiles
  if (online) sources.dem2 = { ...sources.dem };  // separate source for hillshade (MapLibre advice)
  if (online) layers[layers.length - 1].source = "dem2";
  if (zones) {
    sources.zones = { type: "geojson", data: zones, attribution: "Flomsoner: Kilde: NVE" };
    for (const y of [1000, 200, 20]) {
      layers.push({ id: `z${y}`, type: "fill", source: "zones", filter: ["==", ["get", "return_period"], y],
        paint: { "fill-color": ZONE_HEX[y], "fill-opacity": y === 20 ? 0.75 : 0.55 } });
    }
  }
  const d0 = w.days.find(x => x.date === S.day) || w.days[0];
  if (muni) {
    sources.muni = { type: "geojson", data: muni, attribution: "Kommunegrense: © Kartverket" };
    layers.push({ id: "muni-fill", type: "fill", source: "muni", paint: { "fill-color": LEVEL_HEX[d0.level], "fill-opacity": 0.22 } },
      { id: "muni-line", type: "line", source: "muni", paint: { "line-color": LEVEL_LINE[d0.level], "line-width": 3 } });
  }
  const bbox = muni ? muni.properties.bbox : [9, 60, 12.5, 62.5];
  const style = { version: 8, sources, layers };
  if (online) style.terrain = { source: "dem", exaggeration: 1.6 };
  map = new maplibregl.Map({ container: el, style, bounds: [[bbox[0], bbox[1]], [bbox[2], bbox[3]]],
    fitBoundsOptions: { padding: 20 }, attributionControl: false, maxPitch: 75 });
  map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
  // frame the whole municipality seen from above, then tilt around its centre so nothing slides out of view
  const cam = map.cameraForBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 12 });
  if (cam) map.jumpTo({ center: cam.center, zoom: cam.zoom - (online ? 0.1 : 0), pitch: online ? 45 : 0, bearing: -10 });
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
  map.once("idle", () => {
    const ab = el.querySelector(".maplibregl-ctrl-attrib");
    if (ab) ab.classList.remove("maplibregl-compact-show");  // start collapsed; the (i) button opens it
  });
  const legend = document.getElementById("legend");
  legend.replaceChildren(h("span", null, h("span", { class: "sw", id: "legend-sw", style: `background:${LEVEL_HEX[d0.level]};border:2px solid ${LEVEL_LINE[d0.level]}` }),
    " ", w.municipality));
  if (zones) {
    legend.append(h("b", null, t("zones")));
    for (const y of [20, 200, 1000]) {
      const box = h("input", { type: "checkbox", checked: true, onchange: e => map && map.getLayer(`z${y}`) &&
        map.setLayoutProperty(`z${y}`, "visibility", e.target.checked ? "visible" : "none") });
      legend.append(h("label", null, box, h("span", { class: "sw", style: `background:${ZONE_HEX[y]}` }), t("zone")(y)));
    }
  }
  if (!online) el.append(h("div", { class: "offline" }, t("offline")));
}

function tintMap() {
  if (!map || !map.getLayer("muni-fill")) return;
  const d = S.warning.days.find(x => x.date === S.day);
  if (!d) return;  // the colour on the map is always the warning's own level for the chosen day
  map.setPaintProperty("muni-fill", "fill-color", LEVEL_HEX[d.level]);
  map.setPaintProperty("muni-fill", "fill-opacity", 0.22);
  map.setPaintProperty("muni-line", "line-color", LEVEL_LINE[d.level]);
  const sw = document.getElementById("legend-sw");
  if (sw) sw.style.cssText = `background:${LEVEL_HEX[d.level]};border:2px solid ${LEVEL_LINE[d.level]}`;
}

boot();
