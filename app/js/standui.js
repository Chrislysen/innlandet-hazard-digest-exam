// "Stand here" ("Stå her"): pick any place in Innlandet and read what is known about that spot: the warning for the
// municipality, whether the spot lies inside the area NVE has calculated for a flood of a chosen size, registered landslides
// nearby, and the warnings around it. The position and the search stay in this page: nothing is stored or passed on, and the
// position is not written to the address unless the link already had it.
import { h, prefersReducedMotion, SLIDE_HEX, ZONE_HEX, ZONE_PERIODS, locale } from "./util.js";
import { loadMunis } from "./mapview.js";
import { BUILDING_HEX, createStandMap } from "./standmap.js";
import { PRESETS, RADII_KM, around, availablePeriods, zonesNear, floodVerdict, nextReach, outlook, defaultDay, dialGeometry, dialModel, feedDays, feedKind, levelsOnDay, parseStand, standFacts, warningsOf, validLatLon } from "./standpoint.js";
import { compassIndex, project, roundDistance } from "./geo.js";
import { slidesNear } from "./landslide.js";
import { search, typeLabel } from "./places.js";
import { MAX_PLACES, NAME_MAX, SNOW_LIMIT_MIN, SNOW_LIMIT_MAX, setSnowLimit, setRiverLimit, cleanName, parseStore, serialise, addPlace, renamePlace, removePlace, findNear, statusOf, changesSince, markSeen, seenOf, withSeen, byConcern } from "./myplaces.js";
import { alertsAt } from "./weather.js";
import { cellOf, readSnow, snowSummary, firstOver } from "./snow.js";
import { SIZES, prepareRiver, stationsNear, readFlow, flowBand, reached } from "./river.js";
import { readAvalanche, avalancheToday, assessed } from "./avalanche.js";

