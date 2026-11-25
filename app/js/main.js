// Geographic briefing of the hazard digest. Every warning fact comes from the exported feed (feed/…, written by
// `python -m hazard app export`) or app/data (scripts/fetch_map_data.py). Nothing is computed from free text.
// URL hash flags (all optional, combined with &): s=<scenario> w=<warning id> day=<yyyy-mm-dd> lang=nb|en notify=1 (open the
// phone-notification demo) nomap=1 (test the no-WebGL path) frame=1 (the app runs inside an iframe that already is the phone
// frame: the notification demo fills the iframe instead of drawing its own bezel, and no safe-area padding is added).
// stand=<lat>,<lon> | hamar | hamar-centre | lillehammer | gran | lom | 1 opens the "Stand here" mode (position stays in the browser;
// the address only ever holds a preset key or what the link already had).
import { T } from "./i18n.js";
import { h, getJSON, HttpError, fmtDay, fmtDayLong, fmtTime, fmtShort, fmtDate, prefersReducedMotion, LEVEL_HEX, LEVEL_LINE, SLIDE_HEX, ZONE_HEX, ZONE_PERIODS } from "./util.js";
import { loadIndex, scenarioLoader } from "./feed.js";
import { createMapView } from "./mapview.js";
import { gauge } from "./gauge.js";
import { createStand } from "./standui.js";
import { parseStand } from "./standpoint.js";
import { loadSlides, slidesInMunicipality } from "./landslide.js";
import { loadPlaces } from "./places.js";
import { STORE_KEY } from "./myplaces.js";
import { parseAlerts } from "./weather.js";
import { registerWorker, notifyVia } from "./install.js";

const S = {
  lang: "nb", feedInfo: null, bootError: null, slug: null, feed: null, loading: null, loadError: null,
  warningId: null, day: null, filter: "all", listDay: "all", query: "", expanded: false, listOpen: false,
  sources: null, mjosa: null, zonesIndex: undefined, zoneCache: {}, zoneOff: new Set(), zoneClimate: false, zoneSetFor: null, mapIssues: new Set(),
  ev: null, offOpen: false, frame: false,
  slide: { akt: false, events: false }, slides: undefined, slideFor: null,  // landslide layers; slides: undefined = not loaded, null = unreadable
};
const $ = id => document.getElementById(id);
const t = key => T[S.lang][key];
const hz = k => t(k);
const colour = d => (S.lang === "nb" ? d.nb : d.en);
const stitle = s => (S.lang === "nb" && s.title_nb) || s.title;
const snote = s => (S.lang === "nb" && s.note_nb) || s.note;
const isPhone = () => window.matchMedia("(max-width: 759px)").matches;
let load = null, view = null, zoneReq = 0, stand = null;

// ---- derived state --------------------------------------------------------------------------------------------
// Facts may be shown from an approved digest and from the situation "today, straight from NVE" (status "live": NVE's levels,
// days and own text read by code just now, with no summary, because no person has read one).
const LIVE = "live", LIVE_EVERY_MS = 600000;
const factsShown = f => !!f && (f.status === "approved" || f.status === LIVE);
const warnings = () => (factsShown(S.feed) && S.feed.warnings) || [];
const selected = () => warnings().find(w => w.id === S.warningId) || null;
const maxDay = w => w.days.find(d => d.level === w.max_level).date;
const levelOn = (w, day) => (w.days.find(d => d.date === day) || {}).level || 0;
function feedKind(f) {
  if (!f) return null;
  if (/SYNTHETIC/i.test(f.label || "")) return "synthetic";
  if (f.replay) return "archived";
  return null;
}
function filtered() {
  const q = S.query.trim().toLowerCase();
  return warnings().filter(w => (S.filter === "all" || w.hazard === S.filter)
    && (S.listDay === "all" || levelOn(w, S.listDay) >= 2)
    && (!q || w.municipality.toLowerCase().includes(q)));
}
function feedDays() {
  const f = S.feed;
  const ds = new Set(f && f.covered_days || []);
  for (const w of warnings()) for (const d of w.days) ds.add(d.date);
  return [...ds].sort();
}
function announce(msg) { const el = $("live"); el.textContent = ""; setTimeout(() => { el.textContent = msg; }, 30); }

// ---- boot -----------------------------------------------------------------------------------------------------
async function boot() {
  const q = new URLSearchParams(location.hash.slice(1));
  if (q.get("lang") in T) S.lang = q.get("lang");
  S.frame = q.get("frame") === "1";
  S.home = q.get("home") === "list" ? "list" : null;
  document.documentElement.classList.toggle("frame", S.frame);
  view =createMapView($("map-host"), kind => { S.mapIssues.add(kind); renderMapOverlay(); if (kind === "mapFailed") document.body.classList.add("no-map"); });
  stand = createStand({ view, t, lang: () => S.lang, feed: () => S.feed, zonesIndex: () => S.zonesIndex, mjosa: () => S.mjosa,
    loadZones, loadClimateZones, levelChip, dayFactText, fmtDay: (d, l) => fmtDay(d, l), fmtDayLong: (d, l) => fmtDayLong(d, l), hz,
    announce, changed: () => { updateHash(); renderTabs(); }, notify: showStandNotice,
    // saved places stay in this browser; a browser that refuses storage gets a list that lasts until the page is closed
    weather: loadWeather,
    can: name => !!S.lookups && S.lookups.has(name),  // what this site's own server can look up (nothing on plain file hosting)
    riverStations: () => getJSON("data/river_stations.json"),
    avalanche: async (x, y) => {
      const stopper = new AbortController(), timer = setTimeout(() => stopper.abort(), 25000);
      try { return await getJSON(`api/avalanche?x=${x}&y=${y}`, stopper.signal); } finally { clearTimeout(timer); }
    },
    riverFlow: async id => {
      const stopper = new AbortController(), timer = setTimeout(() => stopper.abort(), 25000);
      try { return await getJSON(`api/river?id=${encodeURIComponent(id)}`, stopper.signal); } finally { clearTimeout(timer); }
    },
    // a link that opens the app on this spot. The position and the name are in the part of the address after #, which a
    // browser never sends to a server; whoever gets the link sees both.
    share: async p => {
      const q = new URLSearchParams({ stand: `${p.lat.toFixed(5)},${p.lon.toFixed(5)}` });
      if (p.name) q.set("name", p.name);
      const url = `${location.origin}${location.pathname}#${q.toString()}`;
      try { if (navigator.share) { await navigator.share({ title: p.name || t("appName"), text: t("shareText")(p.name || ""), url }); return "shared"; } }
      catch (e) { if (e && e.name === "AbortError") return "cancelled"; }
      try { await navigator.clipboard.writeText(url); return "copied"; } catch (e) { return url; }
    },
    // NVE's modelled snow depth for one square kilometre, asked through this site's own server (NVE's service cannot be read
    // by a page directly). Only asked when the person has turned snow depth on; the choice is kept in this browser.
    snow: async (x, y) => {
      const stopper = new AbortController(), timer = setTimeout(() => stopper.abort(), 25000);
      try { return await getJSON(`api/snow?x=${x}&y=${y}`, stopper.signal); } finally { clearTimeout(timer); }
    },
    snowChoice: { read: () => { try { return localStorage.getItem("farevarsel.snow.v1") === "1"; } catch (e) { return false; } },
      write: on => { try { if (on) localStorage.setItem("farevarsel.snow.v1", "1"); else localStorage.removeItem("farevarsel.snow.v1"); } catch (e) { /* kept for this visit only */ } } },
    placeStore: { read: () => { try { return localStorage.getItem(STORE_KEY); } catch (e) { return null; } },
      write: text => { try { localStorage.setItem(STORE_KEY, text); return true; } catch (e) { return false; } } },
    alertState: () => (!("Notification" in window) || !window.isSecureContext ? "none" : Notification.permission),
    askAlerts: async () => { try { return await Notification.requestPermission(); } catch (e) { return "denied"; } },
    // a system notification where the person has allowed it (through the installed worker where there is one, which is what
    // phone browsers ask for); the same news is always on the screen as well
    sendAlert: n => { notifyVia({ title: n.title, body: n.body }); },
    slide: () => S.slide, setSlide: (k, v) => { S.slide[k] = v; applyLandslide(); }, slides: ensureSlides,
    places: () => loadPlaces(getJSON), openWarning: id => { stand.close(); selectWarning(id, { focusDetails: true }); },
    scenario: () => { const sc = ((S.feedInfo && S.feedInfo.index.scenarios) || []).find(x => x.slug === S.slug); return { title: sc ? stitle(sc) : "", kind: feedKind(S.feed), slug: S.slug || "" }; },
    openScenarios: () => { renderDrawer(); $("drawer").showModal(); }, demo: (id, name) => openDemo(true, id, name),
    hasSynthetic: () => !!syntheticScenario(), synthetic: async () => { const sc = syntheticScenario(); if (!sc) return false; await choose(sc.slug); return S.slug === sc.slug; },
    onExit: () => { S.home = "list"; view.framedId = null; syncMap(true); render(); updateHash(); } });
  if (q.get("debug") === "1") window.__farevarsel = { view, stand, state: S };  // for inspecting the page from the console
  setInterval(() => { refreshLive(); if (!document.hidden && stand) stand.tick(); }, LIVE_EVERY_MS);
  registerWorker();  // makes the app installable and lets it open without a network; warnings are never read from a store
  bindStatic();
  const side = [["sources", "data/sources.json"], ["mjosa", "data/mjosa.json"]].map(async ([k, f]) => {
    try { S[k] = await getJSON(f); } catch (e) { S[k] = null; }
  });
  const zi = (async () => {
    try { S.zonesIndex = await getJSON("data/floodzones/index.json"); }
    catch (e) { S.zonesIndex = e instanceof HttpError && e.status === 404 ? null : { error: String(e) }; }
  })();
  await startFeed();
  await Promise.all([...side, zi]);
  const scen = (S.feedInfo && S.feedInfo.index.scenarios) || [];
  const first = scen.find(s => s.slug === q.get("s")) || scen[0];
  if (!first) { render(); view.frame(null, false); openStandFromHash(q); return; }
  await choose(first.slug, { warning: q.get("w"), day: q.get("day") });
  await syncing;
  openStandFromHash(q);
  // The front door is the question "where are you?". A link to one warning, the stage's phone frame, the notification demo,
  // home=list and a browser without the map open on the list of warnings, as before.
  if (!q.get("stand") && !q.get("w") && !S.frame && q.get("notify") !== "1" && q.get("selftest") !== "1" && S.home !== "list" && view.ok) stand.open({ blank: true });
  if (q.get("notify") === "1") openDemo(true);
  // the scripted check of the map (scripts/check_map.py); the module is not loaded otherwise
  if (q.get("selftest") === "1") import("./selftest.js").then(m => m.run({ view, stand, state: S })).catch(e => { document.body.setAttribute("data-selftest", "fail"); console.error(e); });
}

// the synthetic test situation with a warning in it ("mixed": a level that changes from day to day), if the feed has one
const syntheticScenario = () => ((S.feedInfo && S.feedInfo.index.scenarios) || []).find(s => s.slug === "mixed" && s.status === "approved") || null;

function openStandFromHash(q) {
  const spec = parseStand(q.get("stand"));
  if (!spec) return;
  if (q.get("day")) stand.setDay(q.get("day"));
  if (q.get("flood")) stand.setFlood(q.get("flood"));
  if (q.get("climate")) stand.setClimate(q.get("climate"));
  stand.open({ ...spec, raw: q.get("stand"), label: q.get("name") || null, tab: q.get("tab") });
}

// The Meteorological Institute's danger warnings for the county, read straight from MET. The request names the county and
// nothing about the person or their places. An answer is kept for ten minutes; a failure is not kept, so the next look asks
// again. In the synthetic situation the labelled example file takes MET's place.
const MET_ALERTS = "https://api.met.no/weatherapi/metalerts/2.0/current.json?county=34";
const metCache = { key: "", at: 0, value: null, pending: null };
function loadWeather() {
  const example = feedKind(S.feed) === "synthetic", key = `${example ? "example" : "live"}:${S.lang}`, now = Date.now();
  if (metCache.key === key && metCache.value && now - metCache.at < 600000) return Promise.resolve(metCache.value);
  if (metCache.key === key && metCache.pending) return metCache.pending;
  const ask = (async () => {
    const stopper = new AbortController(), timer = setTimeout(() => stopper.abort(), 8000);
    try {
      const doc = example ? await getJSON("data/weather_example.json", stopper.signal) : await getJSON(`${MET_ALERTS}${S.lang === "en" ? "&lang=en" : ""}`, stopper.signal);
      const r = parseAlerts(doc, example ? { baseMs: now } : undefined);
      return r.ok ? { kind: example ? "example" : "live", alerts: r.alerts, at: now } : { kind: "unable" };
    } catch (e) { return { kind: "unable" }; }
    finally { clearTimeout(timer); }
  })();
  metCache.key = key; metCache.value = null; metCache.pending = ask;
  ask.then(v => { if (metCache.pending === ask) { metCache.pending = null; metCache.value = v.kind === "unable" ? null : v; metCache.at = now; } });
  return ask;
}

function showStandNotice(msg) {
  const el = $("st-notice");
  el.textContent = msg; el.hidden = false;
  clearTimeout(showStandNotice.timer);
  showStandNotice.timer = setTimeout(() => { el.hidden = true; }, 9000);
}

// NVE's zones calculated with a climate surcharge: a separate file per municipality, read only by "Stand here"
async function loadClimateZones(id) {
  const key = `c:${id}`, c = S.zoneCache[key];
  if (c) { if (c.error) throw new Error(c.error); return c.geo; }
  try { const geo = await getJSON(`data/floodzones/climate/${id}.geojson`); S.zoneCache[key] = { geo }; return geo; }
  catch (e) { S.zoneCache[key] = { error: String(e) }; throw e; }
}

async function loadZones(id) {
  const c = S.zoneCache[id];
  if (c) { if (c.error) throw new Error(c.error); return c.geo; }
  try { const geo = await getJSON(`data/floodzones/${id}.geojson`); S.zoneCache[id] = { geo }; return geo; }
  catch (e) { S.zoneCache[id] = { error: String(e) }; throw e; }
}

async function startFeed() {
  try {
    S.feedInfo = await loadIndex();
    S.bootError = null;
  } catch (e) {
    S.feedInfo = null; S.bootError = String(e.message || e);
  }
  // What this site's own server can look up (none on plain file hosting). Today's warnings then join the situations, first.
  try { S.lookups = new Set((await getJSON("api/ping")).lookups || []); } catch (e) { S.lookups = new Set(); }
  if (S.lookups.has(LIVE)) {
    if (!S.feedInfo) { S.feedInfo = { generation: null, exported: null, base: "feed/", index: { scenarios: [] } }; S.bootError = null; }
    S.feedInfo.index.scenarios.unshift({ slug: LIVE, status: LIVE, title: "Today, straight from NVE", title_nb: "I dag, direkte fra NVE",
      note: "The warnings NVE has out now: levels, days and NVE's own text. No summary, because no person has read one.",
      note_nb: "Varslene NVE har ute nå: nivå, dager og NVEs egen tekst. Ingen oppsummering, fordi ingen person har lest en." });
  }
  if (S.feedInfo) load = scenarioLoader(S.feedInfo.base, { [LIVE]: "api/live" });
}

// While today's warnings are on the screen they are read again every ten minutes, without disturbing what the person has
// open; a change then reaches the saved places as news.
function refreshLive() {
  if (S.slug !== LIVE || document.hidden || S.loading) return;
  load(LIVE, (s, feed) => {
    if (S.slug !== LIVE) return;
    S.feed = feed;
    if (S.warningId && !warnings().some(w => w.id === S.warningId)) { S.warningId = null; S.day = null; }
    render(); syncMap(false);
  }, () => {});
}

async function choose(slug, want = {}) {
  const sc = S.feedInfo.index.scenarios.find(s => s.slug === slug);
  S.loading = sc ? stitle(sc) : slug; S.loadError = null;
  renderNotice(); renderDrawer(); announce(t("loading")(S.loading));
  await load(slug, (s, feed) => {  // committed together, and only if this is still the latest request
    Object.assign(S, { slug: s, feed, loading: null, loadError: null, warningId: null, day: null, filter: "all",
      listDay: "all", query: "", expanded: false, listOpen: false, ev: null, offOpen: false });
    $("q").value = "";
    const w = want.warning && warnings().find(x => x.id === want.warning);
    if (w) { S.warningId = w.id; S.day = w.days.some(d => d.date === want.day) ? want.day : maxDay(w); }
    render();
    syncMap(false);
    announce(`${t("scenario")}: ${sc ? stitle(sc) : s}`);
  }, (s, e) => {
    S.loading = null; S.loadError = { slug: s, title: sc ? stitle(sc) : s, msg: String(e.message || e) };
    renderNotice(); renderDrawer(); announce(t("loadFailed")(S.loadError.title));
  });
}

function selectWarning(id, opts = {}) {
  const w = warnings().find(x => x.id === id);
  if (!w) return;
  S.warningId = id; S.expanded = false; S.listOpen = false; S.ev = null; S.offOpen = false;
  S.day = S.listDay !== "all" && w.days.some(d => d.date === S.listDay) ? S.listDay : maxDay(w);
  render();
  syncMap(true);
  announce(`${t("selected")(w.municipality, hz(w.hazard))}. ${dayFactText(w, S.day)}`);
  if (isPhone() || opts.focusDetails) $("det-h") && $("det-h").focus();
}