const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs, txt) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  if (txt !== undefined) e.textContent = txt;
  return e;
};
const WORD = { nb: ["", "", "gult", "oransje", "rødt"], en: ["", "", "yellow", "orange", "red"] };
const DIRS = { nb: ["nord", "nordøst", "øst", "sørøst", "sør", "sørvest", "vest", "nordvest"],
  en: ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"] };
const CARD = { nb: ["N", "Ø", "S", "V"], en: ["N", "E", "S", "W"] };
const RINGS = { 25: [10, 25], 50: [25, 50], 100: [25, 50, 100] };
const cap = s => s[0].toUpperCase() + s.slice(1);
// One small picture per topic, drawn as strokes so each takes the colour of its state. [tag, attributes] per part.
const ICONS = {
  warn: [["path", { d: "M12 3.6 21.4 20H2.6L12 3.6Z" }], ["path", { d: "M12 10v4.6M12 17.3v.2" }]],
  flood: [["path", { d: "M3 8c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 13c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 18c2-2 4-2 6 0s4 2 6 0 4-2 6 0" }]],
  slide: [["path", { d: "M3 20h18M4 7.5 20 18" }], ["circle", { cx: "10.5", cy: "7.6", r: "2.2" }], ["circle", { cx: "17", cy: "12.6", r: "1.5" }]],
  met: [["path", { d: "M7 15.5a4 4 0 0 1 .6-7.95 5.5 5.5 0 0 1 10.6 1.55A3.3 3.3 0 0 1 17.5 15.5H7Z" }], ["path", { d: "M9 18.5v1.6M13 18.5v1.6M17 18.5v1.6" }]],
  river: [["path", { d: "M4.5 4v16M4.5 8h3M4.5 12h4M4.5 16h3" }], ["path", { d: "M11 13.5c1.7-1.8 3.3-1.8 5 0s3.3 1.8 5 0M11 18c1.7-1.8 3.3-1.8 5 0s3.3 1.8 5 0" }]],
  snow: [["path", { d: "M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9M9.6 4.6 12 7l2.4-2.4M9.6 19.4 12 17l2.4 2.4" }]],
  aval: [["path", { d: "M2.8 20 10 7l3.6 5.6L15.8 9l5.4 11H2.8Z" }], ["path", { d: "M7.6 14.6l3 1.4 2.2-1.5" }]],
};
const icon = (name, size = 20) => {
  const g = svg("svg", { viewBox: "0 0 24 24", width: String(size), height: String(size), fill: "none", stroke: "currentColor", "stroke-width": "1.8",
    "stroke-linecap": "round", "stroke-linejoin": "round", class: "st-icon", "aria-hidden": "true", focusable: "false" });
  for (const [tag, attrs] of ICONS[name] || []) g.append(svg(tag, attrs));
  return g;
};
const TOPICS = ["warn", "flood", "slide", "met", "river", "snow", "aval"];

export function createStand(ctx) {
  const $ = id => document.getElementById(id);
  const t = k => ctx.t(k);
  const L = () => ctx.lang();
  // step: the flood size whose water is drawn (0 = none); hidden: the person switched the water off; places: undefined while
  // the list loads, null when it could not be read
  const st = { active: false, pin: null, day: null, radius: 50, step: 0, wantStep: 0, hidden: false, facts: null, munis: null, expanded: false,
    msg: null, orbiting: false, seq: 0, busy: false, query: "", places: undefined, flomakt: false, flomaktChosen: false, zoom: "street",
    explain: null, areaOf: null,  // the warning whose explanation is open; the warning whose whole area the map shows
    climate: false, climateChosen: false, wantClimate: false,
    what: null,  // the topic whose explanation is open
    tab: "place",  // the tab the panel belongs to: "place" (any spot) or "mine" (the saved places)
    reading: null, limitDraft: null, wseq: 0,  // the saved place being read; a snow limit being typed; the latest weather request
    open: new Set(),  // the topics whose details are unfolded (weather, river, snow, avalanche start folded)
    mine: null, news: [], naming: null, weather: null, snowOn: false, snow: new Map(), aval: new Map(),
    river: { index: undefined, flows: new Map(), pick: null } };  // snow: NVE's answers per square  // mine: the saved places; news: what is new for them; naming: the open name or remove form; weather: MET's warnings  // climate: draw NVE's areas calculated with a climate surcharge
  let sm = null;
  const api = { get active() { return st.active; } };

  const fmtNum = v => v.toLocaleString(locale(L()));
  const fmtDist = m => { const r = roundDistance(m); return `${fmtNum(r.value)} ${r.unit}`; };
  const fmtChance = y => (100 / y).toLocaleString(locale(L()), { maximumFractionDigits: 1 });
  const dirWord = deg => DIRS[L()][compassIndex(deg)];
  const lvWord = lv => WORD[L()][lv];
  const geoOk = () => !!(navigator.geolocation && window.isSecureContext);
  const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { console.error(e); fail(e); } };
  const isLive = () => (ctx.feed() || {}).status === "live";   // today's warnings read straight from NVE: facts with no approved summary
  const Z = f => (st.climate ? f.climate : f.zones);                      // the set of areas that is drawn and judged
  const tail = () => (st.climate ? ` ${t("stWithClimate")}` : "");        // "... 200-year flood with climate surcharge"
  // the sentence for an "inside" verdict: for the chosen flood size, or for a smaller one whose area is the one that covers the spot
  const insideText = v => (v.y === st.step ? t("stVInside")(st.step, tail()) : t("stVInsideSmaller")(v.y, st.step, tail()));
  const outsideText = v => {
    const f = st.facts, next = f ? nextReach(Z(f), st.step) : null;
    return `${t("stVOutside")(st.step, tail())} ${v.far ? t("stFar")(fmtDist(15000)) : t("stNearest")(fmtDist(v.d), dirWord(v.bearing))}${next ? ` ${t("stNextReach")(next, tail())}` : ""}`;
  };
  const muniProps = id => { const f = st.munis && st.munis.features.find(x => x.properties.id === id); return f ? f.properties : null; };

  function fail() {
    ctx.notify(t("stError"));
    if (st.active) api.close();
  }

  // ---- opening, closing, placing the pin ----------------------------------------------------------------------------
  api.open = guard(async spec => {
    if (st.active) return;
    const s = spec || { blank: true }, chosen = s.tab === "place" || s.tab === "mine";
    st.tab = chosen ? s.tab : "place";
    st.active = true; st.msg = null; st.query = ""; st.hidden = false; st.flomaktChosen = false; st.flomakt = false; st.zoom = "street";
    st.climate = false; st.climateChosen = false;
    $("stand").hidden = false;
    document.body.classList.add("standing");
    $("shell").classList.add("stand-on");
    if (ctx.view.ok) { sm = sm || createStandMap(ctx.view, $("map-host")); sm.onPick((lat, lon) => place(lat, lon, { label: null, tap: true })); sm.enter(); }
    ctx.places().then(p => { st.places = p; if (st.active && st.query) renderAll(); });
    st.munis = await loadMunis();
    if (!st.active) return;
    if (!st.munis) { st.msg = t("stNoOutlines"); renderAll(); return; }
    st.mine = parseStore(ctx.placeStore.read()); st.naming = null; st.weather = null;
    st.snowOn = !!(ctx.snow || ctx.avalanche) && !!ctx.snowChoice && ctx.snowChoice.read();  // one switch for the lookups that name the square
    // the front door: the saved places where there are any, otherwise the search for a place
    if (!chosen && !s.preset && !validLatLon(s.lat, s.lon) && st.mine.places.length) st.tab = "mine";
    syncMine();
    askWeather();
    renderAll();
    if (s.preset) { const p = PRESETS[s.preset]; await place(p.lat, p.lon, { key: s.preset, bearing: p.bearing, fly: true, tab: st.tab }); }
    else if (validLatLon(s.lat, s.lon)) await place(s.lat, s.lon, { given: s.raw, label: cleanName(s.label) || null, fly: true, tab: st.tab });  // a shared link may carry a name: shown as text, cut to length
    else {  // no pin yet: the county from above, with the municipalities that have a warning
      st.day = st.day || defaultDay(ctx.feed(), null);
      if (sm) { sm.overview(padding()); applyMap(); }
      renderAll();
      toTop();
    }
    ctx.changed();
  });

  api.close = (o = {}) => {
    if (!st.active) return;
    st.active = false; st.pin = null; st.facts = null; st.day = null; st.step = 0; st.wantStep = 0; st.seq++;
    leaveReading();
    try { if (sm) sm.exit(); } catch (e) { console.error(e); }
    $("stand").hidden = true;
    document.body.classList.remove("standing");
    $("shell").classList.remove("stand-on");
    if (!o.quiet) ctx.onExit();
  };

  api.hashParam = () => {
    if (!st.active) return null;
    if (st.pin && st.pin.key) return st.pin.key;
    return st.pin && st.pin.given ? st.pin.given : "1";
  };
  api.day = () => st.day;
  api.setDay = d => { if (d) st.day = d; };
  api.flood = () => (st.active && st.step ? st.step : null);
  api.climate = () => (st.active && st.climate ? "1" : null);
  api.setClimate = v => { st.wantClimate = v === "1"; };
  api.diagnostics = () => ({ step: st.step, climate: st.climate, pin: st.pin, zoom: st.zoom, padding: padding(), zones: st.facts && st.facts.zones.periods,
    climateZones: st.facts && st.facts.climate.periods, wet: sm ? sm.wetState() : null });
  api.mine = () => st.mine;
  // called every ten minutes while the page is open and in view: answers that are due are asked for again, so that a
  // warning, a snowfall or a rising river that arrives while the app is open is told
  api.tick = () => { if (!st.active) return; watchRivers(); watchSnow(); askWeather(); renderAll(); };

  // The tabs in the top bar: which one the panel belongs to, and the way to the start of each ("place": find a spot; "mine":
  // the saved places). A press on a tab goes to its start, also from a place that is open.
  api.tab = () => (st.active ? st.tab : null);
  api.home = guard(async tab => {
    const want = tab === "mine" ? "mine" : "place";
    if (st.active && !st.pin) { st.tab = want; st.msg = null; renderAll(); toTop(); ctx.changed(); return; }
    if (st.active) api.close({ quiet: true });
    await api.open({ blank: true, tab: want });
  });
  // the switch for snow depth and the avalanche warning, also from the settings
  api.snowOn = () => (st.active ? st.snowOn : !!ctx.snowChoice && ctx.snowChoice.read());
  api.setSnow = on => { if (st.active) setSnow(on); else if (ctx.snowChoice) { st.snowOn = on; ctx.snowChoice.write(on); } };
  // the place whose phone alert the settings can show: the spot in view, where it has a warning in the situation shown
  api.demoTarget = () => {
    const f = st.facts;
    if (!st.active || !st.pin || !f || st.busy || !f.muni) return null;
    const o = outlook(ctx.feed(), f.muni.id);
    return o.kind === "now" || o.kind === "later" ? { id: f.muni.id, name: (savedHere() || {}).name || null } : null;
  };
  api.showSynthetic = guard(async () => { if (!st.active) await api.open({ blank: true, tab: "place" }); if (st.active) await showSynthetic(); });
  api.setFlood = v => { const y = Number(v); if (ZONE_PERIODS.includes(y)) st.wantStep = y; };

  // the panel keeps the place it was scrolled to; a new spot, or the first screen, is read from the top
  const toTop = () => { for (const id of ["st-a", "st-b"]) { const el = $(id); if (el) el.scrollTop = 0; } const left = $("st-a") && $("st-a").parentNode; if (left) left.scrollTop = 0; };
  const padding = () => {
    const w = $("map-host").clientWidth;
    if (w >= 1000) return { left: 396, right: 376, top: 40, bottom: 0 };
    // Phone: two rows of buttons on top and the sheet below. The sheet is still short when a move starts (the facts arrive a
    // moment later) and then grows to its limit, 46 % of the height, so that limit is used; with the sheet's height at the
    // time of the call the pin ended up 150 px off the middle once the sheet had filled (found by scripts/check_map.py).
    const stand = $("stand").clientHeight;
    return { left: 0, right: 0, top: 118, bottom: st.expanded ? Math.min($("st-hud").offsetHeight, window.innerHeight * 0.5) : Math.round(stand * 0.46) };
  };

  const place = guard(async (lat, lon, o = {}) => {
    const seq = ++st.seq;
    st.pin = { lat, lon, key: o.key || null, given: o.given || null, label: o.key ? PRESETS[o.key][L() === "nb" ? "nb" : "en"] : o.label || null };
    st.msg = null; st.busy = true; st.orbitOff(); st.areaOf = null; st.explain = null; st.naming = null; st.river.pick = null; st.open.clear(); st.what = null;
    st.limitDraft = null; leaveReading(o.mine || null);
    st.tab = o.tab || (o.mine ? "mine" : "place");
    if (st.zoom === "area" && o.fly) st.zoom = "street";
    if (sm) { sm.setPin(lat, lon, t("stPinTag")); if (o.fly) sm.flyTo(lat, lon, o.bearing ?? 0, padding(), st.zoom); else sm.recenter(lat, lon, padding()); }
    renderAll();
    toTop();
    ctx.changed();
    const facts = await standFacts(lat, lon, st.munis, { zonesIndex: ctx.zonesIndex(), loadZones: ctx.loadZones, loadClimateZones: ctx.loadClimateZones });
    if (seq !== st.seq || !st.active) return;
    st.facts = facts; st.busy = false;
    st.slides = await ctx.slides();
    if (seq !== st.seq || !st.active) return;
    const mid = facts.muni ? facts.muni.id : null;
    if (st.slideMuni !== mid) {  // NVE's landslide layers open by themselves where the feed has a landslide warning
      st.slideMuni = mid;
      const on = !!mid && warningsOf(ctx.feed(), mid).some(w => w.hazard === "landslide");
      ctx.setSlide("akt", on); ctx.setSlide("events", on);
    }
    const days = feedDays(ctx.feed());
    if (!st.day || !days.includes(st.day)) st.day = defaultDay(ctx.feed(), facts.muni && facts.muni.id);
    // The calculation that says something about this spot is drawn: today's climate where NVE has an area here, otherwise
    // the one with a climate surcharge where that one has (in Otta only the newer calculation covers the town).
    const plain = availablePeriods(facts.zones).length > 0, future = availablePeriods(facts.climate).length > 0;
    const plainHere = zonesNear(facts.zones), futureHere = zonesNear(facts.climate);
    if (st.wantClimate) { st.wantClimate = false; if (future) { st.climate = true; st.climateChosen = true; } }
    if (!st.climateChosen || !(st.climate ? future : plain)) st.climate = plainHere ? false : futureHere ? true : !plain && future;
    const avail = availablePeriods(Z(facts));
    if (st.wantStep) { if (avail.includes(st.wantStep)) { st.step = st.wantStep; st.hidden = false; } st.wantStep = 0; }
    if (st.hidden) st.step = 0; else if (!avail.includes(st.step)) st.step = avail[0] || 0;
    // where NVE has calculated nothing near the spot, its coarse nationwide map is the only flood information there is
    if (!st.flomaktChosen) st.flomakt = !!facts.muni && !plainHere && !futureHere;
    if (sm) sm.setZones(Z(facts).geo);
    applyMap();
    renderAll();
    ctx.announce(summaryText());
    ctx.changed();
  });
  st.orbitOff = () => { if (sm) sm.orbit(false); };

  // feed or language changed under an open mode
  api.refresh = () => {
    if (!st.active) return;
    const days = feedDays(ctx.feed());
    if (!days.includes(st.day)) st.day = defaultDay(ctx.feed(), st.facts && st.facts.muni && st.facts.muni.id);
    if (st.pin && st.pin.key) st.pin.label = PRESETS[st.pin.key][L() === "nb" ? "nb" : "en"];
    if (sm && st.pin) sm.setPin(st.pin.lat, st.pin.lon, t("stPinTag"));
    syncMine();
    askWeather();
    applyMap(); renderAll();
  };

  function levelsMap() {
    const m = new Map();
    for (const [id, v] of levelsOnDay(ctx.feed(), st.day)) m.set(id, v.level);
    return m;
  }

  function applyMap() {
    if (!sm || !st.munis) return;
    const f = st.facts, muniId = f && f.muni ? f.muni.id : null;
    sm.setLevels(levelsMap(), muniId);
    sm.setStep(st.step, f ? availablePeriods(Z(f)) : []);
    sm.setFlomakt(st.flomakt);
    sm.setLabels(labelItems());
    sm.setMine(mineMarkers(), id => { const p = placeById(id); if (p) goMine(p); });
  }

  // "Around you" for a radius: worked out once per place, day, radius and feed, and shared by the dial and the map labels
  // Distances and dial outlines depend only on the place, so they are kept while the pin stays put; a new day then costs
  // next to nothing.
  const memo = { feed: null, items: new Map(), dial: "", at: "", dist: new Map(), geom: new Map() };
  function samePlace() {
    const at = `${st.pin.lat},${st.pin.lon}`;
    if (memo.at !== at) { memo.at = at; memo.dist = new Map(); memo.geom = new Map(); memo.items = new Map(); memo.dial = ""; }
  }
  function aroundNow(radiusM) {
    const feed = ctx.feed(), key = `${st.day}|${radiusM}`;
    samePlace();
    if (memo.feed !== feed) { memo.feed = feed; memo.items = new Map(); memo.dial = ""; }
    if (!memo.items.has(key)) memo.items.set(key, around(st.pin.lat, st.pin.lon, st.munis, levelsOnDay(feed, st.day), radiusM, memo.dist));
    return memo.items.get(key);
  }
  function dialNow(levels, radiusM) {
    samePlace();
    if (!memo.geom.has(radiusM)) memo.geom.set(radiusM, dialGeometry(st.pin.lat, st.pin.lon, st.munis, radiusM));
    return dialModel(st.pin.lat, st.pin.lon, st.munis, levels, radiusM, memo.geom.get(radiusM));
  }

  function labelItems() {
    if (!st.munis) return [];
    const lv = levelsOnDay(ctx.feed(), st.day);
    const byId = new Map(st.munis.features.map(f => [f.properties.id, f.properties]));
    if (!st.pin) {  // the overview: the highest levels first
      return [...lv].sort((a, b) => b[1].level - a[1].level).slice(0, 10).map(([id, v]) => {
        const p = byId.get(id);
        return p ? { name: p.name, word: `${cap(lvWord(v.level))} (${v.level})`, level: v.level, lon: p.center[0], lat: p.center[1] } : null;
      }).filter(Boolean);
    }
    return [...aroundNow(80000)].sort((a, b) => a.d - b.d).slice(0, 8).map(it => {
      const p = byId.get(it.id);
      return { name: it.name, word: `${cap(lvWord(it.level))} (${it.level})`, level: it.level, lon: p.center[0], lat: p.center[1] };
    });
  }

  function summaryText() {
    const f = st.facts;
    if (!f) return "";
    const base = f.muni ? t("stMuni")(f.muni.name) : t("stOutsideShort");
    const v = f.muni ? floodVerdict(Z(f), st.step) : null;
    const flood = v && v.kind === "inside" ? ` ${insideText(v)}` : v && v.kind === "outside" ? ` ${t("stVOutside")(st.step, tail())}` : "";
    return `${t("stTitle")}: ${base}.${flood}`;
  }

  // ---- rendering -----------------------------------------------------------------------------------------------------
  function renderAll() {
    const key = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.key;
    renderHead(); renderDial(); renderBody(); renderControls();
    if (key) { const el = $("stand").querySelector(`[data-key="${CSS.escape(key)}"]`); if (el) el.focus({ preventScroll: true }); }
  }

  // on the map: the flood size (pressed while watching the water) and the camera
  function renderControls() {
    const bar = $("st-controls"), ok = ctx.view.ok;
    bar.hidden = !ok;
    if (!ok) return;
    const reduced = prefersReducedMotion(), f = st.busy ? null : st.facts;
    const avail = f && f.muni ? availablePeriods(Z(f)) : [];
    const both = f && f.muni ? [availablePeriods(f.zones).length > 0, availablePeriods(f.climate).length > 0] : [false, false];
    // the verdict for the spot sits on the bar that changes it, so pressing a flood size answers "and where I stand?" at once
    const caption = verdictLine("st-barverdict");
    const floodBar = avail.length ? h("div", { class: "st-floodbar", role: "group", "aria-label": t("stFloodBar") },
      h("span", { class: "st-barlabel", "aria-hidden": "true" }, t("stFloodBar")),
      ...ZONE_PERIODS.map(y => h("button", { type: "button", class: "tool st-dark st-fl", "data-key": `fl:${y}`, "aria-pressed": String(st.step === y),
        disabled: !avail.includes(y), "aria-label": t("zone")(y), onclick: () => setStep(y) },
      h("span", { class: "sw st-sw", style: `background:${ZONE_HEX[y]}` }), t("stYears")(y))),
      h("button", { type: "button", class: "tool st-dark st-fl", "data-key": "fl:0", "aria-pressed": String(st.step === 0), "aria-label": t("stHide"), title: t("stHide"), onclick: () => setStep(0) }, t("stOff")),
      both[1] ? h("button", { type: "button", class: "tool st-dark st-fl st-clim", "data-key": "clim", "aria-pressed": String(st.climate), disabled: !both[0],
        title: t("stClimateNote"), onclick: () => setClimate(!st.climate) }, t("stClimate")) : null) : null;
    const viewBar = h("div", { class: "st-viewbar", role: "group", "aria-label": t("stView") },
      h("button", { type: "button", class: "tool st-dark", "data-key": "rotl", "aria-label": t("stRotL"), title: t("stRotL"), onclick: () => sm && sm.rotate(-30) }, "⟲"),
      h("button", { type: "button", class: "tool st-dark", "data-key": "rotr", "aria-label": t("stRotR"), title: t("stRotR"), onclick: () => sm && sm.rotate(30) }, "⟳"),
      reduced ? null : h("button", { type: "button", class: "tool st-dark", "data-key": "orbit", "aria-pressed": String(st.orbiting),
        onclick: () => sm && sm.orbit(!st.orbiting, on => { st.orbiting = on; renderControls(); }) }, st.orbiting ? t("stOrbitStop") : t("stOrbit")),
      st.pin ? h("button", { type: "button", class: "tool st-dark", "data-key": "zoom", onclick: () => setZoom(st.zoom === "street" ? "area" : "street") },
        st.zoom === "street" ? t("stViewArea") : t("stViewStreet")) : null,
      st.pin ? h("button", { type: "button", class: "tool st-dark", "data-key": "topin", "aria-label": t("stBackToPin"), title: t("stBackToPin"),
        onclick: () => { if (!sm) return; if (st.areaOf) { st.areaOf = null; st.zoom = "street"; renderAll(); } sm.setView(st.zoom, st.pin.lat, st.pin.lon, padding()); } }, "◎") : null);
    // NVE's coarse map of where flooding can occur is drawn in purple, by itself where nothing is calculated near the spot:
    // the key says what the purple is, and lets it be taken away
    const purple = st.flomakt && st.pin ? h("p", { class: "st-mapkey" }, h("span", { class: "sw st-purple", "aria-hidden": "true" }), h("span", null, t("stPurpleKey")),
      h("button", { type: "button", class: "st-keyoff", "data-key": "purple-off", onclick: () => setPurple(false) }, t("stPurpleHide"))) : null;
    bar.replaceChildren(...[purple, floodBar ? caption : null, floodBar, viewBar].filter(Boolean));
  }

  function setPurple(on) {
    st.flomakt = on; st.flomaktChosen = true;
    if (sm) sm.setFlomakt(on);
    renderControls(); renderBody(); syncAnswer();
  }

  // one line about the spot for the chosen flood size, on the bar that changes it
  function verdictLine(cls) {
    const f = st.busy ? null : st.facts, v = f && f.muni ? floodVerdict(Z(f), st.step) : null;
    if (v && v.kind === "inside") return h("p", { class: `${cls} in` }, insideText(v));
    if (v && v.kind === "outside") return h("p", { class: cls }, outsideText(v));
    return null;
  }

  function setZoom(kind) {
    st.zoom = kind; st.areaOf = null;
    if (sm && st.pin) sm.setView(kind, st.pin.lat, st.pin.lon, padding());
    renderControls();
  }

  function renderHead() {
    const a = $("st-a"), f = st.facts, ready = !!st.pin && !!f && !st.busy, mineTab = st.tab === "mine";
    const held = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.key;
    const kids = [];
    kids.push(h("div", { class: "st-title" },
      h("button", { type: "button", class: "st-grip", "data-key": "grip", "aria-expanded": String(st.expanded), "aria-label": t("sheet"),
        onclick: () => { st.expanded = !st.expanded; $("stand").classList.toggle("expanded", st.expanded); renderAll(); if (sm && st.pin) setTimeout(() => sm.recenter(st.pin.lat, st.pin.lon, padding()), 280); } },
      h("span", { class: "bar", "aria-hidden": "true" })),
      h("h2", { id: "st-h" }, mineTab ? (st.mine && st.mine.places.length ? `${t("stMine")} (${st.mine.places.length})` : t("stMine")) : st.pin ? t("stTitle") : t("stWhere"))));
    if (st.msg) kids.push(h("p", { class: "st-msg", role: "status" }, st.msg));
    if (ready) kids.push(answerCard(f), newsBlock());
    else if (st.pin) kids.push(h("div", { class: "st-place st-busy", role: "status" }, h("b", { class: "st-name" }, st.pin.label || t("stPinned")),
      h("span", { class: "st-hint" }, t("stLooking")), h("span", { class: "st-bar", "aria-hidden": "true" })));
    if (!mineTab) kids.push(finder());
    if (st.pin && !ready && mineTab) kids.push(mineBlock());
    if (!st.pin && mineTab) {
      kids.push(mineBlock(), feedStatus());  // the saved places, each with its level and what is new since it was last shown
    } else if (!st.pin) {
      kids.push(newsLink());
      kids.push(h("p", { class: "st-purpose" }, t("stPurpose")));
      kids.push(h("details", { class: "st-guide" }, h("summary", null, t("stGuide")),
        h("ul", { class: "plain" }, ...TOPICS.map(k => h("li", null, h("span", { class: "st-ico" }, icon(k)),
          h("span", null, h("b", null, t({ warn: "stAnsW", flood: "stAnsF", slide: "stAnsS", met: "stAnsM", river: "stAnsR", snow: "stAnsSnow", aval: "stAnsAval" }[k])), t("stWhat")[k]))))));
      kids.push(h("p", { class: "st-hint" }, ctx.view.ok ? t("stTap") : t("stNoMapHint")));
      kids.push(feedStatus());  // a feed that says nothing is said so on the first screen, before any place is chosen
    } else if (ready) {
      const fold = (key, sec) => { if (sec && !unfolded(key)) { sec.hidden = true; sec.setAttribute("hidden", ""); } return sec; };
      kids.push(mineTab ? mineBlock() : null, warningSection(f), fold("met", metSection(f)), fold("river", riverSection(f)), fold("snow", snowSection(f)), fold("aval", avalSection(f)));
    }
    a.replaceChildren(...kids.filter(Boolean));
    if (held) { const el = a.querySelector(`[data-key="${CSS.escape(held)}"]`); if (el && document.activeElement !== el) el.focus({ preventScroll: true }); }
  }

  // ---- the short answer: the place, then one line each for the warning, the flood area and landslides -----------------
  const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const dayPhrase = iso => `${iso === todayISO() ? `${t("stToday")}, ` : ""}${ctx.fmtDayLong(iso, L())}`;

  function warningAnswer(f) {
    const o = outlook(ctx.feed(), f.muni && f.muni.id);
    if (o.kind === "now" || o.kind === "later") {
      const said = t("stAnsWarn")(cap(lvWord(o.first.level)), t("stHazWarn")(o.first.hazards), dayPhrase(o.first.date));
      const higher = o.top.level > o.first.level ? ` ${t("stAnsTop")(lvWord(o.top.level), dayPhrase(o.top.date))}` : "";
      const day = d => ctx.fmtDay(d.date, L()).replace(/[.]$/, "");
      const short = `${t("stShortWarn")(cap(lvWord(o.first.level)), day(o.first))}${o.top.level > o.first.level ? t("stMineThen")(lvWord(o.top.level), day(o.top)) : ""}`;
      return { cls: `l${o.top.level}`, short, text: `${o.kind === "later" ? `${t("stAnsNotYet")(dayPhrase(o.days[0].date))} ` : ""}${said}${higher}` };
    }
    if (o.kind === "clear") {
      const d0 = o.days[0], d1 = o.days[o.days.length - 1];
      return { cls: "clear", short: t("stShortNone"), text: d0 ? t("stAnsClear")(d0.date === d1.date ? ctx.fmtDay(d0.date, L()) : `${ctx.fmtDay(d0.date, L())}–${ctx.fmtDay(d1.date, L())}`, isLive()) : t("stAnsNoFeed") };
    }
    return { cls: "unk", short: t(o.kind === "outside" ? "stShortOutside" : "stShortUnknown"), text: t({ unable: "stAnsUnable", pending: "stAnsPending", failed: "stAnsFailed", outside: "stAnsOutside" }[o.kind] || "stAnsNoFeed") };
  }

  function floodAnswer(f) {
    if (!f.muni) return null;
    const v = floodVerdict(Z(f), st.step);
    if (v && v.kind === "inside") return { cls: "in", short: t("stShortIn")(v.y), text: insideText(v) };
    if (v && v.kind === "outside") return { cls: "out", short: t("stShortOut")(st.step), text: outsideText(v) };
    if (!zonesNear(f.zones) && !zonesNear(f.climate)) return { cls: "unk", short: t("stShortNoZone"), text: t("stAnsNoZone") };
    return { cls: "unk", short: null, text: t("stVPick") };
  }

  function slideAnswer() {
    if (!st.slides || !st.pin) return null;
    const near = slidesNear(st.slides, st.pin.lat, st.pin.lon);
    return { cls: "slide", short: near[1000].n ? t("stShortSlides")(near[1000].n) : t("stShortNoSlides"), text: t("stSlidesNear")(1, near[1000].n, near[1000].latest) };
  }

  // the river as one line: the flow at the nearest station and the largest of NVE's sizes it has reached
  function riverAnswer(f) {
    if (!f.muni || !ctx.riverStations || !ctx.riverFlow || !can("river")) return null;
    askRiver();
    const ix = st.river.index;
    if (ix === null || ix === undefined) return { cls: "unk", short: "…", text: t("stRiverLoading"), more: true };
    if (ix === false) return { cls: "unk", short: t("stShortUnknown"), text: t("stRiverUnable"), more: true };
    const near = stationsNear(ix, st.pin.lat, st.pin.lon, 30000, 3), s = near.find(x => x.id === st.river.pick) || near[0];
    if (!s) return { cls: "unk", short: t("stShortNoStation"), text: t("stRiverNone") };
    const got = flowFor(s.id), where = `${s.name}${s.river ? `, ${s.river}` : ""}, ${t("stRiverAway")(fmtDist(s.d))}.`;
    if (got.kind === "loading") return { cls: "unk", short: "…", text: where, more: true };
    if (got.kind !== "ok" || got.flow.flow === null || got.flow.stale) return { cls: "unk", short: t("stShortUnknown"), text: `${t("stRiverUnable")} ${where}`, more: true };
    const b = flowBand(got.flow.flow, s);
    return { cls: b && b.band !== "below" ? "river over" : "river", short: `${flowNum(got.flow.flow)} m³/s`, text: `${b ? `${stop(bandText(b, s))} ` : ""}${where}`, more: true };
  }

  // Where a topic's details are in the panel: its heading. A press on "more" goes there.
  const DETAILS = { warn: "st-w-h", flood: "st-z-h", slide: "st-l-h", met: "st-met-h", river: "st-river-h", snow: "st-snow-h", aval: "st-aval-h" };
  const FOLDED = ["met", "river", "snow", "aval"];
  const unfolded = key => !FOLDED.includes(key) || st.open.has(key) || (key === "snow" && !st.snowOn);  // the snow switch is never hidden
  function jumpTo(key) {
    if (FOLDED.includes(key) && st.open.has(key)) { st.open.delete(key); renderHead(); focusKey(`more:${key}`); return; }  // a second press folds it again
    if (FOLDED.includes(key)) { st.open.add(key); renderHead(); focusKey(`more:${key}`); }
    const el = $(DETAILS[key]);
    if (!el) return;
    if (el.scrollIntoView) el.scrollIntoView({ block: "start", behavior: prefersReducedMotion() ? "auto" : "smooth" });
    const sec = el.parentNode;
    if (sec && sec.classList) { sec.classList.add("st-found"); setTimeout(() => sec.classList.remove("st-found"), 1600); }
  }
  // One row per topic: its picture in the colour of its state, its plain name, the short answer, the whole sentence, a "?"
  // that says what the topic is, and (where there is more to read) the way to it.
  function topicRow(key, label, r) {
    const open = st.what === key, more = r.more !== false && (r.more || ["warn", "flood", "slide"].includes(key));
    return h("li", { class: `st-topic ${r.cls}${open ? " open" : ""}` },
      h("span", { class: "st-ico" }, icon(key)),
      h("div", { class: `st-ans ${r.cls}` }, h("small", null, label), h("span", { class: "st-ans-text" }, r.text)),
      r.short ? h("b", { class: "st-short" }, r.short) : null,
      key === "flood" && st.flomakt && sm ? h("span", { class: "st-keyline" }, h("span", { class: "sw st-purple", "aria-hidden": "true" }), h("span", null, t("stPurpleKey"))) : null,
      h("button", { type: "button", class: "st-q", "data-key": `what:${key}`, "aria-expanded": String(open), "aria-label": t("stWhatLabel")(label),
        onclick: () => { st.what = open ? null : key; syncAnswer(); focusKey(`what:${key}`); } }, "?"),
      open ? h("p", { class: "st-what" }, t("stWhat")[key]) : null,
      more ? h("button", { type: "button", class: "st-more", "data-key": `more:${key}`, "aria-expanded": FOLDED.includes(key) ? String(st.open.has(key)) : null,
        onclick: () => jumpTo(key) }, t(FOLDED.includes(key) && st.open.has(key) ? "stLess" : "stMore")) : null);
  }

  // The rows come in three groups, because they answer for three different times: the warning belongs to the situation
  // chosen in the top bar (today, or an archived or a made-up one), NVE's maps are the same whatever the situation, and the
  // weather, the river, the snow and the avalanche warning are always today's.
  function topicGroup(g, rows) {
    const id = `st-grp-${g}`, tag = g === "warn" ? exampleTag() : null;
    const sub = g === "warn" ? ctx.scenario().title : g === "maps" ? t("stGrpMapsSub") : t(isLive() ? "stGrpNowLive" : metExample() ? "stGrpNowExample" : "stGrpNowSub");
    return h("div", { class: `st-grp ${g}`, role: "group", "aria-labelledby": id },
      h("div", { class: "st-grp-head" }, h("b", { class: "st-grp-name", id }, t({ warn: "stGrpWarn", maps: "stGrpMaps", now: "stGrpNow" }[g])),
        h("span", { class: "st-grp-sub" }, ...(tag ? [tag, " "] : []), sub || ""),
        g === "warn" ? h("button", { type: "button", class: "st-grp-btn", "data-key": "scen", onclick: () => ctx.openScenarios() }, t("stGrpSwitch")) : null),
      h("ul", { class: "st-ans-rows plain" }, ...rows.map(([key, label, r]) => topicRow(key, label, r))));
  }

  function answerCard(f) {
    const p = st.pin, groups = [   // flood and landslide first: what the app is for
      ["warn", [["warn", t("stAnsW"), warningAnswer(f)]]],
      ["maps", [["flood", t("stAnsF"), floodAnswer(f)], ["slide", t("stAnsS"), slideAnswer()]]],
      ["now", [["met", t("stAnsM"), metAnswer(f)], ["river", t("stAnsR"), riverAnswer(f)], ["snow", t("stAnsSnow"), snowAnswer(f)], ["aval", t("stAnsAval"), avalAnswer(f)]]],
    ].map(([g, rows]) => [g, rows.filter(r => r[2])]).filter(([, rows]) => rows.length);
    return h("section", { class: "st-answer", "aria-labelledby": "st-ans-h" },
      h("div", { class: "st-ans-place", id: "st-ans-h" }, h("b", { class: "st-name" }, (savedHere() || {}).name || p.label || t("stPinned")),
        h("span", { class: "st-muni" }, f.muni ? t("stMuni")(f.muni.name) : t("stOutside")),
        h("span", { class: "st-coords" }, `${p.lat.toFixed(4)}° N, ${p.lon.toFixed(4)}° E`)),
      ...groups.map(([g, rows]) => topicGroup(g, rows)),
      saveRow(f));
  }
  // replaces only the card, so a search being typed in the same panel is left alone
  function syncAnswer() {
    const old = $("st-a").querySelector(".st-answer");
    if (old && st.facts && st.pin && !st.busy) old.replaceWith(answerCard(st.facts));
  }

  // Loads the synthetic test situation, puts the pin where its warning applies unless it already is there, and shows the
  // alert a phone would get. Everything it shows is marked as synthetic test data.
  const showSynthetic = guard(async () => {
    if (!(await ctx.synthetic())) return;
    const feed = ctx.feed(), ws = feedKind(feed) === "approved" ? feed.warnings : [];
    const here = st.facts && st.facts.muni ? st.facts.muni.id : null;
    const w = ws.find(x => x.municipality_id === here) || ws[0];
    if (!w) return;
    if (w.municipality_id !== here) {
      const preset = Object.entries(PRESETS).find(([, p]) => { const m = st.munis && st.munis.features.find(f => f.properties.id === w.municipality_id); return m && p.lon >= m.properties.bbox[0] && p.lon <= m.properties.bbox[2] && p.lat >= m.properties.bbox[1] && p.lat <= m.properties.bbox[3]; });
      const m = muniProps(w.municipality_id);
      if (preset) await place(preset[1].lat, preset[1].lon, { key: preset[0], bearing: preset[1].bearing, fly: true });
      else if (m) await place(m.center[1], m.center[0], { label: m.name, fly: true });
    }
    ctx.demo(w.municipality_id, (savedHere() || {}).name);  // the alert carries the person's own name for the place, where there is one
  });

  function warningSection(f) {
    const feed = ctx.feed(), kind = feedKind(feed), days = feedDays(feed);
    const sec = h("section", { class: "st-sec", "aria-labelledby": "st-w-h" }, h("h3", { id: "st-w-h" }, icon("warn", 18), t("stWarnings")));
    if (kind !== "approved") sec.append(feedStatus());
    else {
      const mine = f.muni ? warningsOf(feed, f.muni.id) : [];
      sec.append(h("div", { class: "days st-days", role: "group", "aria-label": t("stDay") }, ...days.map(d => {
        const best = mine.map(w => w.days.find(x => x.date === d)).filter(x => x && x.level >= 2).sort((x, y) => y.level - x.level)[0];
        const on = d === st.day;
        if (best) return ctx.levelChip(best, { button: true, key: `sd:${d}`, pressed: String(on), onclick: () => setDay(d) });
        return h("button", { type: "button", class: "day none", "data-key": `sd:${d}`, "aria-pressed": String(on), onclick: () => setDay(d) },
          h("span", { class: "dname" }, ctx.fmtDay(d, L())), " ", f.muni ? h("span", { class: "lv" }, t("stNone")) : null);
      })));
      if (f.muni) {
        const lines = mine.filter(w => w.days.some(x => x.date === st.day && x.level >= 2));
        // the facts line is written by code; the text under it is the approved summary of NVE's warning
        for (const w of lines) {
          const text = w.withheld ? null : (L() === "nb" ? w.text_nb : w.text_en), open = st.explain === w.id;
          sec.append(h("article", { class: `st-warn l${(w.days.find(x => x.date === st.day) || {}).level || 0}` },
            h("p", { class: "fact-line" }, ctx.dayFactText(w, st.day)),
            text ? h("p", { class: "st-sum", lang: L() }, text) : ctx.feed().status === "live" ? h("p", { class: "st-note" }, t("liveNoSummary")) : null,
            text && L() === "en" && w.unofficial_en ? h("p", { class: "st-note", lang: "en" }, w.unofficial_en) : null,
            h("div", { class: "st-row2" },
              h("button", { type: "button", class: "st-chip accent", "data-key": `why:${w.id}`, "aria-expanded": String(open),
                onclick: () => { st.explain = open ? null : w.id; renderAll(); } }, t("stExplain")),
              sm ? h("button", { type: "button", class: "st-chip", "data-key": `area:${w.id}`, onclick: () => showArea(w) }, t("stArea")) : null,
              h("button", { type: "button", class: "st-chip", "data-key": `open:${w.id}`, onclick: () => ctx.openWarning(w.id) }, t("stRead"))),
            st.areaOf === w.id ? h("p", { class: "st-note", role: "status" }, t("stAreaNow")(f.muni.name)) : null,
            open ? explain(w, f) : null));
        }
        if (!lines.length) sec.append(h("p", { class: "st-none" }, t("stNoWarning")(f.muni.name, ctx.fmtDayLong(st.day, L()), isLive())));
      } else sec.append(h("p", { class: "st-hint" }, t("stOutsideWarn")));
    }
    return sec;
  }

  // "What does this mean?": NVE's own text for the warning on the chosen day, under plain headings: what the level means,
  // what can happen, what to do, and the situation. Nothing here is written or shortened by the app or by a model. Official
  // text that the pipeline withheld (it carried a link or instruction-like text) is not shown; the note says so instead.
  function explain(w, f) {
    const feed = ctx.feed() || {}, groups = w.official || [];
    const o = groups.find(x => (x.dates || []).includes(st.day)) || groups[0];
    if (w.withheld || !o) return h("div", { class: "st-explain" }, h("p", null, feed.withheld_text || t("evOff")));
    const part = (label, text) => (text ? [h("dt", null, label), h("dd", { lang: "nb" }, text)] : []);
    return h("div", { class: "st-explain", role: "region", "aria-label": t("stExplain") },
      h("dl", null, ...part(t("stExLevel"), o.level_meaning), ...part(t("stExCons"), o.consequence), ...part(t("stExAdvice"), o.advice), ...part(t("stExSit"), o.warning)),
      h("p", { class: "st-note" }, t("stExWhole")(f.muni.name)),
      h("p", { class: "st-note" }, t("stExSource")((o.dates || []).map(d => ctx.fmtDay(d, L())).join(", "))),
      feed.source_url ? h("p", { class: "st-note" }, h("a", { href: feed.source_url, target: "_blank", rel: "noopener" }, t("officialLink"), " ↗")) : null);
  }

  // The area a warning covers is the whole municipality: the map pulls back to it, in the warning colour, with NVE's two
  // landslide layers for a landslide warning and without them for a flood warning. The pin stays where it is.
  function showArea(w) {
    const p = muniProps(w.municipality_id);
    if (!sm || !p) return;
    // the map then shows what belongs to this warning: NVE's landslide layers for a landslide warning, and not for a flood warning
    const slides = w.hazard === "landslide";
    ctx.setSlide("akt", slides); ctx.setSlide("events", slides);
    st.zoom = "area"; st.areaOf = w.id; st.orbitOff();
    sm.showArea(p.bbox, padding());
    renderAll();
    ctx.announce(t("stAreaNow")(p.name));
  }

  // unable to determine, awaiting approval, failed or not loaded: stated as such, never as "no warning"; null for a usable feed
  function feedStatus() {
    const feed = ctx.feed(), kind = feedKind(feed);
    if (kind === "approved") return null;
    if (kind === "unable") return h("div", { class: "st-unable", role: "status" }, h("b", null, t("unableTitle")),
      h("p", { lang: L() }, L() === "nb" ? feed.text_nb : feed.text_en), h("p", null, t("stUnableNote")));
    return h("div", { class: "st-unable", role: "status" }, h("b", null, t(kind === "pending" ? "pendingTitle" : kind === "failed" ? "failedTitle" : "stNoFeedTitle")),
      h("p", null, t(kind === "pending" ? "stPendingNote" : kind === "failed" ? "stFailedNote" : "stNoFeedNote")));
  }

  const setDay = d => { st.day = d; applyMap(); renderAll(); ctx.changed(); ctx.announce(ctx.fmtDayLong(d, L())); };

  // ---- river now: the measured flow at a nearby NVE station, against NVE's own flood sizes for that station -----------
  // The stations and their flood sizes are a bundled file; the latest measurement is asked from the app's own server by the
  // station's number (never by the person's position). The nearest station is not always on the river nearest the spot,
  // so the station, its river and the distance are always named. Nothing is judged here: the flow is set beside NVE's sizes.
  const can = name => !ctx.can || ctx.can(name);
  // An answer from a lookup is kept for some minutes, not for as long as the page is open: a failure is asked again after
  // one minute, a good answer after `keepMin`. While a good answer is asked for again it stays on the screen (no flicker
  // to "fetching"); the new answer, or the failure, then takes its place.
  const due = (have, keepMin) => !!have.at && Date.now() - have.at > (have.kind === "unable" ? 60000 : keepMin * 60000);
  const again = have => (have && have.kind === "ok" ? { ...have, at: Date.now() } : { kind: "loading" });
  const flowNum = v => (v >= 100 ? fmtNum(Math.round(v)) : v.toLocaleString(locale(L()), { maximumFractionDigits: 1 }));
  function askRiver() {
    if (!ctx.riverStations || st.river.index !== undefined) return;
    st.river.index = null;
    ctx.riverStations().then(doc => prepareRiver(doc), () => null).then(ix => { st.river.index = ix || false; watchRivers(); if (st.active) renderHead(); });
  }
  function flowFor(id) {  // -> { kind: "loading" | "unable" | "ok", flow }
    const have = st.river.flows.get(id);
    if (have && !due(have, 15)) return have;
    const waiting = again(have);
    st.river.flows.set(id, waiting);
    const read = doc => { const r = readFlow(doc, Date.now()); return r.ok ? { kind: "ok", flow: r, at: Date.now() } : { kind: "unable", at: Date.now() }; };
    ctx.riverFlow(id).then(read, () => ({ kind: "unable", at: Date.now() })).then(v => { st.river.flows.set(id, v); checkRiverLimits(); if (st.active) renderHead(); });
    return waiting;
  }
  const bandText = (b, s) => (b.band === "below" ? t("stRiverBelow")(flowNum(s.qm)) : b.band === "qm" ? t("stRiverQm")(flowNum(s.qm), flowNum(s.q5))
    : b.band === "q5" ? t("stRiverQ5")(flowNum(s.q5), flowNum(s.q50)) : t("stRiverQ50")(flowNum(s.q50)));
  // one bar on one scale from zero to a little past the 50-year flood, with NVE's three sizes as marks
  function flowMeter(flow, s) {
    const top = Math.max(s.q50 * 1.1, flow), pct = v => `${Math.min(100, Math.max(0, (v / top) * 100)).toFixed(1)}%`;
    return h("div", { class: "st-flow", role: "img", "aria-label": `${t("stRiverNow")(flowNum(flow))}. ${t("stRiverSizes")(flowNum(s.qm), flowNum(s.q5), flowNum(s.q50))}` },
      h("div", { class: "st-flow-track" }, h("i", { class: "st-flow-fill", style: `width:${pct(flow)}` }),
        ...[["qm", "stRiverTickM"], ["q5", "stRiverTick5"], ["q50", "stRiverTick50"]].map(([k, key]) =>
          h("span", { class: "st-flow-tick", style: `left:${pct(s[k])}`, title: `${t(key)}: ${flowNum(s[k])} m³/s` }, h("small", null, t(key))))));
  }
  function riverSection(f) {
    if (!f.muni || !ctx.riverStations || !ctx.riverFlow || !can("river")) return null;
    askRiver();
    const ix = st.river.index, head = h("h3", { id: "st-river-h" }, icon("river", 18), t("stRiverTitle"));
    const wrap = (...kids) => h("section", { class: "st-river", "aria-labelledby": "st-river-h" }, head, ...kids);
    if (ix === null || ix === undefined) return wrap(h("p", { class: "st-note" }, t("stRiverLoading")));
    if (ix === false) return wrap(h("p", { class: "st-note", role: "status" }, t("stRiverUnable")));
    const near = stationsNear(ix, st.pin.lat, st.pin.lon, 30000, 3);
    if (!near.length) return wrap(h("p", { class: "st-note" }, t("stRiverNone")));
    const s = near.find(x => x.id === st.river.pick) || near[0], got = flowFor(s.id);
    const others = near.filter(x => x.id !== s.id);
    const body = got.kind === "loading" ? [h("p", { class: "st-note" }, t("stRiverLoading"))]
      : got.kind !== "ok" || got.flow.flow === null ? [h("p", { class: "st-note", role: "status" }, t("stRiverUnable"))]
      : (() => { const fl = got.flow, b = flowBand(fl.flow, s), when = new Date(fl.time).toLocaleString(locale(L()), { weekday: "short", hour: "2-digit", minute: "2-digit" });
        return [h("p", { class: "st-river-say" }, fl.stale ? t("stRiverOld")(flowNum(fl.flow), when) : t("stRiverSay")(flowNum(fl.flow), when)),
          fl.stale ? null : flowMeter(fl.flow, s), fl.stale || !b ? null : h("p", { class: "st-river-band" }, stop(bandText(b, s))), riverLimitRow(savedHere(), s)]; })();
    return wrap(h("p", { class: "st-river-where" }, h("b", null, s.name), s.river ? ` · ${s.river}` : "", ` · ${t("stRiverAway")(fmtDist(s.d))}`), ...body,
      others.length ? h("div", { class: "st-row2" }, ...others.map(o => h("button", { type: "button", class: "st-chip", "data-key": `river:${o.id}`,
        onclick: () => { st.river.pick = o.id; renderHead(); } }, `${o.name} (${fmtDist(o.d)})`))) : null,
      h("p", { class: "st-note" }, `${t("stRiverNote")(s.river || s.name)} ${t("stRiverSizes")(flowNum(s.qm), flowNum(s.q5), flowNum(s.q50))} ${t("stRiverCredit")}`));
  }

  // ---- the person's own river limit for a saved place: one of NVE's sizes at a station, told once when the flow reaches it
  // The flow of those stations is asked for when the saved places are read, so the news can come without opening the place.
  function watchRivers() {
    if (!st.mine || !ctx.riverStations || !ctx.riverFlow || !can("river") || !st.mine.places.some(p => p.river)) return;
    askRiver();
    if (!st.river.index) return;                                          // the station list is on its way and calls back here
    for (const p of st.mine.places) if (p.river) flowFor(p.river.station);
    checkRiverLimits();
  }
  function checkRiverLimits() {
    if (!st.mine || !st.river.index) return;
    const marks = {}, told = [];
    for (const p of st.mine.places) {
      if (!p.river) continue;
      const s = st.river.index.stations.find(x => x.id === p.river.station), got = st.river.flows.get(p.river.station);
      if (!s || !got || got.kind !== "ok" || got.flow.flow === null || got.flow.stale) continue;   // an old or missing measurement decides nothing
      const over = reached(got.flow.flow, s, p.river.size), mark = over ? `${p.river.station}:${p.river.size}` : "under";
      marks[p.id] = mark;
      if (!over || seenOf(st.mine, "river", p.id) === mark) continue;
      const item = { id: p.id, src: "river", kind: "river", level: 0, flow: got.flow.flow, station: s, size: p.river.size, scope: "*" };
      st.news = st.news.filter(n => !(n.id === p.id && n.src === "river")).concat(item);
      told.push(`${p.name}. ${newsText(item)}`);
      ctx.sendAlert({ title: p.muniName ? `${p.name} · ${p.muniName}` : p.name, body: newsText(item) });
    }
    if (told.length) ctx.announce(`${t("stNews")}: ${told.join(" ")}`);
    const next = withSeen(st.mine, "river", marks);
    if (serialise(next) !== serialise(st.mine)) keepMine(next);
  }
  // under the flow of the station shown: which of NVE's sizes the person wants to hear about (a press on the chosen one clears it)
  function riverLimitRow(here, s) {
    if (!here) return h("p", { class: "st-note" }, t("stRiverSaveFirst"));
    const cur = here.river, chosen = cur && cur.station === s.id ? cur.size : null;
    const set = size => {
      const r = setRiverLimit(st.mine, here.id, s.id, size);
      if (r.error) return;
      keepMine(r.store);
      ctx.announce(size ? t("stRiverLimitSet")(t("stRiverSize")[size], s.name) : t("stRiverLimitOff"));
      checkRiverLimits(); renderHead(); focusKey(`river-limit:${size || chosen}`);
    };
    const other = cur && cur.station !== s.id ? st.river.index.stations.find(x => x.id === cur.station) : null;
    return h("div", { class: "st-limit-row" }, h("span", null, t("stRiverLimitAsk")),
      ...SIZES.map(z => h("button", { type: "button", class: "st-chip", "data-key": `river-limit:${z}`, "aria-pressed": String(chosen === z),
        onclick: () => set(chosen === z ? null : z) }, `${t("stRiverSize")[z]} (${flowNum(s[z])})`)),
      other ? h("span", { class: "st-note" }, t("stRiverLimitElse")(t("stRiverSize")[cur.size], other.name)) : null);
  }

  // ---- NVE's avalanche warning for the region the square lies in ---------------------------------------------------------
  // Same switch as snow depth (the lookup names the square). NVE's own level, name and text per day. A region NVE has not
  // assessed is said to be exactly that: it is never shown as no danger.
  function avalFor(lat, lon) {  // -> { kind: "off" | "loading" | "unable" | "ok", a }
    if (!st.snowOn || !ctx.avalanche || !can("avalanche")) return { kind: "off" };
    const c = cellOf(lat, lon);
    if (!c) return { kind: "unable" };
    const k = `${c.x},${c.y}`, have = st.aval.get(k);
    if (have && !due(have, 30)) return have;
    const waiting = again(have);
    st.aval.set(k, waiting);
    const read = doc => { const a = readAvalanche(doc); return a.ok ? { kind: "ok", a, at: Date.now() } : { kind: "unable", at: Date.now() }; };
    ctx.avalanche(c.x, c.y).then(read, () => ({ kind: "unable", at: Date.now() })).then(v => { st.aval.set(k, v); if (st.active) renderAll(); });
    return waiting;
  }
  // NVE's name for a level comes with its number in front ("3 Betydelig"); the number is written once
  const avalLevel = d => t("stAvalLevel")(d.level, (d.name || "").replace(/^\d\s*/, "").toLowerCase());
  function avalText(s) {
    if (s.kind === "loading") return t("stAvalLoading");
    if (s.kind !== "ok") return t("stAvalUnable");
    if (!s.a.region) return t("stAvalNoRegion");
    const today = avalancheToday(s.a);
    return today && assessed(today) ? stop(t("stAvalToday")(avalLevel(today), s.a.region.name)) : t("stAvalNotAssessed")(s.a.region.name);
  }
  const avalAnswer = f => { if (!f.muni) return null; const s = avalFor(st.pin.lat, st.pin.lon); if (s.kind === "off") return null;
    const today = s.kind === "ok" && s.a.region ? avalancheToday(s.a) : null, known = !!today && assessed(today);
    const short = known ? cap(avalLevel(today)) : s.kind === "loading" ? "…" : s.kind !== "ok" ? t("stShortUnknown") : s.a.region ? t("stShortAvalNone") : t("stShortNoRegion");
    return { cls: known ? `av${today.level}` : "unk", short, text: avalText(s), more: s.kind === "ok" && !!s.a.region }; };
  function avalSection(f) {
    if (!f.muni) return null;
    const s = avalFor(st.pin.lat, st.pin.lon);
    if (s.kind !== "ok" || !s.a.region) return null;                       // the answer row already says what is known
    return h("section", { class: "st-aval", "aria-labelledby": "st-aval-h" }, h("h3", { id: "st-aval-h" }, icon("aval", 18), t("stAvalTitle")(s.a.region.name)),
      h("ul", { class: "plain" }, ...s.a.days.map(d => h("li", { class: `st-aval-day ${assessed(d) ? `av${d.level}` : "unk"}` },
        h("span", { class: "st-ans-dot", "aria-hidden": "true" }),
        h("span", null, h("b", null, `${ctx.fmtDay(d.date, L())} `), assessed(d) ? avalLevel(d) : t("stAvalDayNone"),
          assessed(d) && d.main ? h("span", { class: "st-aval-main", lang: "nb" }, d.main) : null)))),
      h("p", { class: "st-note" }, t("stAvalNote"), " ", h("a", { href: "https://www.varsom.no/snoskred/varsling/", target: "_blank", rel: "noopener" }, t("stAvalWhole"), " ↗")));
  }

  // ---- the person's own snow limit for a saved place: told once when NVE's model reaches it ------------------------------
  function watchSnow() {  // the squares of the places that carry a snow limit, also when their rows are not on the screen
    if (!st.mine || !st.snowOn) return;
    for (const p of st.mine.places) if (p.snowLimit) snowFor(p.lat, p.lon);
  }
  function checkSnowLimits() {
    if (!st.mine || !st.snowOn) return;
    const marks = {}, told = [];
    for (const p of st.mine.places) {
      if (!p.snowLimit) continue;
      const c = cellOf(p.lat, p.lon), got = c && st.snow.get(`${c.x},${c.y}`);
      if (!got || got.kind !== "ok") continue;
      const over = firstOver(got.snow, p.snowLimit), mark = over ? `over:${p.snowLimit}` : "under";  // no date in the mark: being over is one piece of news
      marks[p.id] = mark;
      if (!over || seenOf(st.mine, "snow", p.id) === mark) continue;
      const item = { id: p.id, src: "snow", kind: "snow", level: 0, date: over.date, depth: over.depth, limit: p.snowLimit, ahead: over.ahead, scope: "*" };
      st.news = st.news.filter(n => !(n.id === p.id && n.src === "snow")).concat(item);
      told.push(`${p.name}. ${newsText(item)}`);
      ctx.sendAlert({ title: p.muniName ? `${p.name} · ${p.muniName}` : p.name, body: newsText(item) });
    }
    if (told.length) ctx.announce(`${t("stNews")}: ${told.join(" ")}`);
    const next = withSeen(st.mine, "snow", marks);
    if (serialise(next) !== serialise(st.mine)) keepMine(next);
  }
  function limitForm(here) {
    const inp = h("input", { type: "number", class: "st-input st-limit", "data-key": "snow-limit", min: String(SNOW_LIMIT_MIN), max: String(SNOW_LIMIT_MAX), step: "1", inputmode: "numeric",
      "aria-label": t("stLimitLabel") });
    inp.value = st.limitDraft && st.limitDraft.id === here.id ? st.limitDraft.value : here.snowLimit ? String(here.snowLimit) : "";
    inp.addEventListener("input", () => { st.limitDraft = { id: here.id, value: inp.value }; });
    const save = () => {
      const r = setSnowLimit(st.mine, here.id, inp.value.trim());
      if (r.error) { st.limitDraft = { id: here.id, value: inp.value }; st.msg = t("stLimitBad")(SNOW_LIMIT_MIN, SNOW_LIMIT_MAX); renderHead(); return; }
      keepMine(r.store); st.msg = null; st.limitDraft = null;
      ctx.announce(inp.value.trim() ? t("stLimitSet")(Number(inp.value.trim())) : t("stLimitOff"));
      checkSnowLimits(); renderAll();
    };
    inp.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); save(); } });
    return h("div", { class: "st-limit-row" }, h("span", null, t("stLimitBefore")), inp, h("span", null, t("stLimitAfter")),
      h("button", { type: "button", class: "st-chip", "data-key": "snow-limit-ok", onclick: save }, t("stMineSaveGo")),
      here.snowLimit ? h("span", { class: "st-note" }, t("stLimitNow")(here.snowLimit)) : null);
  }

  // ---- NVE's modelled snow depth for the square kilometre a place lies in (seNorge), today and the days ahead ----------
  // Off until the person turns it on, because looking a place up tells NVE which square it lies in (through the app's own
  // server; the name and the exact position are not sent). The numbers are NVE's, past days and forecast alike: the app
  // adds nothing and judges nothing, and says so when they cannot be had.
  const cm = v => (v > 0 && v < 0.5 ? t("stSnowTrace") : fmtNum(Math.round(v)));
  function snowFor(lat, lon) {  // -> { kind: "off" | "loading" | "unable" | "ok", snow, sum }
    if (!st.snowOn || !ctx.snow || !can("snow")) return { kind: "off" };
    const c = cellOf(lat, lon);
    if (!c) return { kind: "unable" };
    const k = `${c.x},${c.y}`, have = st.snow.get(k);
    if (have && !due(have, 30)) return have;
    const waiting = again(have);
    st.snow.set(k, waiting);
    const read = doc => { const r = readSnow(doc), sum = r.ok ? snowSummary(r) : null; return sum && sum.now ? { kind: "ok", snow: r, sum, at: Date.now() } : { kind: "unable", at: Date.now() }; };
    ctx.snow(c.x, c.y).then(read, () => ({ kind: "unable", at: Date.now() })).then(v => { st.snow.set(k, v); checkSnowLimits(); if (st.active) renderAll(); });
    return waiting;
  }
  function snowText(s) {
    if (s.kind === "loading") return t("stSnowLoading");
    if (s.kind !== "ok") return t("stSnowUnable");
    const u = s.sum, last = s.snow.days.filter(d => d.ahead && d.depth !== null).pop();
    const then = u.peak && u.peak.depth > u.now.depth + 0.5 ? `, ${t("stSnowUpTo")(cm(u.peak.depth), ctx.fmtDay(u.peak.date, L()))}`
      : last ? `, ${t("stSnowThen")(cm(last.depth), ctx.fmtDay(last.date, L()))}` : "";
    return stop(`${t("stSnowNow")(cm(u.now.depth))}${then}`);
  }
  function setSnow(on) {
    st.snowOn = on; ctx.snowChoice.write(on);
    ctx.announce(t(on ? "stSnowIsOn" : "stSnowIsOff"));
    renderAll();
  }
  const snowSwitch = () => (!ctx.snow || !can("snow") ? null : st.snowOn
    ? h("div", { class: "st-row2" }, h("button", { type: "button", class: "st-chip", "data-key": "snow-off", onclick: () => setSnow(false) }, t("stSnowOff")))
    : h("div", { class: "st-snow-ask" }, h("div", { class: "st-row2" }, h("button", { type: "button", class: "st-chip accent", "data-key": "snow-on", onclick: () => setSnow(true) }, t("stSnowOn"))),
      h("p", { class: "st-note" }, t("stSnowConsent"))));

  // the days as columns on one scale: lighter from today's forecast on, the value written on today and on the highest day ahead
  function snowStrip(s) {
    const days = s.snow.days.filter(d => d.depth !== null), top = Math.max(10, ...days.map(d => d.depth)), u = s.sum;
    const said = d => d.date === u.now.date || (u.peak && d.date === u.peak.date && u.peak.depth > u.now.depth + 0.5);
    return h("div", { class: "st-snow-bars", role: "img", "aria-label": snowText(s) }, ...days.map(d =>
      h("span", { class: `st-snow-col${d.ahead ? " ahead" : ""}${d.date === s.snow.today ? " today" : ""}`, title: `${ctx.fmtDay(d.date, L())}: ${cm(d.depth)} cm` },
        h("b", null, said(d) ? cm(d.depth) : ""), h("i", { style: `height:${Math.max(2, Math.round((d.depth / top) * 100))}%` }),
        h("small", null, String(Number(d.date.slice(8)))))));
  }
  function snowSection(f) {
    if (!f.muni || !ctx.snow || !can("snow")) return null;
    const s = snowFor(st.pin.lat, st.pin.lon), head = h("h3", { id: "st-snow-h" }, icon("snow", 18), t("stSnowTitle")), here = savedHere();
    if (s.kind === "off") return h("section", { class: "st-snow", "aria-labelledby": "st-snow-h" }, head, snowSwitch());
    if (s.kind !== "ok") return h("section", { class: "st-snow", "aria-labelledby": "st-snow-h" }, head, h("p", { class: "st-note", role: "status" }, snowText(s)), snowSwitch());
    const days = s.snow.days.filter(d => d.depth !== null);
    return h("section", { class: "st-snow", "aria-labelledby": "st-snow-h" }, head, h("p", { class: "st-snow-say" }, snowText(s)), snowStrip(s),
      h("p", { class: "st-snow-key" }, h("i", { class: "now" }), t("stSnowKeyNow"), h("i", { class: "ahead" }), t("stSnowKeyAhead")),
      h("details", { class: "st-snow-table" }, h("summary", null, t("stSnowTable")),
        h("table", null, h("thead", null, h("tr", null, h("th", null, t("stSnowDay")), h("th", null, t("stSnowDepth")), h("th", null, t("stSnowFresh")))),
          h("tbody", null, ...days.map(d => h("tr", { class: d.ahead ? "ahead" : "" }, h("td", null, `${ctx.fmtDay(d.date, L())}${d.ahead ? ` (${t("stSnowAhead")})` : ""}`),
            h("td", null, `${cm(d.depth)} cm`), h("td", null, d.fresh === null ? "–" : `${cm(d.fresh)} cm`)))))),
      here ? limitForm(here) : h("p", { class: "st-note" }, t("stLimitSaveFirst")),
      h("p", { class: "st-note" }, `${stop(t("stSnowNote")(s.snow.masl === null ? null : fmtNum(Math.round(s.snow.masl))))} ${t("stSnowCredit")}`), snowSwitch());
  }
  function snowAnswer(f) {
    if (!f.muni || !ctx.snow || !can("snow")) return null;
    if (!st.snowOn) return { cls: "off", short: t("stShortOff"), text: t("stSnowOffText"), more: true };   // the switch is in the section below
    const s = snowFor(st.pin.lat, st.pin.lon), u = s.kind === "ok" ? s.sum : null;
    const short = u ? `${cm(u.now.depth)} cm${u.peak && u.peak.depth > u.now.depth + 0.5 ? t("stShortSnowUp")(cm(u.peak.depth), ctx.fmtDay(u.peak.date, L()).replace(/[.]$/, "")) : ""}` : s.kind === "loading" ? "…" : t("stShortUnknown");
    return { cls: u ? "snow" : "unk", short, text: snowText(s), more: true };
  }

  // ---- the Meteorological Institute's danger warnings (snow, wind, rain, ice) ---------------------------------------
  // Read for the whole county straight from MET (main.js) and matched here to the pinned spot and to the saved places.
  // MET's own name, level, period and texts are shown; the app adds nothing to them. In the synthetic situation the
  // warnings are a labelled example, and every sentence about one says so.
  const isoDay = ms => { const d = new Date(ms); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const metKnown = () => !!(st.weather && st.weather.alerts);
  const metExample = () => !!st.weather && st.weather.kind === "example";
  const alertsFor = (lat, lon) => (metKnown() ? alertsAt(st.weather.alerts, lat, lon, Date.now()) : []);
  const metWhen = a => (a.from > Date.now() ? t("stMetFrom")(ctx.fmtDay(isoDay(a.from), L())) : a.to ? t("stMetNowTo")(ctx.fmtDay(isoDay(a.to), L())) : t("stMetNow"));
  // MET's own word for the event; the example file is in Norwegian only, so in English its event code (an English word) is used
  const metName = a => (metExample() && L() === "en" ? a.event : a.name || a.event);
  const metText = a => stop(`${metExample() ? `${t("synthetic")}: ` : ""}${t(metExample() ? "stMetLineEx" : "stMetLine")(cap(lvWord(a.level)), metName(a).toLowerCase(), metWhen(a))}`);
  const shortMark = s => { let x = 5381; for (let i = 0; i < s.length; i++) x = (Math.imul(x, 33) ^ s.charCodeAt(i)) >>> 0; return x.toString(36); };

  function askWeather() {
    if (!ctx.weather) return;
    const seq = ++st.wseq;  // two requests may be on their way (another language, another situation): only the latest counts
    const settle = w => { if (!st.active || seq !== st.wseq) return; st.weather = w; syncWeather(); renderAll(); };
    ctx.weather().then(settle, () => settle({ kind: "unable" }));
  }

  // A warning that newly covers a saved place is news, told once. `quiet`: places the person is looking at right now.
  function syncWeather(quiet = []) {
    if (!st.mine || !metKnown() || !st.mine.places.length) return;
    const sc = `met:${st.weather.kind}`, marks = {}, told = [];
    for (const p of st.mine.places) {
      const as = alertsFor(p.lat, p.lon).slice(0, 10), was = (seenOf(st.mine, sc, p.id) || "").split(",");  // ten marks fit in the store
      marks[p.id] = as.length ? as.map(a => shortMark(a.id)).join(",") : "none";
      const fresh = as.filter(a => !was.includes(shortMark(a.id)));
      if (!fresh.length || quiet.includes(p.id)) continue;
      const item = { id: p.id, src: "met", kind: "met", level: fresh[0].level, alert: fresh[0], scope: scope() };  // the highest level among the new ones
      st.news = st.news.filter(n => !(n.id === p.id && n.src === "met")).concat(item);
      told.push(`${p.name}. ${metText(item.alert)}`);
      ctx.sendAlert({ title: p.muniName ? `${p.name} · ${p.muniName}` : p.name, body: metText(item.alert) });
    }
    if (told.length) ctx.announce(`${t("stNews")}: ${told.join(" ")}`);
    const next = withSeen(st.mine, sc, marks);
    if (serialise(next) !== serialise(st.mine)) keepMine(next);
  }

  // under the list of places: where the weather warnings come from, and what it means when there are none or they cannot be had
  function metStatus() {
    const w = st.weather;
    if (!ctx.weather) return null;
    if (!w) return h("p", { class: "st-note" }, t("stMetLoading"));
    if (w.kind === "unable") return h("p", { class: "st-note st-met-unable", role: "status" }, t("stMetUnable"));
    if (w.kind === "example") return h("p", { class: "st-note" }, t("stMetExample"));
    const any = st.mine.places.some(p => alertsFor(p.lat, p.lon).length), at = new Date(w.at).toLocaleTimeString(locale(L()), { hour: "2-digit", minute: "2-digit" });
    return h("p", { class: "st-note" }, `${t(any ? "stMetSome" : "stMetNone")(at)}${ctx.scenario().kind === "archived" ? ` ${t("stMetNowNote")}` : ""}`);
  }

  function metAnswer(f) {
    if (!f.muni || !st.weather) return null;                              // the county's warnings are all that is read
    if (!metKnown()) return { cls: "unk", short: t("stShortUnknown"), text: t("stMetHereUnable") };
    const as = alertsFor(st.pin.lat, st.pin.lon);
    if (!as.length) return { cls: "clear", short: t("stShortMetNone"), text: t("stMetHereNone") };
    return { cls: `l${as[0].level}`, short: `${cap(lvWord(as[0].level))}: ${metName(as[0]).toLowerCase()}`, more: true,
      text: `${metText(as[0])}${as.length > 1 ? ` ${t("stMetMore")(as.length - 1)}` : ""}` };
  }

  // MET's own text for each warning that covers the spot, under the same plain headings as NVE's
  function metSection(f) {
    if (!f.muni || !metKnown()) return null;
    const as = alertsFor(st.pin.lat, st.pin.lon);
    if (!as.length) return null;
    const part = (label, text) => (text ? [h("h4", null, label), h("p", null, text)] : []);
    return h("section", { class: "st-met", "aria-labelledby": "st-met-h" }, h("h3", { id: "st-met-h" }, icon("met", 18), t("stMetTitle")),
      metExample() ? h("p", { class: "st-note" }, t("stMetExample")) : ctx.scenario().kind === "archived" ? h("p", { class: "st-note" }, t("stMetNowNote")) : null,
      ...as.map(a => h("details", { class: `st-met-item l${a.level}` },
        h("summary", null, h("i", { class: "st-met-dot", "aria-hidden": "true" }), h("b", null, metName(a)), ` · ${lvWord(a.level)} · ${metWhen(a)}`),
        a.area ? h("p", { class: "st-met-area" }, a.area) : null,
        ...part(t("stExSit"), a.description), ...part(t("stExCons"), a.consequences), ...part(t("stExAdvice"), a.instruction))),
      metExample() ? null : h("p", { class: "st-note" }, t("stMetCredit")));
  }

  // ---- my places: a few spots the person has saved under a name, kept in this browser only ---------------------------
  // The warning shown for a saved place is the one for its municipality in the situation on the screen. What is new since
  // the place was last shown is told once, here and (where the person has allowed it) as a system notification.
  const scope = () => ctx.scenario().slug || "none";
  const exampleMark = () => { const k = ctx.scenario().kind; return k === "synthetic" ? `${t("synthetic")} · ` : k === "archived" ? `${t("archived")} · ` : ""; };
  const exampleTag = () => { const k = ctx.scenario().kind; return k === "synthetic" || k === "archived" ? h("span", { class: "st-tag" }, t(k)) : null; };
  const stop = s => (s.endsWith(".") ? s : `${s}.`);
  const placeById = id => (st.mine ? st.mine.places.find(p => p.id === id) : null) || null;
  const savedHere = () => (st.pin && st.mine ? findNear(st.mine, st.pin.lat, st.pin.lon) : null);
  const statusesNow = () => Object.fromEntries(st.mine.places.map(p => [p.id, statusOf(p, ctx.feed())]));
  const known = s => s.kind === "now" || s.kind === "later" || s.kind === "clear";
  const goMine = p => place(p.lat, p.lon, { label: p.name, fly: true, mine: p.id });
  // News about a saved place is read at the place: it stays while the person is there and goes when they leave it.
  function leaveReading(next = null) {
    if (st.reading && st.reading !== next) st.news = st.news.filter(n => n.id !== st.reading);
    st.reading = next;
  }
  const focusKey = k => { const el = $("stand").querySelector(`[data-key="${k}"]`); if (el) { el.focus({ preventScroll: true }); if (el.select) el.select(); } };

  function keepMine(next) {
    st.mine = next;
    if (!ctx.placeStore.write(serialise(next))) st.msg = t("stMineErr").store;
  }

  const wasLevel = c => (c.was && c.was.startsWith("w:") ? Number(c.was.split(":")[1]) || 0 : 0);
  function newsText(c) {
    if (c.kind === "met") return metText(c.alert);
    if (c.kind === "river") return t("stNewsRiver")(flowNum(c.flow), c.station.name, t("stRiverSize")[c.size], flowNum(c.station[c.size]));
    if (c.kind === "snow") return t(c.ahead ? "stNewsSnowAhead" : "stNewsSnowNow")(cm(c.depth), c.limit, ctx.fmtDay(c.date, L()).replace(/[.]$/, ""));
    if (c.kind === "ended") return stop(t("stNewsEnded"));
    if (c.kind === "raised") return stop(t("stNewsRaised")(lvWord(c.level), lvWord(wasLevel(c))));
    const p = placeById(c.id), now = p ? statusOf(p, ctx.feed()) : null, phrase = now && (now.kind === "now" || now.kind === "later") ? warnPhrase(now)
      : t("stMineWarn")(cap(lvWord(c.level)), t("stHazWarn")(c.hazards), ctx.fmtDay(c.date, L()).replace(/[.]$/, ""));
    return stop(phrase);
  }

  function syncMine() {
    if (!st.mine) return;
    const sc = scope();
    st.news = st.news.filter(n => (n.scope === sc || n.scope === "*") && placeById(n.id));
    if (!st.mine.places.length) return;
    // Told: a warning that is new, one whose level has been raised, and one that has ended. A lowered level or a moved first
    // day is not told: in the situation read from NVE the days roll forward every night, and that alone would look like both.
    const now = statusesNow(), found = changesSince(st.mine, sc, now).filter(c => c.kind !== "moved" && c.kind !== "lowered");
    for (const c of found) {
      const p = placeById(c.id);
      st.news = st.news.filter(n => !(n.id === c.id && n.src === "nve")).concat({ ...c, src: "nve", scope: sc });
      ctx.sendAlert({ title: `${exampleMark()}${p.muniName ? `${p.name} · ${p.muniName}` : p.name}`, body: newsText(c) });
    }
    if (found.length) ctx.announce(`${t("stNews")}: ${found.map(c => `${placeById(c.id).name}. ${newsText(c)}`).join(" ")}`);
    const next = markSeen(st.mine, sc, now);
    if (serialise(next) !== serialise(st.mine)) keepMine(next);
    watchRivers(); watchSnow();
  }

  const newsLink = () => (st.news.length && st.mine && st.mine.places.length ? h("div", { class: "st-row2" },
    h("button", { type: "button", class: "st-chip accent", "data-key": "news-mine", onclick: () => api.home("mine") }, t("stNewsGo"))) : null);

  // With a pin down the news is a short block under the answer, one line per place; a press goes to the place. On the first
  // screen the same news is part of the list of places instead (mineBlock).
  function newsBlock() {
    if (!st.news.length || !st.pin) return null;
    return h("section", { class: "st-news", "aria-labelledby": "st-news-h" },
      h("div", { class: "st-news-head" }, h("h3", { id: "st-news-h" }, t("stNews")),
        h("button", { type: "button", class: "st-chip", "data-key": "news-close", onclick: () => { st.news = []; renderHead(); } }, t("stNewsClose"))),
      h("ul", { class: "plain" }, ...st.news.map(n => {
        const p = placeById(n.id);
        return h("li", null, h("button", { type: "button", class: `st-news-item l${n.level}`, "data-key": `news-go:${n.id}`, onclick: () => goMine(p) },
          h("span", { class: "st-ans-dot", "aria-hidden": "true" }), h("span", null, h("b", null, p.name), " ", n.src === "nve" ? exampleTag() : null, ` ${newsText(n)}`)));
      })));
  }

  // NVE's four levels as four steps: the lowest one is filled when nothing at yellow or above applies, none when it is not known
  function scaleBar(s) {
    const on = known(s) ? Math.max(1, s.level) : 0;
    return h("span", { class: `st-scale${on ? "" : " unk"}`, role: "img", "aria-label": on ? t("stMineScale")(on) : t("stMineUnknown") },
      ...[1, 2, 3, 4].map(i => h("i", { class: i <= on ? `on l${on}` : "" })));
  }
  // "Yellow flood warning from Thursday, orange Friday": the level and the hazards of the first warned day, then the highest
  // level with its own day. (Naming the highest level beside every hazard and the first day would say more than NVE does.)
  function warnPhrase(s) {
    const first = s.days.find(d => d.level >= 2), top = s.days.reduce((a, d) => (d.level > a.level ? d : a), first), day = d => ctx.fmtDay(d.date, L()).replace(/[.]$/, "");
    return `${t("stMineWarn")(cap(lvWord(first.level)), t("stHazWarn")(first.hazards), day(first))}${top.level > first.level ? t("stMineThen")(lvWord(top.level), day(top)) : ""}`;
  }
  const mineLine = s => (s.kind === "now" || s.kind === "later" ? warnPhrase(s) : s.kind === "clear" ? t("stMineClear") : t("stMineUnknown"));

  function alertsLine() {
    const s = ctx.alertState();
    if (s === "default") return h("div", { class: "st-row2" }, h("button", { type: "button", class: "st-chip accent", "data-key": "alerts-on",
      onclick: async () => { await ctx.askAlerts(); renderHead(); } }, t("stAlertsOn")));
    return h("p", { class: "st-note" }, t(s === "granted" ? "stAlertsGranted" : s === "denied" ? "stAlertsDenied" : "stAlertsNone"));
  }

  // On the first screen: every saved place with its level and one line. With a pin down: a row of buttons to move between them.
  function mineBlock() {
    if (!st.mine) return null;
    const ps = st.mine.places;
    const head = st.pin ? h("h3", { id: "st-mine-h" }, t("stMineGo")) : null;  // on the start of the tab its heading is the panel's own
    if (!ps.length) return st.pin ? null : h("section", { class: "st-mine", "aria-labelledby": "st-h" }, h("p", { class: "st-hint" }, t("stMineHint")),
      h("div", { class: "st-row2" }, h("button", { type: "button", class: "st-chip accent", "data-key": "find-place", onclick: () => api.home("place") }, t("stMineFind"))));
    const now = statusesNow(), here = savedHere(), newsOf = (id, src) => st.news.find(n => n.id === id && n.src === src) || null;
    const isNew = id => st.news.some(n => n.id === id), met = Object.fromEntries(ps.map(p => [p.id, alertsFor(p.lat, p.lon)]));
    const worst = p => Math.max(now[p.id].level, met[p.id].length ? met[p.id][0].level : 0);
    const sorted = byConcern(ps, now).sort((a, b) => isNew(b.id) - isNew(a.id) || worst(b) - worst(a));  // the sort keeps the order within each group
    if (st.pin) return h("section", { class: "st-mine compact", "aria-labelledby": "st-mine-h" }, head,
      h("div", { class: "st-row2" }, ...sorted.map(p => h("button", { type: "button", class: `st-chip st-mine-chip l${now[p.id].level}${known(now[p.id]) ? "" : " unk"}`, "data-key": `mine:${p.id}`,
        "aria-pressed": String(!!here && here.id === p.id), onclick: () => goMine(p) }, h("span", { class: "st-ans-dot", "aria-hidden": "true" }), p.name)),
        h("button", { type: "button", class: "st-chip accent", "data-key": "mine-all", onclick: () => api.home("mine") }, t("stMineAll"))));
    return h("section", { class: "st-mine", "aria-labelledby": "st-h" },
      h("ul", { class: "plain st-mine-list" }, ...sorted.map(p => { const s = now[p.id], n = newsOf(p.id, "nve"), as = met[p.id];
        return h("li", null, h("button", { type: "button", class: `st-mine-row l${s.level}${known(s) ? "" : " unk"}${isNew(p.id) ? " new" : ""}`, "data-key": `mine:${p.id}`, onclick: () => goMine(p) },
          scaleBar(s), h("span", { class: "st-mine-top" }, h("b", null, p.name), p.muniName ? h("span", { class: "st-mine-muni" }, p.muniName) : null,
            isNew(p.id) ? h("span", { class: "st-new" }, t("stNewTag")) : null),
          h("span", { class: "st-mine-line" }, icon("warn", 15), h("span", null, ...(n ? (exampleTag() ? [exampleTag(), " ", newsText(n)] : [newsText(n)]) : [mineLine(s)]))),
          as.length ? h("span", { class: `st-mine-line met l${as[0].level}` }, icon("met", 15),
            h("span", null, `${metText(as[0])}${as.length > 1 ? ` ${t("stMetMore")(as.length - 1)}` : ""}`)) : null,
          st.snowOn && ctx.snow && can("snow") ? h("span", { class: "st-mine-line snow" }, icon("snow", 15), h("span", null, snowText(snowFor(p.lat, p.lon)))) : null,
          ...st.news.filter(x => x.id === p.id && (x.src === "snow" || x.src === "river")).map(x =>
            h("span", { class: "st-mine-line limit" }, icon(x.src, 15), h("span", null, newsText(x)))))); })),
      metStatus(), snowSwitch(), alertsLine(),
      h("details", { class: "st-fine" }, h("summary", null, t("stFine")),
        st.snowOn && ctx.snow && can("snow") ? h("p", { class: "st-note" }, t("stSnowListNote")) : null,
        h("p", { class: "st-note" }, t(st.snowOn && ctx.snow && can("snow") ? "stMinePrivacySnow" : "stMinePrivacy"))));
  }

  function finishNaming(f) {
    const n = st.naming;
    if (!n) return;
    const refuse = msg => { n.error = msg; syncAnswer(); focusKey("mine-name"); };
    const E = t("stMineErr");
    if (n.mode === "rename") {
      const r = renamePlace(st.mine, n.id, n.name);
      if (r.error) return refuse(r.error === "name" ? E.name : E.missing);
      keepMine(r.store);
    } else {
      const r = addPlace(st.mine, { name: n.name, lat: st.pin.lat, lon: st.pin.lon, muni: f.muni && f.muni.id, muniName: f.muni && f.muni.name }, new Date().toISOString());
      if (r.error) return refuse(r.error === "duplicate" ? E.duplicate(r.place.name) : r.error === "full" ? E.full(MAX_PLACES) : E[r.error] || E.position);
      // the person is looking at this place now, so what it shows counts as seen
      keepMine(markSeen(r.store, scope(), { [r.place.id]: statusOf(r.place, ctx.feed()) }));
      syncWeather([r.place.id]);
    }
    const saved = savedHere();
    st.naming = null;
    if (saved) { st.pin.label = saved.name; st.pin.key = null; ctx.announce(t("stMineSaved")(saved.name)); }
    applyMap(); renderAll();
  }

  // under the short answer: save the spot, or (when it is saved) its name with the ways to change or remove it
  function saveRow(f) {
    if (!st.mine || !f.muni) return null;
    const here = savedHere(), n = st.naming, quit = () => { st.naming = null; syncAnswer(); };
    if (n && n.mode === "remove" && here) return h("div", { class: "st-save" }, h("span", { class: "st-saved" }, t("stMineRemoveAsk")(here.name)),
      h("span", { class: "st-row2" },
        h("button", { type: "button", class: "st-chip accent", "data-key": "mine-remove-yes", onclick: () => {
          keepMine(removePlace(st.mine, here.id)); st.naming = null; st.news = st.news.filter(x => x.id !== here.id);
          ctx.announce(t("stMineRemoved")(here.name)); applyMap(); renderAll(); } }, t("stMineRemoveYes")),
        h("button", { type: "button", class: "st-chip", "data-key": "mine-cancel", onclick: quit }, t("stMineCancel"))));
    if (n && n.mode !== "remove") {
      const inp = h("input", { type: "text", class: "st-input", "data-key": "mine-name", maxlength: String(NAME_MAX), autocomplete: "off", enterkeyhint: "done",
        placeholder: t("stMineName"), "aria-label": t("stMineName") });
      inp.value = n.name;
      inp.addEventListener("input", () => { n.name = inp.value; });
      inp.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); finishNaming(f); } else if (e.key === "Escape") { e.preventDefault(); quit(); } });
      return h("div", { class: "st-save" }, h("div", { class: "st-save-form" }, inp,
        h("button", { type: "button", class: "st-chip accent", "data-key": "mine-ok", onclick: () => finishNaming(f) }, t("stMineSaveGo")),
        h("button", { type: "button", class: "st-chip", "data-key": "mine-cancel", onclick: quit }, t("stMineCancel"))),
        n.error ? h("p", { class: "st-msg", role: "alert" }, n.error) : null);
    }
    const share = h("button", { type: "button", class: "st-chip", "data-key": "share", onclick: async () => {
      const r = await ctx.share({ lat: st.pin.lat, lon: st.pin.lon, name: here ? here.name : st.pin.label || f.muni.name });
      if (r === "cancelled") return;
      st.msg = r === "shared" ? null : r === "copied" ? t("stShareCopied") : t("stShareManual")(r);
      renderHead();
    } }, t("stShare"));
    const ask = (mode, name) => () => { st.naming = { mode, id: here ? here.id : null, name, error: null }; syncAnswer(); focusKey(mode === "remove" ? "mine-cancel" : "mine-name"); };
    if (here) return h("div", { class: "st-save" }, h("span", { class: "st-saved" }, t("stMineSaved")(here.name)),
      h("span", { class: "st-row2" },
        h("button", { type: "button", class: "st-chip", "data-key": "mine-rename", onclick: ask("rename", here.name) }, t("stMineRename")),
        h("button", { type: "button", class: "st-chip", "data-key": "mine-remove", onclick: ask("remove", here.name) }, t("stMineRemove")),
        ctx.share ? share : null));
    return h("div", { class: "st-save" }, h("span", { class: "st-row2" }, h("button", { type: "button", class: "st-chip accent", "data-key": "mine-save",
      onclick: ask("save", st.pin.label || f.muni.name) }, t("stMineSave")), ctx.share ? share : null));
  }

  // on the map: a named dot for every saved place except the one the pin stands on
  const mineMarkers = () => { if (!st.mine) return []; const here = savedHere();
    return st.mine.places.filter(p => !here || p.id !== here.id).map(p => { const s = statusOf(p, ctx.feed()); return { id: p.id, lat: p.lat, lon: p.lon, name: p.name, level: s.level, unk: !known(s) }; }); };

  // ---- finding a place: the bundled place list, coordinates, the device position, or a tap on the map ---------------
  function finder() {
    const list = h("ul", { class: "st-results plain", id: "st-results", role: "listbox", "aria-label": t("stFindResults"), hidden: true });
    const inp = h("input", { type: "search", class: "st-input st-find", "data-key": "find", autocomplete: "off", spellcheck: "false", enterkeyhint: "search",
      placeholder: t("stFind"), "aria-label": t("stFind"), "aria-controls": "st-results" });
    inp.value = st.query;
    const pick = (lat, lon, label) => { st.query = ""; place(lat, lon, { label, fly: true }); };
    const row = (main, sub, go) => h("li", { role: "option" }, h("button", { type: "button", class: "st-result", onclick: go },
      h("b", null, main), sub ? h("span", null, sub) : null));
    const fill = () => {
      const v = inp.value, rows = [], c = parseStand(v);
      st.query = v;
      if (c && c.lat !== undefined) rows.push(row(`${c.lat}, ${c.lon}`, t("stCoords"), () => pick(c.lat, c.lon, null)));
      else if (v.trim().length >= 2) {
        if (st.places === null) rows.push(h("li", { class: "st-msg" }, t("stFindDown")));
        else if (st.places) {
          const hits = search(st.places, v, 6);
          for (const r of hits) {
            const m = muniProps(r.municipality_id), kind = typeLabel(st.places, r.type, L());
            rows.push(row(r.name, r.type === "kommune" || !m ? kind : `${kind} · ${m.name}`, () => pick(r.lat, r.lon, r.name)));
          }
          if (!hits.length) rows.push(h("li", { class: "st-hint" }, t("stFindNone")));
        }
      }
      list.replaceChildren(...rows); list.hidden = !rows.length;
    };
    inp.addEventListener("input", fill);
    inp.addEventListener("keydown", e => {
      const first = list.querySelector("button");
      if (e.key === "Enter") { e.preventDefault(); if (first) first.click(); }
      else if (e.key === "ArrowDown" && first) { e.preventDefault(); first.focus(); }
    });
    list.addEventListener("keydown", e => {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      const bs = [...list.querySelectorAll("button")], i = bs.indexOf(document.activeElement);
      e.preventDefault();
      if (e.key === "ArrowUp" && i <= 0) inp.focus(); else (bs[i + (e.key === "ArrowDown" ? 1 : -1)] || bs[i]).focus();
    });
    fill();
    const quick = h("div", { class: "st-presets", role: "group", "aria-label": t("stPlaces") },
      geoOk() ? h("button", { type: "button", class: "st-chip accent", "data-key": "geo", onclick: useMine }, t("stUseMine")) : null,
      ...Object.entries(PRESETS).map(([k, p]) => h("button", { type: "button", class: "st-chip", "data-key": `pre:${k}`,
        "aria-pressed": String(!!st.pin && st.pin.key === k), onclick: () => place(p.lat, p.lon, { key: k, bearing: p.bearing, fly: true }) }, p[L()])));
    return h("div", { class: "st-finder" }, inp, list, quick);
  }

  function useMine() {
    st.msg = t("stLocating"); renderHead();
    navigator.geolocation.getCurrentPosition(pos => { place(pos.coords.latitude, pos.coords.longitude, { label: t("stMyPos"), fly: true }); },
      err => { st.msg = err && err.code === 1 ? t("stGeoDenied") : t("stGeoFail"); renderHead(); },
      { enableHighAccuracy: false, timeout: 12000, maximumAge: 60000 });
  }

  // ---- flood: the verdict for this spot and the flood size to draw --------------------------------------------------
  function renderBody() {
    const b = $("st-b"), f = st.busy ? null : st.facts;  // while a new spot loads, the earlier spot's facts are not shown under it
    if (!st.pin || !f) { b.replaceChildren(); return; }
    b.replaceChildren(floodSection(f), slideSection(),
      h("p", { class: "st-note st-privacy" }, t("stPrivacy")), h("p", { class: "st-note st-terrain" }, t("terrainNote")));
  }

  function floodSection(f) {
    if (!f.muni) return h("section", { class: "st-sec" }, h("h3", null, t("stZones")), h("p", { class: "st-hint" }, t("stZonesOutside")));
    const avail = availablePeriods(Z(f));
    return h("section", { class: "st-sec st-flood", "aria-labelledby": "st-z-h" }, h("h3", { id: "st-z-h" }, icon("flood", 18), t("stZones")),
      verdict(f, avail),
      avail.length ? chooser(avail, f) : null,
      h("label", { class: "st-tog" }, h("input", { type: "checkbox", "data-key": "flomakt", checked: st.flomakt,
        onchange: e => setPurple(e.target.checked) }),
      h("span", null, t("stFlomakt"))),
      st.flomakt ? h("p", { class: "st-note" }, t("stFlomaktNote")) : null,
      h("p", { class: "st-note" }, t("stZoneNote")));
  }

  // one plain sentence about this spot for the chosen flood size; never "safe"
  function verdict(f, avail) {
    const y = st.step, z = floodVerdict(Z(f), y);
    if (!z) {
      const kinds = ZONE_PERIODS.map(p => Z(f).periods[p].kind);
      const txt = avail.length ? t("stVPick") : kinds.every(k => k === "unavailable") ? t("stUnavailable") : kinds.every(k => k === "unknown") ? t("stUnknownZones") : t("stEmpty");
      return h("div", { class: "st-verdict none" }, h("p", null, txt));
    }
    if (z.kind === "inside") return h("div", { class: "st-verdict in" }, h("p", null, h("b", null, insideText(z))));
    if (z.kind === "outside") return h("div", { class: "st-verdict out" }, h("p", null, h("b", null, t("stVOutside")(y, tail())), " ",
      z.far ? t("stFar")(fmtDist(15000)) : t("stNearest")(fmtDist(z.d), dirWord(z.bearing))),
    z.at && sm ? h("button", { type: "button", class: "st-chip", "data-key": "nearest", onclick: () => sm.lookAt(z.at[1], z.at[0], padding()) }, t("stShowNearest")) : null,
    h("p", { class: "st-caveat" }, t("stNotSafe")));
    const txt = z.kind === "empty" ? [t("stEmpty"), z.near ? ` ${t("stNearElsewhere")(fmtDist(z.near.d), dirWord(z.near.bearing))}` : null]
      : z.kind === "unavailable" ? t("stUnavailable") : t("stUnknownZones");
    return h("div", { class: "st-verdict none" }, h("p", null, txt));
  }

  function chooser(avail, f) {
    // the lake levels and the 2023 peak belong to NVE's calculation for today's climate
    const mj = ctx.mjosa(), lake = !st.climate && mj && (mj.municipalities || []).includes(f.muni.id) ? mj : null;
    const has2 = [availablePeriods(f.zones).length > 0, availablePeriods(f.climate).length > 0];
    const variant = has2[1] ? h("div", { class: "st-variant", role: "group", "aria-label": t("stClimate") },
      h("button", { type: "button", class: "st-chip", "data-key": "var:0", "aria-pressed": String(!st.climate), disabled: !has2[0], onclick: () => setClimate(false) }, t("stClimateToday")),
      h("button", { type: "button", class: "st-chip", "data-key": "var:1", "aria-pressed": String(st.climate), onclick: () => setClimate(true) }, t("stClimateFuture"))) : null;
    const lv = lake ? lake.statistical_levels_nn2000 || {} : {}, peak = lake && lake.hans_2023_peak;
    const fmtM = v => v.toLocaleString(locale(L()), { minimumFractionDigits: 1, maximumFractionDigits: 2 });
    const rows = [];
    ZONE_PERIODS.forEach((y, i) => {
      const has = typeof lv[String(y)] === "number", ok = avail.includes(y);
      const own = Z(f).periods[y];
      const where = !ok || !own ? null : own.kind === "inside" ? t("stRowIn") : own.kind === "outside" ? (own.far ? t("stRowFar") : t("stRowOut")(fmtDist(own.d))) : null;
      rows.push(h("li", null, h("button", { type: "button", class: "st-step", "data-key": `step:${y}`, "aria-pressed": String(st.step === y), disabled: !ok, onclick: () => setStep(y) },
        h("span", { class: "sw st-sw", style: `background:${ZONE_HEX[y]}` }),
        h("span", { class: "st-sname" }, `${t("zone")(y)}${tail()}`, h("small", null, ok ? t("stChance")(fmtChance(y)) : t("stNoMap")),
          where ? h("small", { class: `st-where ${own.kind}` }, where) : null),
        has && ok ? h("span", { class: "st-slake" }, t("stLake")(fmtM(lv[String(y)]))) : null)));
      const nextY = ZONE_PERIODS[i + 1];
      if (peak && typeof peak.nn2000 === "number" && has && nextY && typeof lv[String(nextY)] === "number"
        && peak.nn2000 > lv[String(y)] && peak.nn2000 < lv[String(nextY)]) {
        rows.push(h("li", { class: "st-peak" }, h("b", null, t("stPeak")(fmtM(peak.nn2000))), h("span", null, t("stPeakNote"))));
      }
    });
    return h("div", { class: "st-chooser" },
      h("p", { class: "st-pick", id: "st-s-h" }, t("stPick")),
      variant, variant ? h("p", { class: "st-note" }, t("stClimateNote"), !has2[0] ? ` ${t("stClimateOnly")}` : "") : null,
      h("ol", { class: "st-steps plain", "aria-labelledby": "st-s-h" }, ...rows),
      st.step ? h("p", { class: "st-note" }, t("stChanceNote")(st.step, fmtChance(st.step))) : null,
      sm ? h("p", { class: "st-key" }, t("stWaterKey")) : null,
      sm ? h("p", { class: "st-key" }, h("span", { class: "sw st-sw", style: `background:${BUILDING_HEX.wet[20]}` }), t("stBldKey")) : null,
      st.step ? h("button", { type: "button", class: "st-chip", "data-key": "hide", onclick: () => setStep(0) }, t("stHide")) : null,
      lake ? h("p", { class: "st-note" }, t("stLakeNote")) : null);
  }

  function setStep(y) {
    st.step = y; st.hidden = !y;
    if (sm && st.facts) sm.setStep(y, availablePeriods(Z(st.facts)));
    renderBody(); renderControls(); syncAnswer();
    const key = `step:${y}`, el = document.activeElement === document.body ? $("stand").querySelector(`[data-key="${key}"]`) : null;
    if (el) el.focus({ preventScroll: true });
    ctx.changed();
    ctx.announce(y ? summaryText() : t("stHide"));
  }

  // today's climate or NVE's calculation with a climate surcharge: another set of areas, the same flood sizes
  function setClimate(on) {
    const f = st.facts;
    if (!f || on === st.climate || !availablePeriods(on ? f.climate : f.zones).length) return;
    st.climate = on; st.climateChosen = true;
    const avail = availablePeriods(Z(f));
    if (!st.hidden && !avail.includes(st.step)) st.step = avail[0] || 0;
    if (sm) { sm.setZones(Z(f).geo); sm.setStep(st.step, avail); }
    renderBody(); renderControls(); syncAnswer();
    ctx.changed();
    ctx.announce(summaryText());
  }

  function slideSection() {
    const sl = st.slides, on = ctx.slide();
    const tog = (k, sw, label) => h("label", { class: "st-tog" }, h("input", { type: "checkbox", "data-key": `sl:${k}`, checked: on[k],
      onchange: e => ctx.setSlide(k, e.target.checked) }), sw, h("span", null, label));
    const kids = [h("h3", { id: "st-l-h" }, icon("slide", 18), t("stSlides"))];
    if (sl === null) kids.push(h("p", { class: "st-msg" }, t("slidesUnreadable")));
    else if (sl) {
      const near = slidesNear(sl, st.pin.lat, st.pin.lon);
      const kinds = Object.entries(near[5000].kinds).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${t("slideKind")[k] || sl.kinds[k]} ${n}`).join(", ");
      kids.push(h("ul", { class: "st-zones plain" },
        h("li", { class: "st-zone" }, h("span", { class: "st-ztxt" }, t("stSlidesNear")(1, near[1000].n, near[1000].latest))),
        h("li", { class: "st-zone" }, h("span", { class: "st-ztxt" }, t("stSlidesNear")(5, near[5000].n, near[5000].latest), kinds ? ` (${kinds})` : null))));
    }
    kids.push(h("div", { class: "st-togs", role: "group", "aria-label": t("slideLayers") },
      tog("akt", h("span", { class: "sw st-sw", style: "background:#732600" }), t("aktLayer")),
      tog("events", h("span", { class: "sw st-sw dot", style: `background:${SLIDE_HEX}` }), t("slideEvents"))),
      h("p", { class: "st-note" }, t("slideNote")));
    return h("section", { class: "st-sec st-slides", "aria-labelledby": "st-l-h" }, ...kids);
  }

  // ---- "Around you" ---------------------------------------------------------------------------------------------------
  function renderDial() {
    const box = $("st-dial"), feed = ctx.feed(), kind = feedKind(feed);
    if (!st.pin || !st.munis) { box.hidden = true; box.replaceChildren(); memo.dial = ""; return; }
    box.hidden = false;
    const f = st.facts, R = st.radius * 1000;
    // the dial is the costly part of the panel (every outline nearby is projected); it is rebuilt only when what it shows changes
    const sig = `${st.pin.lat},${st.pin.lon}|${st.day}|${st.radius}|${L()}|${kind}|${f && f.muni ? f.muni.id : ""}|${$("stand").clientWidth < 760}`;
    if (memo.feed === feed && memo.dial === sig && box.firstChild) return;
    const levels = levelsOnDay(feed, st.day);
    const items = aroundNow(R);
    memo.dial = sig;
    const model = dialNow(levels, R);
    const W = 320, C = W / 2, DR = 116, sc = DR / R;
    const X = x => C + x * sc, Y = y => C - y * sc;
    const g = svg("svg", { viewBox: `0 0 ${W} ${W}`, class: "st-svg", role: "img", "aria-label": dialLabel(items, kind) });
    const defs = svg("defs"), clip = svg("clipPath", { id: "st-clip" });
    clip.append(svg("circle", { cx: C, cy: C, r: DR }));
    defs.append(clip); g.append(defs);
    g.append(svg("circle", { cx: C, cy: C, r: DR + 14, class: "dl-bg" }));
    const shapesG = svg("g", { "clip-path": "url(#st-clip)" });
    const ordered = [...model.shapes].sort((a, b) => a.level - b.level);
    const minStep = 0.7 / sc;
    for (const s of ordered) {
      let d = "";
      for (const ring of s.rings.flat(1)) {
        let last = null, n = 0;
        for (let i = 0; i < ring.length; i++) {
          const p = ring[i];
          if (last && i < ring.length - 1 && Math.hypot(p[0] - last[0], p[1] - last[1]) < minStep) continue;
          d += `${n++ ? "L" : "M"}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`; last = p;
        }
        d += "Z";
      }
      shapesG.append(svg("path", { d, "fill-rule": "evenodd", class: `dl-muni${s.level ? ` l${s.level}` : ""}${s.inside ? " here" : ""}` }));
    }
    g.append(shapesG);
    for (const r of RINGS[st.radius]) {
      g.append(svg("circle", { cx: C, cy: C, r: r * 1000 * sc, class: "dl-ring" }));
      g.append(svg("text", { x: C + r * 1000 * sc * 0.7071 + 2, y: C + r * 1000 * sc * 0.7071 + 11, class: "dl-ringtxt" }, `${r} km`));
    }
    for (let a = 0; a < 360; a += 15) {
      const major = a % 90 === 0, r0 = DR + 14, r1 = r0 + (major ? 9 : a % 45 === 0 ? 6 : 3), rad = a * Math.PI / 180;
      g.append(svg("line", { x1: C + r0 * Math.sin(rad), y1: C - r0 * Math.cos(rad), x2: C + r1 * Math.sin(rad), y2: C - r1 * Math.cos(rad), class: major ? "dl-tick maj" : "dl-tick" }));
    }
    CARD[L()].forEach((c, i) => {
      const rad = i * Math.PI / 2, r = DR + 14 + 20;
      g.append(svg("text", { x: C + r * Math.sin(rad), y: C - r * Math.cos(rad) + 4, class: i === 0 ? "dl-card n" : "dl-card", "text-anchor": "middle" }, c));
    });
    for (const arc of [...model.arcs].sort((a, b) => a.level - b.level)) {
      const span = Math.min(359.9, arc.to - arc.from), r = DR + 14;
      const pt = a => [C + r * Math.sin(a * Math.PI / 180), C - r * Math.cos(a * Math.PI / 180)];
      const [x0, y0] = pt(arc.from), [x1, y1] = pt(arc.from + span);
      g.append(svg("path", { d: `M${x0.toFixed(1)} ${y0.toFixed(1)}A${r} ${r} 0 ${span > 180 ? 1 : 0} 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`, class: `dl-arc l${arc.level}` }));
    }
    placePills(g, items, X, Y, DR, C, st.pin);
    g.append(svg("circle", { cx: C, cy: C, r: 9, class: "dl-pin-halo" }), svg("circle", { cx: C, cy: C, r: 4.5, class: "dl-pin" }));
    const radius = h("div", { class: "st-radius", role: "group", "aria-label": t("stRadius") }, ...RADII_KM.map(r => h("button", { type: "button", class: "st-chip",
      "data-key": `rad:${r}`, "aria-pressed": String(st.radius === r), onclick: () => { st.radius = r; renderDial(); } }, `${r} km`)));
    const list = dialList(items, kind, f);
    box.replaceChildren(h("h3", { id: "st-d-h" }, t("stAround")), radius, h("div", { class: "st-dialwrap" }, g), list);
    box.setAttribute("aria-labelledby", "st-d-h");
  }

  function dialLabel(items, kind) {
    if (kind !== "approved") return `${t("stAround")}: ${t("stDialNoColours")}`;
    return `${t("stAround")}, ${st.radius} km: ${items.length ? items.slice(0, 6).map(i => itemText(i)).join("; ") : t("stAroundNone")(st.radius, ctx.fmtDayLong(st.day, L()))}`;
  }

  function itemText(i) {
    const hz = i.hazards.map(x => ctx.hz(x).toLowerCase()).join(", ");
    return `${cap(lvWord(i.level))} (${i.level}): ${i.name} · ${hz}, ${i.inside ? t("stHere") : `${fmtDist(i.d)} ${dirWord(i.bearing)}`}`;
  }

  function dialList(items, kind, f) {
    if (kind !== "approved") return h("p", { class: "st-none", role: "status" }, t("stDialNoColours"));
    if (!items.length) return h("p", { class: "st-none" }, t("stAroundNone")(st.radius, ctx.fmtDayLong(st.day, L())));
    return h("ol", { class: "st-list plain", "aria-label": t("stAround") }, ...items.map(i => h("li", null,
      h("span", { class: `day l${i.level}` }, h("span", { class: "lv" }, `${cap(lvWord(i.level))} (${i.level})`)),
      " ", i.inside ? h("b", null, i.name) : h("button", { type: "button", class: "st-go", "data-key": `go:${i.id}`, title: t("stGoThere")(i.name),
        "aria-label": t("stGoThere")(i.name), onclick: () => goTo(i.id) }, i.name), ` · ${i.hazards.map(x => ctx.hz(x).toLowerCase()).join(", ")}, `, i.inside ? t("stHere") : `${fmtDist(i.d)} ${dirWord(i.bearing)}`)));
  }

  // move the pin to a warned municipality nearby, to read its warning
  function goTo(id) { const p = muniProps(id); if (p) place(p.center[1], p.center[0], { label: p.name, fly: true }); }

  function placePills(g, items, X, Y, DR, C, pin) {
    const max = $("stand").clientWidth < 760 ? 4 : 6, placed = [{ x: C - 26, y: C - 12, w: 52, h: 24 }];
    let n = 0;
    for (const it of items) {
      if (n >= max) break;
      const label = `${it.name} · ${lvWord(it.level)}`, w = label.length * 5.7 + 14, hh = 17;
      let cx, cy;
      if (it.inside) { cx = C; cy = C + 22; } else { const [px, py] = project(pin.lat, pin.lon, it.point[1], it.point[0]); cx = X(px); cy = Y(py); }
      const cands = [[cx, cy], [cx, cy - 20], [cx, cy + 20]];
      for (const [x, y] of [...cands, ...[1, 2, 3].flatMap(k => [[cx - k * 30, cy], [cx + k * 30, cy]])]) {
        const box = { x: x - w / 2, y: y - hh / 2, w, h: hh };
        const inside = [[box.x, box.y], [box.x + w, box.y], [box.x, box.y + hh], [box.x + w, box.y + hh]].every(([px, py]) => Math.hypot(px - C, py - C) <= DR - 2);
        if (!inside || placed.some(p => box.x < p.x + p.w + 3 && box.x + w > p.x - 3 && box.y < p.y + p.h + 3 && box.y + hh > p.y - 3)) continue;
        placed.push(box); n++;
        g.append(svg("rect", { x: box.x, y: box.y, width: w, height: hh, rx: 8.5, class: `dl-pill l${it.level}` }),
          svg("text", { x, y: y + 4, "text-anchor": "middle", class: "dl-pilltxt" }, label));
        break;
      }
    }
  }

  return api;
}