function deselect() {
  const id = S.warningId;
  if (!id) return;
  S.warningId = null; S.day = null; S.expanded = false; S.ev = null; S.offOpen = false;
  render();
  syncMap(true);
  announce(t("overview"));
  const btn = document.querySelector(`[data-key="w:${CSS.escape(id)}"]`);
  if (btn) btn.focus();
}

function setDay(day) {
  S.day = day;
  render();
  syncMap(false);
  const w = selected();
  if (w) announce(dayFactText(w, day));
}

const dayFactText = (w, day) => {
  const d = w.days.find(x => x.date === day);
  return d ? t("dayFact")(fmtDayLong(day, S.lang), hz(w.hazard), colour(d), d.level) : t("noDayFact")(fmtDayLong(day, S.lang));
};

// ---- static bindings ------------------------------------------------------------------------------------------
function bindStatic() {
  $("q").addEventListener("input", e => { S.query = e.target.value; renderList(); syncMap(false); updateHash(); });
  $("btn-drawer").addEventListener("click", () => { renderDrawer(); $("drawer").showModal(); });
  $("btn-list").addEventListener("click", () => { S.listOpen = !S.listOpen; renderShell(); if (S.listOpen) $("q").focus(); });
  $("btn-2d").addEventListener("click", () => { view.setMode("2d"); renderMapOverlay(); });
  $("btn-3d").addEventListener("click", () => { view.setMode("3d"); renderMapOverlay(); });
  $("btn-reset").addEventListener("click", () => view.frame(S.warningId ? selected().municipality_id : null, true));
  // the three tabs: the county's warnings, one place, the saved places. Each opens at its start.
  $("tab-list").addEventListener("click", () => { if (stand.active) { stand.close(); return; } if (S.warningId) deselect(); });
  $("tab-place").addEventListener("click", () => stand.home("place"));
  $("tab-mine").addEventListener("click", () => stand.home("mine"));
  $("btn-settings").addEventListener("click", () => { renderSettings(); $("settings").showModal(); });
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape" || e.defaultPrevented) return;
    if ($("drawer").open || $("demo").open || $("settings").open) return;  // dialogs close themselves
    if (stand.active) { stand.close(); return; }
    if (S.listOpen) { S.listOpen = false; renderShell(); return; }
    if (S.warningId) deselect();
  });
  window.matchMedia("(max-width: 759px)").addEventListener("change", () => render());
  new ResizeObserver(syncSheetVar).observe($("details"));
}

const peekInset = () => (!isPhone() || !selected() ? 0 : Math.min($("details").offsetHeight, Math.round($("shell").clientHeight * 0.52)));
function syncSheetVar() {  // map overlays on the phone sit above the bottom sheet; with little map left (big text) they are dropped
  const sh = $("shell"), sheet = isPhone() && selected() ? $("details").offsetHeight : 0;
  sh.style.setProperty("--sheet-h", `${sheet}px`);
  sh.classList.toggle("tight", isPhone() && sh.clientHeight - Math.min(sheet, sh.clientHeight * 0.52) < 240);
}

// ---- rendering ------------------------------------------------------------------------------------------------
function render() {
  const key = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.key;
  document.documentElement.lang = S.lang;
  document.title = `${t("appName")} — ${S.lang === "nb" ? "geografisk oversikt" : "geographic briefing"}`;
  renderTop(); renderNotice(); renderBanner(); renderList(); renderDetails(); renderMapOverlay(); renderDrawer(); renderShell();
  if (stand && stand.active) stand.refresh();
  if (key) {
    const el = document.querySelector(`[data-key="${CSS.escape(key)}"]`);
    if (el) el.focus({ preventScroll: true });
  }
  updateHash();
}

function renderShell() {
  const sh = $("shell");
  sh.classList.toggle("has-sel", !!selected());
  sh.classList.toggle("list-open", S.listOpen);
  sh.classList.toggle("expanded", S.expanded);
  $("btn-list").hidden = !selected();
  $("btn-list").setAttribute("aria-expanded", String(S.listOpen));
  $("btn-list").textContent = `☰ ${t("list")}`;
  syncSheetVar();
}

function updateHash() {
  const q = new URLSearchParams();
  if (S.slug) q.set("s", S.slug);
  if (S.warningId) { q.set("w", S.warningId); if (S.day) q.set("day", S.day); }
  q.set("lang", S.lang);
  if ($("demo").open) q.set("notify", "1");
  if (S.frame) q.set("frame", "1");
  if (S.home === "list" && !(stand && stand.active)) q.set("home", "list");
  const sv = stand && stand.hashParam();
  if (sv) { q.set("stand", sv); q.set("tab", stand.tab()); if (stand.day()) q.set("day", stand.day()); if (stand.flood()) q.set("flood", stand.flood()); if (stand.climate()) q.set("climate", "1"); }
  history.replaceState(null, "", "#" + q.toString().replace(/%2C/gi, ","));
}

function langToggle(variant) {
  return h("div", { class: `lang${variant ? ` ${variant}` : ""}`, role: "group", "aria-label": t("language") },
    ...["nb", "en"].map(l => h("button", { type: "button", "data-key": `lang:${l}`, lang: l, "aria-pressed": String(S.lang === l),
      "aria-label": l === "nb" ? "Norsk" : "English", onclick: () => { S.lang = l; S.ev = null; render(); if ($("settings").open) renderSettings(`lang:${l}`); } },
    l === "nb" ? "Norsk" : "English")));
}

// The tabs in the top bar say where the person is: the county's warnings, one place, or the saved places.
function renderTabs() {
  const cur = stand && stand.active ? stand.tab() : "list";
  $("tabs").setAttribute("aria-label", t("tabsLabel"));
  for (const [k, id, label] of [["list", "tab-list", "tabList"], ["place", "tab-place", "tabPlace"], ["mine", "tab-mine", "tabMine"]]) {
    const b = $(id);
    b.textContent = t(label);
    if (cur === k) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  }
}

function stateBadge(f) {
  if (!f) return null;
  const st = f.status === "approved" ? (f.outcome === "all_clear" ? "clear" : "approved") : f.status;
  const label = { approved: t("st_approved"), clear: t("st_approved"), pending: t("st_pending"), unable: t("st_unable"),
    failed: t("st_failed"), live: t("st_live") }[st] || f.status;
  return h("span", { class: `badge ${st}` }, label);
}

function renderTop() {
  $("app-name").textContent = t("appName");
  const sc = S.feedInfo && S.feedInfo.index.scenarios.find(s => s.slug === S.slug);
  // the situation on the screen is the button that changes it
  const title = sc ? stitle(sc) : "";
  $("btn-drawer").replaceChildren(h("span", { class: "vk" }, t("showingLabel")), h("span", { id: "scenario-title", class: "vt" }, title),
    ...[stateBadge(S.feed)].filter(Boolean), h("span", { class: "chev", "aria-hidden": "true" }, "▾"));
  $("btn-drawer").setAttribute("aria-label", `${t("scenButton")}. ${t("showingLabel")}: ${title}`);
  $("btn-settings").setAttribute("aria-label", t("settings"));
  $("btn-settings").title = t("settings");
  renderTabs();
  $("q").placeholder = t("search");
  $("q").setAttribute("aria-label", t("search"));
  $("list-h").textContent = t("list");
  $("map-panel").setAttribute("aria-label", t("map"));
  $("skip").textContent = S.lang === "nb" ? "Hopp til detaljer" : "Skip to details";
}

function renderNotice() {
  const el = $("notice");
  if (S.loading) {
    el.hidden = false; el.className = "notice loading";
    el.replaceChildren(h("span", { class: "spinner", "aria-hidden": "true" }), t("loading")(S.loading));
  } else if (S.loadError) {
    el.hidden = false; el.className = "notice error";
    el.replaceChildren(h("span", null, t("loadFailed")(S.loadError.title)),
      h("button", { type: "button", class: "small-btn", onclick: () => choose(S.loadError.slug) }, t("retry")));
  } else if (S.bootError) {
    el.hidden = false; el.className = "notice error";
    el.replaceChildren(h("span", null, `${t("feedError")} (${S.bootError})`),
      h("button", { type: "button", class: "small-btn", onclick: async () => { await startFeed(); const s = S.feedInfo && S.feedInfo.index.scenarios[0]; if (s) choose(s.slug); else render(); } }, t("retry")));
  } else { el.hidden = true; el.replaceChildren(); }
}

function renderBanner() {
  const f = S.feed, el = $("banner");
  const kind = feedKind(f);
  if (f && f.status === LIVE) {  // today's warnings: say where they come from, when, and what is not there
    el.hidden = false; el.className = "banner live";
    el.replaceChildren(h("b", null, t("liveBanner")), h("span", null, " ", t("liveText")(f.fetched ? fmtTime(f.fetched, S.lang) : "—")));
    return;
  }
  if (!f || (!kind && !f.label)) { el.hidden = true; el.replaceChildren(); return; }
  el.hidden = false;
  el.className = `banner ${kind || "info"}`;
  const wd = [...new Set(warnings().flatMap(w => w.days.map(d => d.date)))].sort();
  const days = wd.length ? wd : (f.covered_days || []);
  const span = days.length ? ` · ${days.length > 1 ? `${fmtShort(days[0], S.lang)}–` : ""}${fmtDate(days[days.length - 1], S.lang)}` : "";
  el.replaceChildren(...[
    kind ? h("b", null, (kind === "synthetic" ? t("synthetic") : t("archived")) + (kind === "archived" ? span : "")) : null,
    kind ? h("span", null, " ", kind === "synthetic" ? t("syntheticText") : t("archivedText")) : null,
    f.label ? h("details", null, h("summary", null, kind ? t("moreAbout") : t("sourceNote")), h("p", { lang: "en" }, f.label)) : null,
  ].filter(Boolean));
}

function statusBox(f) {
  if (!S.feedInfo) return h("div", { class: "card" }, h("p", null, t("feedError")));
  if (!f) return h("div", { class: "card" }, h("p", null, S.feedInfo.index.scenarios.length ? "…" : t("noFeed")));
  if (f.status === "unable") {
    return h("div", { class: "unable-box", role: "status" },
      h("h3", null, t("unableTitle")),
      h("p", { lang: "nb" }, h("b", null, f.text_nb)), h("p", { lang: "en" }, f.text_en),
      h("details", { class: "small" }, h("summary", null, t("reason")), h("p", null, h("code", null, f.reason || "—"))));
  }
  if (f.status === "pending") return h("div", { class: "card status pending" }, h("h3", null, t("pendingTitle")), h("p", null, t("pending")));
  if (!factsShown(f) || (!f.warnings.length && f.outcome !== "all_clear")) {
    return h("div", { class: "card status failed" }, h("h3", null, t("failedTitle")), h("p", null, t("failed")));
  }
  if (!f.warnings.length) {
    const span = (f.covered_days || []).map(d => fmtDay(d, S.lang)).join(", ").replace(/\.$/, "");
    return h("div", { class: "clear-box" }, h("h3", null, t("clearTitle")), h("p", null, t("clearText")(span || "—")));
  }
  return null;
}

function levelChip(d, extra = {}) {
  return h(extra.button ? "button" : "span", {
    class: `day l${d.level}`, type: extra.button ? "button" : null, "data-key": extra.key, "aria-pressed": extra.pressed,
    onclick: extra.onclick },
  h("span", { class: "dname" }, extra.compact ? fmtShort(d.date, S.lang) : fmtDay(d.date, S.lang)), " ",
  h("span", { class: "lv" }, `${colour(d)} (${d.level})`));
}

function renderList() {
  const f = S.feed;
  const box = statusBox(f);
  const head = $("list-controls");
  $("list-items").replaceChildren();
  if (box) {
    head.hidden = true;
    $("list-items").append(box);
    return;
  }
  head.hidden = false;
  $("filters").replaceChildren(...["all", "flood", "landslide"].map(k => h("button", { type: "button", "data-key": `f:${k}`,
    "aria-pressed": String(S.filter === k), onclick: () => { S.filter = k; render(); syncMap(false); } }, t(k))));
  $("filters").setAttribute("aria-label", S.lang === "nb" ? "Faretype" : "Hazard");
  $("list-days").setAttribute("aria-label", S.lang === "nb" ? "Dag" : "Day");
  $("list-days").replaceChildren(...["all", ...feedDays().filter(day => warnings().some(x => levelOn(x, day) >= 2))].map(d => h("button", { type: "button", "data-key": `ld:${d}`,
    "aria-pressed": String(S.listDay === d), onclick: () => { S.listDay = d; render(); syncMap(false); } },
    d === "all" ? t("allDays") : fmtDay(d, S.lang))));
  $("q-clear").hidden = !S.query;
  $("q-clear").textContent = "×";
  $("q-clear").setAttribute("aria-label", t("clearSearch"));
  $("q-clear").onclick = () => { S.query = ""; $("q").value = ""; renderList(); syncMap(false); $("q").focus(); };
  const ws = filtered();
  $("count").textContent = t("shown")(ws.length, warnings().length);
  if (!ws.length) {
    $("list-items").append(h("div", { class: "empty" }, h("p", null, t("noMatch")(S.query.trim())),
      h("button", { type: "button", class: "small-btn ghost", onclick: () => { Object.assign(S, { query: "", filter: "all", listDay: "all" }); $("q").value = ""; render(); syncMap(false); } },
        S.lang === "nb" ? "Nullstill filtre" : "Reset filters")));
    return;
  }
  $("list-items").append(h("ul", { class: "warn-list" }, ...ws.map(w => h("li", null,
    h("button", { type: "button", class: `warn-item l${w.max_level}`, "data-key": `w:${w.id}`,
      "aria-current": w.id === S.warningId ? "true" : null, onclick: () => selectWarning(w.id) },
    h("span", { class: "top" }, h("b", null, w.municipality), h("span", { class: "muted small" }, hz(w.hazard))),
    h("span", { class: "days" }, ...w.days.map(d => levelChip(d, { compact: true }))))))));
  $("list-items").append(h("p", { class: "small muted" }, t("emergency")));
}

function renderDetails() {
  const el = $("details"), f = S.feed, w = selected();
  if (!w) {
    el.replaceChildren(...[h("h2", { id: "det-h", tabindex: "-1" }, t("details")),
      factsShown(f) && f.warnings.length ? overviewCard(f) : null,
      f ? provenance(f) : null].filter(Boolean));
    return;
  }
  const d = w.days.find(x => x.date === S.day) || w.days[0];
  const zs = zoneState(w);
  const showGauge = S.mjosa && w.hazard === "flood" && (S.mjosa.municipalities || []).includes(w.municipality_id);
  const wide = !isPhone();
  el.replaceChildren(...[
    isPhone() ? grip() : null,
    h("div", { class: "det-head" },
      h("button", { type: "button", class: "back", "data-key": "back", "aria-label": t("back"), onclick: deselect }, "‹"),
      h("h2", { id: "det-h", tabindex: "-1" }, `${w.municipality} · ${hz(w.hazard)}`)),
    h("div", { class: "card fact" },
      h("div", { class: "days", role: "group", "aria-label": t("byDay") }, ...w.days.map(x => levelChip(x, {
        button: true, key: `d:${x.date}`, pressed: String(x.date === S.day), onclick: () => setDay(x.date) }))),
      h("p", { class: `fact-line l${d.level}`, "aria-live": "off" },
        h("span", { class: "sw", style: `background:${LEVEL_HEX[d.level]};border-color:${LEVEL_LINE[d.level]}` }),
        dayFactText(w, d.date))),
    summaryCard(f, w),
    isPhone() ? h("button", { type: "button", class: "expand-btn", "data-key": "expand", "aria-expanded": String(S.expanded),
      onclick: () => setExpanded(!S.expanded) }, S.expanded ? t("lessDetails") : t("moreDetails")) : null,
    h("div", { class: "more" },
      w.withheld ? h("div", { class: "card withheld", role: "note" }, h("b", null, f.withheld_text)) : officialText(f, w),
      w.hazard === "flood" ? h("details", { class: "card", open: wide }, h("summary", null, t("layers")), zoneInfo(w, zs)) : null,
      w.hazard === "landslide" ? h("details", { class: "card", open: wide }, h("summary", null, t("layers")), landslideInfo(w)) : null,
      showGauge ? gauge(S.mjosa, w, d.date, S.lang, t, wide) : null,
      provenance(f, w))].filter(Boolean));
}

function overviewCard(f) {
  const ws = f.warnings, munis = new Set(ws.map(w => w.municipality_id));
  const top = Math.max(...ws.map(w => w.max_level));
  const d = ws.find(w => w.max_level === top).days.find(x => x.level === top);
  const byLevel = [4, 3, 2].map(lv => [lv, ws.filter(w => w.max_level === lv).length]).filter(([, n]) => n);
  const days = feedDays().filter(day => ws.some(w => levelOn(w, day) >= 2));
  return h("section", { class: "card overview" },
    h("h3", null, t("overview")),
    h("p", null, S.lang === "nb" ? `${t("warnings")(ws.length)} i ${munis.size} kommune${munis.size === 1 ? "" : "r"}.`
      : `${t("warnings")(ws.length)} in ${munis.size} municipalit${munis.size === 1 ? "y" : "ies"}.`),
    h("p", { class: "fact-line" }, h("span", { class: "sw", style: `background:${LEVEL_HEX[top]};border-color:${LEVEL_LINE[top]}` }),
      `${t("highest")[0].toUpperCase() + t("highest").slice(1)}: ${colour(d)} (${top})`),
    h("ul", { class: "small plain" }, ...byLevel.map(([lv, n]) => h("li", null,
      h("span", { class: `day l${lv}` }, h("span", { class: "lv" }, `${S.lang === "nb" ? ["", "", "gult", "oransje", "rødt"][lv] : ["", "", "yellow", "orange", "red"][lv]} (${lv})`)),
      ` ${S.lang === "nb" ? "som høyeste nivå" : "as highest level"}: ${n}`))),
    days.length ? h("p", { class: "small muted" }, `${S.lang === "nb" ? "Dager med varsel" : "Days with warnings"}: ${days.map(x => fmtDay(x, S.lang)).join(", ")}`) : null,
    h("p", { class: "muted small" }, t("noSelection")),
    h("p", null, h("a", { href: f.source_url, target: "_blank", rel: "noopener" }, t("officialLink"), " ↗")));
}

// ---- bottom sheet (phone) -------------------------------------------------------------------------------------
function setExpanded(v) {
  S.expanded = v; renderShell();
  const d = $("details"), eb = d.querySelector("[data-key=expand]"), g = d.querySelector("[data-key=grip]");
  if (eb) { eb.textContent = v ? t("lessDetails") : t("moreDetails"); eb.setAttribute("aria-expanded", String(v)); }
  if (g) g.setAttribute("aria-expanded", String(v));
  if (!v) d.scrollTop = 0;
}

function grip() {
  const g = h("button", { type: "button", class: "grip", "data-key": "grip", "aria-expanded": String(S.expanded), "aria-label": t("sheet") },
    h("span", { class: "bar", "aria-hidden": "true" }));
  const sheet = $("details");
  let id = null, y0 = 0, h0 = 0, moved = 0;
  g.addEventListener("pointerdown", e => {
    if (e.button) return;
    id = e.pointerId; y0 = e.clientY; h0 = sheet.offsetHeight; moved = 0; g.setPointerCapture(id);
  });
  g.addEventListener("pointermove", e => {
    if (e.pointerId !== id) return;
    const dy = y0 - e.clientY;
    moved = Math.max(moved, Math.abs(dy));
    if (moved < 6) return;
    sheet.classList.add("dragging");
    sheet.style.maxHeight = `${Math.round(Math.min($("shell").clientHeight - 52, Math.max(120, h0 + dy)))}px`;
  });
  const end = e => {
    if (e.pointerId !== id) return;
    const dy = y0 - e.clientY;
    id = null;
    sheet.classList.remove("dragging"); sheet.style.maxHeight = "";
    if (e.type === "pointercancel") return;
    if (moved < 6) setExpanded(!S.expanded);
    else if (Math.abs(dy) > 40) setExpanded(dy > 0);
  };
  g.addEventListener("pointerup", end); g.addEventListener("pointercancel", end);
  g.addEventListener("click", e => { if (e.detail === 0) setExpanded(!S.expanded); });  // keyboard; pointers are handled above
  return g;
}

// ---- show source: closest matching NVE text, by word overlap (computed at export; see src/hazard/app.py) -------
const evRows = w => (S.lang === "nb" ? w.evidence.nb : w.evidence.en);  // null when English is not mapped sentence by sentence
function activeMatches(w) {
  if (!w.evidence || !S.ev) return [];
  if (S.ev.all) return w.evidence.whole;
  const rows = evRows(w);
  return (rows && rows[S.ev.i] && rows[S.ev.i].matches) || [];
}

function summaryCard(f, w) {
  // today's warnings have no summary: nothing written by the summariser is shown before a person has read it
  if (f.status === LIVE) return h("section", { class: "card summary", id: "sum-card", "aria-labelledby": "sum-h" }, h("h3", { id: "sum-h" }, t("summary")),
    h("p", null, t("liveNoSummary")), h("p", null, h("a", { href: f.source_url, target: "_blank", rel: "noopener" }, t("officialLink"), " ↗")));
  const ev = w.evidence, rows = ev && evRows(w), text = S.lang === "nb" ? w.text_nb : w.text_en;
  const body = rows
    ? h("div", { class: "sents", lang: S.lang, role: "group", "aria-label": t("evHint") }, ...rows.map((r, i) => h("button", {
      type: "button", class: "sent", "data-key": `sent:${i}`, "aria-pressed": String(!!S.ev && !S.ev.all && S.ev.i === i),
      "aria-label": `${t("sentenceN")(i + 1, rows.length)}: ${r.text}. ${t("evTitle")}`, onclick: () => showSource({ i }) },
    h("span", { class: "sent-text" }, r.text), h("span", { class: "sent-src", "aria-hidden": "true" }, t("source")))))
    : h("p", { lang: S.lang }, text);
  return h("section", { class: "card summary", id: "sum-card", "aria-labelledby": "sum-h" }, h("h3", { id: "sum-h" }, t("summary")),
    body,
    ev && !rows ? h("button", { type: "button", class: "small-btn ghost", "data-key": "sent:all", "aria-pressed": String(!!S.ev && !!S.ev.all),
      onclick: () => showSource({ all: true }) }, t("evWhole")) : null,
    ev ? evStatus(w, rows) : (w.withheld ? h("p", { class: "small muted" }, t("evOff")) : null),
    S.lang === "en" ? h("p", { class: "small muted", lang: "en" }, w.unofficial_en) : null,
    h("p", { class: "small muted" }, t("reviewNote")),
    h("p", null, h("a", { href: f.source_url, target: "_blank", rel: "noopener" }, t("officialLink"), " ↗")));
}

function evStatus(w, rows) {
  const box = h("div", { class: S.ev ? "ev-status on" : "ev-status", role: "status" });
  if (!S.ev) {
    box.append(h("p", { class: "small muted" }, rows ? t("evHint") : t("evEnWhole")));    return box;
  }
  const ms = activeMatches(w);
  box.append(...[h("p", { class: "ev-title" }, h("b", null, t("evTitle"))),
    h("p", { class: ms.length ? "ev-found" : "ev-none" }, ms.length ? t("evFound")(ms.length) : t("evNone")),
    S.lang === "en" && rows ? h("p", { class: "small muted" }, t("evEnSentence")) : null,
    S.lang === "en" && !rows ? h("p", { class: "small muted" }, t("evEnWhole")) : null,
    h("p", { class: "small muted" }, t("evNote")),
    h("div", { class: "row" },
      ms.length ? h("button", { type: "button", class: "small-btn", "data-key": "ev-go", onclick: () => scrollToMark(true) }, t("evGo")) : null,
      h("button", { type: "button", class: "small-btn ghost", "data-key": "ev-clear", onclick: () => { S.ev = null; refreshEvidence("sent:0"); } }, t("evClear")))].filter(Boolean));
  return box;
}

function refreshEvidence(focusKey) {
  const w = selected();
  if (!w) return;
  const sum = $("sum-card"), off = $("off-card");
  if (sum) sum.replaceWith(summaryCard(S.feed, w));
  if (off) off.replaceWith(officialText(S.feed, w));
  const el = focusKey && $("details").querySelector(`[data-key="${CSS.escape(focusKey)}"]`);
  if (el) el.focus({ preventScroll: true });
}

function showSource(sel) {
  const w = selected();
  if (!w || !w.evidence) return;
  const wasPeek = isPhone() && !S.expanded;
  S.ev = sel; S.offOpen = true;
  if (wasPeek) setExpanded(true);
  refreshEvidence(sel.all ? "sent:all" : `sent:${sel.i}`);
  const n = activeMatches(w).length;
  announce(n ? `${t("evTitle")}: ${t("evFound")(n)}` : t("evNone"));
  if (n) setTimeout(() => scrollToMark(false), wasPeek && !prefersReducedMotion() ? 300 : 30);
}

function scrollToMark(focus) {
  const sheet = $("details"), m = sheet.querySelector("mark.ev-mark");
  if (!m) return;
  const top = sheet.scrollTop + m.getBoundingClientRect().top - sheet.getBoundingClientRect().top - sheet.clientHeight / 3;
  sheet.scrollTo({ top: Math.max(0, top), behavior: prefersReducedMotion() ? "auto" : "smooth" });
  if (focus) { m.setAttribute("tabindex", "-1"); m.focus({ preventScroll: true }); }
}

function marked(text, ranges) {
  if (!ranges) return text;
  const out = [];
  let pos = 0;
  for (const [a, b] of [...ranges].sort((x, y) => x[0] - y[0])) {
    if (a < pos) continue;
    out.push(text.slice(pos, a), h("mark", { class: "ev-mark" }, h("span", { class: "sr-only" }, t("evMatch")), text.slice(a, b)));
    pos = b;
  }
  out.push(text.slice(pos));
  return out;
}

function officialText(f, w) {
  if (!w.official.length) return null;
  const ms = activeMatches(w), by = new Map();
  for (const [g, k, , , a, b] of ms) { const key = `${g}:${k}`; if (!by.has(key)) by.set(key, []); by.get(key).push([a, b]); }
  return h("details", { class: "card official", id: "off-card", open: S.offOpen, ontoggle: e => { S.offOpen = e.target.open; } },
    h("summary", null, t("official")),
    ms.length ? h("p", { class: "small ev-legend" }, h("mark", { class: "ev-sample" }, t("evTitle"))) : null,
    ...w.official.map((o, g) => h("div", { class: "og" }, h("h4", null, o.dates.map(x => fmtDay(x, S.lang)).join(", ")),
      h("dl", null, ...Object.entries(f.official_labels).filter(([k]) => o[k]).flatMap(([k, lbl]) =>
        [h("dt", { lang: "en" }, lbl), h("dd", { lang: "nb" }, marked(o[k], by.get(`${g}:${k}`)))])))));
}

function provenance(f, w) {
  const src = S.sources, fi = S.feedInfo;
  const backend = f.backend === "template" ? t("templ") : f.backend === "claude" ? t("claude") : f.backend;
  const rows = [
    [t("source"), f.label || (f.mode === "live" ? "NVE Varsom API (live)" : f.source)],
    [t("run"), f.run],
    f.backend ? [t("backend"), backend] : null,
    f.status === "approved" ? [t("approved"), fmtTime(f.approved_at, S.lang)] : f.status === LIVE ? [t("liveFetched"), fmtTime(f.fetched, S.lang)] : ["Status", t("st_" + f.status) || f.status],
    fi ? [t("feedGen"), `${fi.generation || (S.lang === "nb" ? "eldre format" : "older layout")} · ${fmtTime(fi.exported, S.lang)}`] : null,
    w ? ["", w.attribution] : null,
    src ? [t("retrieved"), fmtTime(src.retrieved, S.lang)] : null,
    S.mjosa && w && w.hazard === "flood" ? [t("gaugeRetrieved"), S.mjosa.retrieved ? fmtTime(S.mjosa.retrieved, S.lang) : "—"] : null,
    src ? ["", [src.flood_zones.credit, src.water_level.credit, src.basemap.credit, src.terrain.credit].join(" · ")] : null,
  ].filter(Boolean);
  return h("details", { class: "card prov" }, h("summary", null, t("prov")),
    h("dl", null, ...rows.flatMap(([k, v]) => [h("dt", null, k), h("dd", null, v || "—")])));
}

// ---- flood zones: what the stored data can and cannot say -----------------------------------------------------
// NVE's flood zones come in two sets, as in "Stand here": calculated for today's climate, and with a climate surcharge.
// S.zoneClimate says which set the map shows for the selected warning. It starts on today's climate where NVE has that
// calculation for the municipality and on the other set where only that one exists (Otta, finding F27).
const zoneIndexFor = climate => {
  const idx = S.zonesIndex;
  if (!idx || idx.error || !climate) return idx;
  return idx.climate || { municipalities: {} };
};
const zoneKey = (id, climate = S.zoneClimate) => (climate ? `c:${id}` : id);
function zoneState(w, climate = S.zoneClimate) {
  if (w.hazard !== "flood") return null;
  const id = w.municipality_id, idx = zoneIndexFor(climate);
  if (idx && !idx.error) {
    const e = (idx.municipalities || {})[id];
    if (!e) return { status: climate ? "not-stored" : "unavailable" };
    return { ...e, verified: true };
  }
  if (idx && idx.error) return { status: "unavailable" };
  if (climate) return { status: "not-stored" };
  const n = ((S.sources && S.sources.flood_zones.municipalities) || {})[id];
  return n ? { status: "available", verified: false, features: n } : { status: "not-stored" };
}

const HAS_ZONES = new Set(["available", "partial"]);
const hasZoneSet = (w, climate) => { const st = zoneState(w, climate); return !!st && HAS_ZONES.has(st.status); };
// which set to open a warning with; a choice the person made for this warning is kept
function chooseZoneSet(w) {
  if (w.hazard !== "flood") return;
  if (S.zoneSetFor === w.id && hasZoneSet(w, S.zoneClimate)) return;
  S.zoneSetFor = w.id;
  S.zoneClimate = !hasZoneSet(w, false) && hasZoneSet(w, true);
}

function zonePeriods(w) {
  const z = S.zoneCache[zoneKey(w.municipality_id)];
  if (!z || z.error) return [];
  const present = ZONE_PERIODS.filter(y => z.geo.features.some(f => f.properties.return_period === y));
  const st = zoneState(w);
  return st && st.periods ? present.filter(y => st.periods[String(y)] === "available") : present;
}

// the switch between the two sets, shown where NVE has zones with a climate surcharge for the municipality
function zoneSetSwitch(w) {
  if (!hasZoneSet(w, true)) return null;
  const pick = climate => { S.zoneClimate = climate; S.zoneSetFor = w.id; syncMap(false); renderMapOverlay(); };
  return h("div", { class: "zone-set", role: "group", "aria-label": t("zoneSet") },
    h("button", { type: "button", class: "small-btn ghost", "data-key": "zset:0", "aria-pressed": String(!S.zoneClimate), disabled: !hasZoneSet(w, false), onclick: () => pick(false) }, t("stClimateToday")),
    h("button", { type: "button", class: "small-btn ghost", "data-key": "zset:1", "aria-pressed": String(S.zoneClimate), onclick: () => pick(true) }, t("stClimateFuture")),
    h("p", { class: "small muted" }, t("stClimateNote"), !hasZoneSet(w, false) ? ` ${t("stClimateOnly")}` : ""));
}

function zoneInfo(w, zs) {
  const z = S.zoneCache[zoneKey(w.municipality_id)], sw = zoneSetSwitch(w);
  const retrieved = zs && zs.retrieved ? fmtTime(zs.retrieved, S.lang) : "—";
  if (!zs || zs.status === "unavailable" || (z && z.error)) return h("div", { class: "zone-info" }, sw, h("p", { class: "small" }, t("zonesUnavailable")));
  if (zs.status === "verified-empty") return h("div", { class: "zone-info" }, sw, h("p", { class: "small" }, t("zonesEmpty")(retrieved)));
  if (zs.status === "not-stored") return h("div", { class: "zone-info" }, sw, h("p", { class: "small" }, t("zonesNotStored")));
  const periods = zonePeriods(w);
  const others = zs.periods ? ZONE_PERIODS.filter(y => !periods.includes(y)).map(y => {
    const st = zs.periods[String(y)];
    return h("li", null, `${t("zone")(y)}: `, st === "verified-empty" ? t("zEmptyShort") : t("zUnavailShort"));
  }) : [];
  return h("div", { class: "zone-info" }, sw,
    !z ? h("p", { class: "small muted" }, "…") : h("div", { class: "zone-toggles", role: "group", "aria-label": t("zones") },
      h("b", { class: "small" }, `${t("zones")}${S.zoneClimate ? ` · ${t("stWithClimate")}` : ""}`),
      ...periods.map(y => h("label", null, h("input", { type: "checkbox", "data-key": `z:${y}`, checked: !S.zoneOff.has(y),
        onchange: e => { e.target.checked ? S.zoneOff.delete(y) : S.zoneOff.add(y); applyZones(w); renderMapOverlay(); } }),
      h("span", { class: "sw", style: `background:${ZONE_HEX[y]}` }), t("zoneLong")(y)))),
    others.length ? h("ul", { class: "small zone-other" }, ...others) : null,
    h("p", { class: "small muted" }, t("zonesPeriods")),
    zs.verified && zs.retrieved ? h("p", { class: "small muted" }, `${t("retrieved")}: ${retrieved}`) : null,
    !zs.verified ? h("p", { class: "small warn-note" }, t("zonesUnverified")) : null,
    h("p", { class: "small muted" }, t("zoneNote")));
}

// ---- landslide layers (NVE): where slides can occur (map image) and registered events (stored points) -----------------
async function ensureSlides() {
  if (S.slides === undefined) S.slides = await loadSlides(getJSON);
  return S.slides;
}

function applyLandslide() { return view.setLandslide(S.slide, S.slides && S.slides.geojson); }

function landslideInfo(w) {
  const sl = S.slides, tog = (k, sw, label) => h("label", null, h("input", { type: "checkbox", "data-key": `sl:${k}`, checked: S.slide[k],
    onchange: e => { S.slide[k] = e.target.checked; applyLandslide(); renderMapOverlay(); } }), sw, label);
  let count;
  if (sl === undefined) count = h("p", { class: "small muted" }, "…");
  else if (!sl) count = h("p", { class: "small warn-note" }, t("slidesUnreadable"));
  else {
    const c = slidesInMunicipality(sl, w.municipality_id);
    count = h("p", { class: "small" }, c.n ? t("slidesInMuni")(w.municipality, c.n, c.first, c.latest) : t("slidesNoneInMuni")(w.municipality));
  }
  return h("div", { class: "slide-info" },
    h("div", { class: "zone-toggles", role: "group", "aria-label": t("slideLayers") },
      h("b", { class: "small" }, t("slideLayers")),
      tog("akt", h("span", { class: "sw", style: "background:#732600" }), t("aktLayer")),
      tog("events", h("span", { class: "sw dot", style: `background:${SLIDE_HEX}` }), t("slideEvents"))),
    count,
    h("p", { class: "small muted" }, t("slideNote")),
    sl && sl.retrieved ? h("p", { class: "small muted" }, `${t("retrieved")}: ${fmtTime(sl.retrieved, S.lang)}`) : null);
}

function renderDetailsSlides(w) {
  const sec = $("details").querySelector(".slide-info");
  if (sec) sec.replaceWith(landslideInfo(w));
}

async function ensureZones(w) {
  const id = w.municipality_id, zs = zoneState(w), key = zoneKey(id);
  if (!zs || !HAS_ZONES.has(zs.status) || S.zoneCache[key]) return;  // only files the index says exist are fetched
  try { S.zoneCache[key] = { geo: await getJSON(`data/floodzones/${S.zoneClimate ? "climate/" : ""}${id}.geojson`) }; }
  catch (e) { S.zoneCache[key] = { error: String(e) }; }
}

function applyZones(w) {
  const z = w && S.zoneCache[zoneKey(w.municipality_id)];
  if (!w || !z || z.error) return view.setZones(null, []);
  return view.setZones(z.geo, zonePeriods(w).filter(y => !S.zoneOff.has(y)));
}

// ---- map ------------------------------------------------------------------------------------------------------
let syncing = Promise.resolve();
function syncMap(animate) { return (syncing = syncMapNow(animate)); }
async function syncMapNow(animate) {
  if (stand && stand.active) { stand.refresh(); return; }
  const w = selected();
  if (w) {
    const req = ++zoneReq;
    view.inset = peekInset();
    await view.setLevels({ [w.municipality_id]: levelOn(w, S.day) }, w.municipality_id);
    if (stand.active) return;
    view.setZones(null, []);
    if (w.hazard === "landslide") {  // a landslide warning opens with NVE's landslide layers on; a person can switch them off
      if (S.slideFor !== w.id) { S.slideFor = w.id; S.slide = { akt: true, events: true }; }
    } else { S.slideFor = null; S.slide = { akt: false, events: false }; }
    applyLandslide();
    if (animate || !view.framedId || view.framedId !== w.municipality_id) { view.frame(w.municipality_id, animate); view.framedId = w.municipality_id; }
    chooseZoneSet(w);
    await Promise.all([ensureZones(w), w.hazard === "landslide" ? ensureSlides() : null]);
    if (req !== zoneReq || selected() !== w) return;  // the selection changed while zones were loading
    applyZones(w);
    renderDetailsZones(w);
    if (w.hazard === "landslide") { applyLandslide(); renderDetailsSlides(w); }
  } else {
    zoneReq++;
    view.inset = 0;
    const lv = {};
    for (const x of filtered()) {
      const l = S.listDay === "all" ? x.max_level : levelOn(x, S.listDay);
      lv[x.municipality_id] = Math.max(lv[x.municipality_id] || 0, l);
    }
    await view.setLevels(lv, null);
    if (stand.active) return;
    view.setZones(null, []);
    S.slideFor = null; S.slide = { akt: false, events: false };
    applyLandslide();
    if (animate || view.framedId !== "all") { view.frame(null, animate); view.framedId = "all"; }
  }
  renderMapOverlay();
}

function renderDetailsZones(w) {  // fill in the layer section once the zone file has arrived, without a full re-render
  const sec = $("details").querySelector(".zone-info");
  if (sec) sec.replaceWith(zoneInfo(w, zoneState(w)));
  renderMapOverlay();
}

function renderMapOverlay() {
  const w = selected();
  const label = $("map-label");
  if (w) {
    const d = w.days.find(x => x.date === S.day) || w.days[0];
    label.replaceChildren(h("b", null, `${w.municipality} · ${hz(w.hazard)}`),
      h("span", null, `${fmtDay(d.date, S.lang)}: ${colour(d)} (${d.level})`));
  } else if (warnings().length) {
    label.replaceChildren(h("b", null, "Innlandet"),
      h("span", null, S.listDay === "all" ? `${t("allDays")}: ${t("highest")}` : fmtDay(S.listDay, S.lang)));
  } else {
    label.replaceChildren(h("b", null, "Innlandet"), S.feed ? h("span", null, t("st_" + S.feed.status) || "") : "");
  }
  const key = $("map-key");
  const items = [];
  if (w) {
    const d = w.days.find(x => x.date === S.day) || w.days[0];
    items.push(h("span", null, h("span", { class: "sw", style: `background:${LEVEL_HEX[d.level]};border-color:${LEVEL_LINE[d.level]}` }),
      `${w.municipality}: ${colour(d)} (${d.level})`));
    const z = S.zoneCache[zoneKey(w.municipality_id)];
    if (w.hazard === "flood" && z && !z.error) {
      for (const y of zonePeriods(w).filter(y => !S.zoneOff.has(y))) {
        items.push(h("span", null, h("span", { class: "sw", style: `background:${ZONE_HEX[y]}` }), t("zone")(y)));
      }
    }
    if (S.slide.akt) items.push(h("span", null, h("span", { class: "sw", style: "background:#732600" }), t("aktKey")));
    if (S.slide.events && S.slides) items.push(h("span", null, h("span", { class: "sw dot", style: `background:${SLIDE_HEX}` }), t("slideEventsKey")));
  } else if (warnings().length) {
    for (const lv of [2, 3, 4]) items.push(h("span", null, h("span", { class: "sw", style: `background:${LEVEL_HEX[lv]};border-color:${LEVEL_LINE[lv]}` }),
      `${T[S.lang] === T.nb ? ["", "", "gult", "oransje", "rødt"][lv] : ["", "", "yellow", "orange", "red"][lv]} (${lv})`));
  }
  key.replaceChildren(...items);
  key.hidden = !items.length || S.mapIssues.has("mapFailed");
  const issues = [...S.mapIssues].filter(k => k !== "outlinesDown").map(k => h("p", null, t(k)));
  $("map-issues").replaceChildren(...issues);
  $("map-issues").hidden = !issues.length;
  const failed = S.mapIssues.has("mapFailed");
  $("map-tools").hidden = failed;
  $("btn-2d").setAttribute("aria-pressed", String(view.mode === "2d"));
  $("btn-3d").setAttribute("aria-pressed", String(view.mode === "3d"));
  $("btn-3d").disabled = S.mapIssues.has("terrainDown");
  $("btn-3d").title = view.mode === "3d" ? t("terrainNote") : "";
  $("btn-reset").replaceChildren(h("span", { class: "ico", "aria-hidden": "true" }, "↺"), h("span", { class: "rt" }, t("reset")));
  $("btn-reset").setAttribute("aria-label", w ? t("resetLabel") : t("overviewLabel"));
  $("map-tools").setAttribute("aria-label", t("map"));
  $("terrain-note").hidden = view.mode !== "3d";
  $("terrain-note").textContent = t("terrainNote");
}

// ---- drawer and phone demo ------------------------------------------------------------------------------------
function renderDrawer() {
  const fi = S.feedInfo;
  $("drawer-h").textContent = t("scenarios");
  $("drawer-close").textContent = t("close");
  $("drawer-intro").textContent = t("scenIntro");
  const ol = $("scenarios");
  const scen = fi ? fi.index.scenarios : [];
  // three kinds, each under a line that says what it is: what NVE has out now, real warnings from before, and made test data
  const groupOf = s => (s.slug === LIVE || s.kind === "current" ? "now" : s.kind === "synthetic" ? "test" : s.kind === "archived" ? "past" : "other");
  const item = s => h("li", null, h("button", { type: "button", "aria-current": s.slug === S.slug ? "true" : null,
    onclick: () => { $("drawer").close(); choose(s.slug); } },
  h("span", { class: "st" }, h("b", null, stitle(s)), " ", h("span", { class: `pill ${s.status}` }, t("st_" + s.status) || s.status),
    S.loading === stitle(s) ? h("span", { class: "small muted" }, " …") : null), h("small", null, snote(s))));
  ol.replaceChildren(...["now", "past", "test", "other"].flatMap(g => {
    const of = scen.filter(s => groupOf(s) === g);
    return of.length ? [g === "other" ? null : h("li", { class: "scen-group" }, t("scenGroup")[g]), ...of.map(item)] : [];
  }).filter(Boolean));
  if (!scen.length) ol.append(h("li", { class: "note" },
    "No exported runs. Run: python -m hazard app run, approve, then python -m hazard app export."));
}

function notification() {
  const f = S.feed;
  if (!f) return null;
  if (f.status === "unable") return { cls: "unable", title: t("unableTitle"), body: t("unableNotif") };
  if (!factsShown(f) || !f.warnings.length) return null;  // nothing is pushed for pending, failed or all-clear
  const top = Math.max(...f.warnings.map(w => w.max_level));
  const topW = f.warnings.filter(w => w.max_level === top);
  const d = topW[0].days.find(x => x.level === top);
  const names = [...new Set(topW.map(w => w.municipality))];
  const hzs = [...new Set(f.warnings.map(w => hz(w.hazard).toLowerCase()))].join(S.lang === "nb" ? " og " : " and ");
  const more = names.length > 2 ? (S.lang === "nb" ? ` og ${names.length - 2} til` : ` and ${names.length - 2} more`) : "";
  const days = f.covered_days || [];
  const span = days.length ? ` (${fmtDay(days[0], S.lang)}–${fmtDay(days[days.length - 1], S.lang)})` : "";
  // "archived" or "test data" is a tag of its own on the screen; a real system notification has only text, so there it leads the title
  const kind = feedKind(f), mark = kind === "synthetic" ? t("synthetic") : kind === "archived" ? t("archived") : "";
  const title = `${t("warnings")(f.warnings.length)}: ${hzs}${span}`;
  const body = `${t("highest")} ${colour(d)} (${top}): ${names.slice(0, 2).join(", ")}${more}. ${t("tap")}.`;
  return { cls: `l${top}`, mark, title: title[0].toUpperCase() + title.slice(1), body: body[0].toUpperCase() + body.slice(1) };
}

// the alert for one municipality, as "Stand here" shows it for the chosen place; marked when the feed is an example
function notificationFor(id, name) {
  const f = S.feed;
  if (!factsShown(f)) return notification();
  const ws = f.warnings.filter(w => w.municipality_id === id);
  if (!ws.length) return null;
  const top = Math.max(...ws.map(w => w.max_level)), w = ws.find(x => x.max_level === top), d = w.days.find(x => x.level === top);
  const kind = feedKind(f), mark = kind === "synthetic" ? t("synthetic") : kind === "archived" ? t("archived") : "";
  const what = t("stHazWarn")([...new Set(ws.filter(x => x.max_level === top).map(x => x.hazard))]);
  const first = ws.flatMap(x => x.days).filter(x => x.level >= 2).map(x => x.date).sort()[0];
  const day = iso => fmtDay(iso, S.lang).replace(/\.$/, "");  // "fre. 30. okt." already ends in a full stop
  const body = `${name ? `${t("stMuni")(w.municipality)}. ` : ""}${t("notifFrom")(day(first))}${first !== d.date ? ` ${t("notifTop")(colour(d), day(d.date))}` : ""} ${t("notifTap")}`;
  const title = `${name || w.municipality}: ${colour(d)} ${what}`;
  return { cls: `l${top}`, mark, title: title[0].toUpperCase() + title.slice(1), body };
}

function openDemo(notified, muniId, name) {
  const dlg = $("demo"), now = new Date(), n = notified ? (muniId ? notificationFor(muniId, name) : notification()) : null;
  const goApp = () => {  // focus the list, not the search box: that would open the keyboard on a phone
    dlg.close();
    if (stand && stand.active) return;
    if (S.warningId) deselect();
    $("list-items").focus({ preventScroll: true });
  };
  $("demo-screen").replaceChildren(
    h("div", { class: "clock" }, now.toLocaleTimeString("nb-NO", { hour: "2-digit", minute: "2-digit" })),
    h("div", { class: "date" }, now.toLocaleDateString(S.lang === "nb" ? "nb-NO" : "en-GB", { weekday: "long", day: "numeric", month: "long" })),
    n ? h("button", { class: `notif ${n.cls}`, type: "button", onclick: goApp },
      h("span", { class: "app" }, h("span", null, t("appName")), h("span", null, t("now"))),
      n.mark ? h("span", { class: "mark" }, n.mark) : null, h("b", null, n.title), h("span", null, n.body))
      : h("p", { class: "quiet" }, S.feed && S.feed.status === "pending" ? t("pendingTitle") : t("noNew")),
    h("button", { type: "button", class: "ghost light", onclick: goApp }, t("openApp")),
    h("p", { class: "hint" }, n ? t("demoHint") : ""));
  $("demo-cap").textContent = n ? t("demoCap") : "";
  dlg.classList.toggle("full", S.frame || window.matchMedia("(max-width: 519px)").matches);
  if (!dlg.open) dlg.showModal();
  updateHash();
}

// a real alert on this device, for trying alerts out: what a phone would get for the place in view, or for the situation as a
// whole (through the installed worker where there is one, which is what phone browsers ask for)
async function notifyDevice(note) {
  const target = stand && stand.demoTarget(), n = target ? notificationFor(target.id, target.name) : notification();
  if (!n) { note.textContent = t("devNothing"); return; }
  if (!("Notification" in window) || !window.isSecureContext) { note.textContent = t("devNoSupport"); return; }
  if (Notification.permission !== "granted") { note.textContent = t("devDenied"); return; }
  const sent = await notifyVia({ title: n.mark ? `${n.mark} · ${n.title}` : n.title, body: n.body });
  note.textContent = t(sent ? "devSent" : "devNoSupport");
}

// ---- settings: language, the lookups that name a square, alerts on this device, the presenter's tools, about ----------------
function renderSettings(focusKey) {
  $("settings-h").textContent = t("settings");
  $("settings-close").textContent = t("close");
  const again = key => { renderSettings(key); };
  const sec = (title, ...kids) => h("section", { class: "set-sec" }, h("h3", null, title), ...kids.filter(Boolean));
  const note = h("p", { class: "small muted", role: "status" });
  const squares = !!S.lookups && (S.lookups.has("snow") || S.lookups.has("avalanche")), on = squares && stand.snowOn();
  const alerts = !("Notification" in window) || !window.isSecureContext ? "none" : Notification.permission;
  const target = stand && stand.demoTarget();
  $("settings-body").replaceChildren(
    sec(t("language"), langToggle("light")),
    squares ? sec(t("setSnowH"), h("p", { class: "small" }, t("stSnowConsent")),
      h("div", { class: "lang light", role: "group", "aria-label": t("setSnowH") }, ...[false, true].map(v => h("button", { type: "button", "data-key": `set-snow:${v}`,
        "aria-pressed": String(on === v), onclick: () => { if (on !== v) stand.setSnow(v); again(`set-snow:${v}`); } }, t(v ? "setOn" : "setOff"))))) : null,
    sec(t("setAlertsH"), alerts === "default"
      ? h("button", { type: "button", class: "tool", "data-key": "set-alerts", onclick: async () => {
        try { await Notification.requestPermission(); } catch (e) { /* the state is read again below */ }
        if (stand.active) stand.refresh();
        again("set-test"); } }, t("stAlertsOn"))
      : h("p", { class: "small" }, t(alerts === "granted" ? "stAlertsGranted" : alerts === "denied" ? "stAlertsDenied" : "stAlertsNone")),
    alerts === "granted" ? h("button", { type: "button", class: "tool", "data-key": "set-test", onclick: () => notifyDevice(note) }, t("setAlertsTest")) : null, note),
    sec(t("setDemoH"), h("p", { class: "small muted" }, t(target ? "setDemoPlace" : "setDemoNote")),
      h("div", { class: "row" },
        h("button", { type: "button", class: "tool", "data-key": "set-demo", onclick: () => { $("settings").close(); if (target) openDemo(true, target.id, target.name); else openDemo(true); } }, t("demo")),
        syntheticScenario() ? h("button", { type: "button", class: "tool ghost", "data-key": "set-synth", onclick: () => { $("settings").close(); stand.showSynthetic(); } }, t("stSynthetic")) : null)),
    sec(t("setAboutH"), h("p", { class: "small" }, t("disclaimer")),
      h("details", { class: "drawer-research" }, h("summary", null, "Research notes (in English)"),
        h("p", { class: "small" }, "Only digests a person has approved (", h("code", null, "python -m hazard approve"),
          ") carry text here; runs at the human gate show as \"pending\" with no text. Evaluation results, stress tests and the failure log are in the repository: ",
          h("code", null, "eval/"), ", ", h("code", null, "logs/stress/"), ", ", h("code", null, "logs/failures.md"), "."))));
  if (focusKey) { const el = $("settings").querySelector(`[data-key="${focusKey}"]`) || $("settings-close"); el.focus(); }
}

$("settings-close").addEventListener("click", () => $("settings").close());
$("drawer-close").addEventListener("click", () => $("drawer").close());
$("demo").addEventListener("close", updateHash);
$("demo-close").addEventListener("click", () => $("demo").close());

// for automated checks (rapid scenario switching); read-only view of the committed state
window.hazardApp = { choose: slug => choose(slug), state: () => ({ slug: S.slug, run: S.feed && S.feed.run, loading: S.loading,
  title: $("scenario-title").textContent, warning: S.warningId, day: S.day, mapOk: view && view.ok,
  camera: view && view.map ? { zoom: +view.map.getZoom().toFixed(2), pitch: Math.round(view.map.getPitch()), bearing: Math.round(view.map.getBearing()),
    center: view.map.getCenter().toArray().map(v => +v.toFixed(3)) } : null,
  canvases: document.querySelectorAll("#map-host canvas").length }) };

boot();
