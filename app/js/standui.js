// "Stand here" ("Stå her"): where you stand, what the feed says about that municipality, NVE flood zones, and the "Around you" dial.
// The position stays in this page: it is not stored, not sent, and not written to the address unless the link already had it.
import { h, prefersReducedMotion, SLIDE_HEX, ZONE_HEX, ZONE_PERIODS, locale } from "./util.js";
import { loadMunis } from "./mapview.js";
import { createStandMap } from "./standmap.js";
import { PRESETS, RADII_KM, around, defaultDay, dialModel, feedDays, feedKind, levelsOnDay, parseStand, standFacts, warningsOf, validLatLon } from "./standpoint.js";
import { compassIndex, project, roundDistance } from "./geo.js";
import { slidesNear } from "./landslide.js";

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

export function createStand(ctx) {
  const $ = id => document.getElementById(id);
  const t = k => ctx.t(k);
  const L = () => ctx.lang();
  const st = { active: false, pin: null, day: null, radius: 50, step: 0, facts: null, munis: null, expanded: false, msg: null,
    orbiting: false, seq: 0, busy: false };
  let sm = null;
  const api = { get active() { return st.active; } };

  const fmtNum = v => v.toLocaleString(locale(L()));
  const fmtDist = m => { const r = roundDistance(m); return `${fmtNum(r.value)} ${r.unit}`; };
  const dirWord = deg => DIRS[L()][compassIndex(deg)];
  const lvWord = lv => WORD[L()][lv];
  const geoOk = () => !!(navigator.geolocation && window.isSecureContext);
  const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { console.error(e); fail(e); } };

  function fail() {
    ctx.notify(t("stError"));
    if (st.active) api.close();
  }

  // ---- opening, closing, placing the pin ----------------------------------------------------------------------------
  api.open = guard(async spec => {
    if (st.active) return;
    st.active = true; st.msg = null;
    $("stand").hidden = false;
    document.body.classList.add("standing");
    $("shell").classList.add("stand-on");
    if (ctx.view.ok) { sm = sm || createStandMap(ctx.view, $("map-host")); sm.onPick((lat, lon) => place(lat, lon, { label: null, tap: true })); sm.enter(); }
    st.munis = await loadMunis();
    if (!st.active) return;
    if (!st.munis) { st.msg = t("stNoOutlines"); renderAll(); return; }
    renderAll();
    const s = spec || { blank: true };
    if (s.preset) { const p = PRESETS[s.preset]; await place(p.lat, p.lon, { key: s.preset, bearing: p.bearing, fly: true }); }
    else if (validLatLon(s.lat, s.lon)) await place(s.lat, s.lon, { given: s.raw, fly: true });
    else if (sm) sm.flyTo(61.35, 10.2, 0, padding());  // no pin yet: look at the county
    ctx.changed();
  });

  api.close = () => {
    if (!st.active) return;
    st.active = false; st.pin = null; st.facts = null; st.day = null; st.step = 0; st.seq++;
    try { if (sm) sm.exit(); } catch (e) { console.error(e); }
    $("stand").hidden = true;
    document.body.classList.remove("standing");
    $("shell").classList.remove("stand-on");
    ctx.onExit();
  };

  api.hashParam = () => {
    if (!st.active) return null;
    if (st.pin && st.pin.key) return st.pin.key;
    return st.pin && st.pin.given ? st.pin.given : "1";
  };
  api.day = () => st.day;
  api.setDay = d => { if (d) st.day = d; };

  const padding = () => {
    const w = $("map-host").clientWidth;
    if (w >= 1000) return { left: 396, right: 376, top: 40, bottom: 0 };
    return { left: 0, right: 0, top: 70, bottom: Math.min($("st-hud").offsetHeight, window.innerHeight * 0.5) };
  };

  const place = guard(async (lat, lon, o = {}) => {
    const seq = ++st.seq;
    st.pin = { lat, lon, key: o.key || null, given: o.given || null, label: o.key ? PRESETS[o.key][L() === "nb" ? "nb" : "en"] : o.label || null };
    st.msg = null; st.busy = true; st.orbitOff();
    if (sm) { sm.setPin(lat, lon); if (o.fly) sm.flyTo(lat, lon, o.bearing ?? 0, padding()); else sm.recenter(lat, lon, padding()); }
    renderAll();
    const facts = await standFacts(lat, lon, st.munis, { zonesIndex: ctx.zonesIndex(), loadZones: ctx.loadZones });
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
    const own = facts.zones.ownPeriods;
    if (!own.includes(st.step)) st.step = own[0] || 0;
    if (sm) sm.setZones(facts.zones.geo);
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
    sm.setStep(st.step, f ? ZONE_PERIODS.filter(y => f.zones.geo.features.some(x => x.properties.return_period === y)) : []);
    sm.setLabels(labelItems());
  }

  function labelItems() {
    if (!st.pin || !st.munis) return [];
    const lv = levelsOnDay(ctx.feed(), st.day);
    const byId = new Map(st.munis.features.map(f => [f.properties.id, f.properties]));
    return around(st.pin.lat, st.pin.lon, st.munis, lv, 80000).sort((a, b) => a.d - b.d).slice(0, 8).map(it => {
      const p = byId.get(it.id);
      return { name: it.name, word: `${cap(lvWord(it.level))} (${it.level})`, level: it.level, lon: p.center[0], lat: p.center[1] };
    });
  }

  function summaryText() {
    const f = st.facts;
    if (!f) return "";
    const base = f.muni ? t("stMuni")(f.muni.name) : t("stOutsideShort");
    return `${t("stTitle")}: ${base}.`;
  }

  // ---- rendering -----------------------------------------------------------------------------------------------------
  function renderAll() {
    const key = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.key;
    renderHead(); renderDial(); renderZones(); renderControls();
    if (key) { const el = $("stand").querySelector(`[data-key="${CSS.escape(key)}"]`); if (el) el.focus({ preventScroll: true }); }
  }

  function renderControls() {
    const bar = $("st-controls"), ok = ctx.view.ok;
    bar.hidden = !ok;
    bar.setAttribute("aria-label", t("stView"));
    const reduced = prefersReducedMotion();
    bar.replaceChildren(
      h("button", { type: "button", class: "tool st-dark", "data-key": "rotl", "aria-label": t("stRotL"), title: t("stRotL"), onclick: () => sm && sm.rotate(-30) }, "⟲"),
      h("button", { type: "button", class: "tool st-dark", "data-key": "rotr", "aria-label": t("stRotR"), title: t("stRotR"), onclick: () => sm && sm.rotate(30) }, "⟳"),
      reduced ? null : h("button", { type: "button", class: "tool st-dark", "data-key": "orbit", "aria-pressed": String(st.orbiting),
        onclick: () => sm && sm.orbit(!st.orbiting, on => { st.orbiting = on; renderControls(); }) }, st.orbiting ? t("stOrbitStop") : t("stOrbit")));
  }

  function renderHead() {
    const a = $("st-a"), f = st.facts, feed = ctx.feed(), kind = feedKind(feed);
    const kids = [];
    kids.push(h("div", { class: "st-title" },
      h("button", { type: "button", class: "st-grip", "data-key": "grip", "aria-expanded": String(st.expanded), "aria-label": t("sheet"),
        onclick: () => { st.expanded = !st.expanded; $("stand").classList.toggle("expanded", st.expanded); renderAll(); if (sm && st.pin) setTimeout(() => sm.recenter(st.pin.lat, st.pin.lon, padding()), 280); } },
      h("span", { class: "bar", "aria-hidden": "true" })),
      h("h2", { id: "st-h" }, t("stTitle")),
      h("button", { type: "button", class: "tool st-dark", "data-key": "exit", "aria-label": t("stExitLabel"), onclick: () => api.close() }, t("stExit"))));
    kids.push(h("p", { class: "st-privacy" }, t("stPrivacy")));
    if (st.msg) kids.push(h("p", { class: "st-msg", role: "status" }, st.msg));
    kids.push(picker());
    if (!st.pin) {
      kids.push(h("p", { class: "st-hint" }, ctx.view.ok ? t("stTap") : t("stNoMapHint")));
      a.replaceChildren(...kids); return;
    }
    const p = st.pin;
    kids.push(h("div", { class: "st-place" },
      h("b", { class: "st-name" }, p.label || t("stPinned")),
      h("span", { class: "st-coords" }, `${p.lat.toFixed(4)}° N, ${p.lon.toFixed(4)}° E`)));
    if (st.busy || !f) { kids.push(h("p", { class: "st-hint" }, "…")); a.replaceChildren(...kids); return; }
    kids.push(h("p", { class: "st-muni" }, f.muni ? h("b", null, t("stMuni")(f.muni.name)) : h("b", null, t("stOutside"))));
    // warnings
    const days = feedDays(feed);
    const sec = h("section", { class: "st-sec", "aria-labelledby": "st-w-h" }, h("h3", { id: "st-w-h" }, t("stWarnings")));
    if (kind === "unable") {
      sec.append(h("div", { class: "st-unable", role: "status" }, h("b", null, t("unableTitle")),
        h("p", { lang: L() }, L() === "nb" ? feed.text_nb : feed.text_en), h("p", null, t("stUnableNote"))));
    } else if (kind !== "approved") {
      sec.append(h("div", { class: "st-unable", role: "status" }, h("b", null, t(kind === "pending" ? "pendingTitle" : kind === "failed" ? "failedTitle" : "stNoFeedTitle")),
        h("p", null, t(kind === "pending" ? "stPendingNote" : kind === "failed" ? "stFailedNote" : "stNoFeedNote"))));
    } else {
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
        if (lines.length) sec.append(h("ul", { class: "st-facts plain" }, ...lines.map(w => h("li", { class: "fact-line" }, ctx.dayFactText(w, st.day)))));
        else sec.append(h("p", { class: "st-none" }, t("stNoWarning")(f.muni.name, ctx.fmtDayLong(st.day, L()))));
      } else sec.append(h("p", { class: "st-hint" }, t("stOutsideWarn")));
    }
    kids.push(sec);
    a.replaceChildren(...kids);
  }

  const setDay = d => { st.day = d; applyMap(); renderAll(); ctx.changed(); ctx.announce(ctx.fmtDayLong(d, L())); };

  function picker() {
    const kids = [h("div", { class: "st-presets", role: "group", "aria-label": t("stPlaces") },
      ...Object.entries(PRESETS).map(([k, p]) => h("button", { type: "button", class: "st-chip", "data-key": `pre:${k}`,
        "aria-pressed": String(!!st.pin && st.pin.key === k), onclick: () => place(p.lat, p.lon, { key: k, bearing: p.bearing, fly: true }) }, p[L()])))];
    const row = h("div", { class: "st-row" });
    if (geoOk()) row.append(h("button", { type: "button", class: "st-chip accent", "data-key": "geo", onclick: useMine }, t("stUseMine")));
    const inp = h("input", { type: "text", class: "st-input", "data-key": "coords", inputmode: "decimal", autocomplete: "off", spellcheck: "false",
      placeholder: "60.79, 11.07", "aria-label": t("stCoords") });
    const go = () => {
      const r = parseStand(inp.value);
      if (!r || r.blank || r.preset) { st.msg = t("stCoordsBad"); renderHead(); return; }
      place(r.lat, r.lon, { label: null, fly: true });
    };
    inp.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); go(); } });
    row.append(inp, h("button", { type: "button", class: "st-chip", "data-key": "go", onclick: go }, t("stGo")));
    kids.push(row);
    return h("div", { class: "st-picker" }, ...kids);
  }

  function useMine() {
    st.msg = t("stLocating"); renderHead();
    navigator.geolocation.getCurrentPosition(pos => { place(pos.coords.latitude, pos.coords.longitude, { label: t("stMyPos"), fly: true }); },
      err => { st.msg = err && err.code === 1 ? t("stGeoDenied") : t("stGeoFail"); renderHead(); },
      { enableHighAccuracy: false, timeout: 12000, maximumAge: 60000 });
  }

  // ---- flood zones and the stepper --------------------------------------------------------------------------------
  function zoneRow(y, z) {
    const sw = h("span", { class: "sw st-sw", style: `background:${ZONE_HEX[y]}` });
    let txt;
    if (z.kind === "inside") txt = h("b", null, t("stInside"));
    else if (z.kind === "outside") txt = [h("b", null, t("stOutsideZone")), " ", z.far ? t("stFar")(fmtDist(15000)) : t("stNearest")(fmtDist(z.d), dirWord(z.bearing))];
    else if (z.kind === "empty") txt = [t("stEmpty"), z.near ? ` ${t("stNearElsewhere")(fmtDist(z.near.d), dirWord(z.near.bearing))}` : null];
    else if (z.kind === "unavailable") txt = t("stUnavailable");
    else txt = t("stUnknownZones");
    return h("li", { class: `st-zone z-${z.kind}` }, sw, h("div", null, h("span", { class: "st-zname" }, t("zone")(y)), h("span", { class: "st-ztxt" }, txt)));
  }

  function renderZones() {
    const b = $("st-b"), f = st.facts;
    if (!st.pin || !f) { b.replaceChildren(); return; }
    const kids = [];
    if (!f.muni) {
      kids.push(h("section", { class: "st-sec" }, h("h3", null, t("stZones")), h("p", { class: "st-hint" }, t("stZonesOutside"))));
    } else {
      kids.push(h("section", { class: "st-sec", "aria-labelledby": "st-z-h" }, h("h3", { id: "st-z-h" }, t("stZones")),
        h("ul", { class: "st-zones plain" }, ...ZONE_PERIODS.map(y => zoneRow(y, f.zones.periods[y]))),
        h("p", { class: "st-note" }, t("stZoneNote"))));
      const own = f.zones.ownPeriods;
      if (own.length) kids.push(stepper(own, f));
    }
    kids.push(slideSection());
    kids.push(h("p", { class: "st-note st-terrain" }, t("terrainNote")));
    b.replaceChildren(...kids);
  }

  function slideSection() {
    const sl = st.slides, on = ctx.slide();
    const tog = (k, sw, label) => h("label", { class: "st-tog" }, h("input", { type: "checkbox", "data-key": `sl:${k}`, checked: on[k],
      onchange: e => ctx.setSlide(k, e.target.checked) }), sw, h("span", null, label));
    const kids = [h("h3", { id: "st-l-h" }, t("stSlides"))];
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

  function stepper(own, f) {
    const mj = ctx.mjosa(), lake = mj && (mj.municipalities || []).includes(f.muni.id) ? mj : null;
    const lv = lake ? lake.statistical_levels_nn2000 || {} : {}, peak = lake && lake.hans_2023_peak;
    const fmtM = v => v.toLocaleString(locale(L()), { minimumFractionDigits: 1, maximumFractionDigits: 2 });
    const rows = [];
    own.forEach((y, i) => {
      const has = typeof lv[String(y)] === "number";
      rows.push(h("li", null, h("button", { type: "button", class: "st-step", "data-key": `step:${y}`, "aria-pressed": String(st.step === y), onclick: () => setStep(y) },
        h("span", { class: "sw st-sw", style: `background:${ZONE_HEX[y]}` }),
        h("span", { class: "st-sname" }, t("zone")(y)),
        has ? h("span", { class: "st-slake" }, t("stLake")(fmtM(lv[String(y)]))) : null)));
      const nextY = own[i + 1];
      if (peak && typeof peak.nn2000 === "number" && has && nextY && typeof lv[String(nextY)] === "number"
        && peak.nn2000 > lv[String(y)] && peak.nn2000 < lv[String(nextY)]) {
        rows.push(h("li", { class: "st-peak" }, h("b", null, t("stPeak")(fmtM(peak.nn2000))), h("span", null, t("stPeakNote"))));
      }
    });
    const idx = own.indexOf(st.step), next = own[idx + 1];
    return h("section", { class: "st-sec st-stepper", "aria-labelledby": "st-s-h" }, h("h3", { id: "st-s-h" }, t("stStepper")),
      h("ol", { class: "st-steps plain" }, ...rows),
      next ? h("button", { type: "button", class: "st-chip accent", "data-key": "step-next", onclick: () => setStep(next) }, t("stNext")(next))
        : h("button", { type: "button", class: "st-chip", "data-key": "step-first", onclick: () => setStep(own[0]) }, t("stAgain")),
      lake ? h("p", { class: "st-note" }, t("stLakeNote")) : null);
  }

  function setStep(y) {
    st.step = y;
    if (sm && st.facts) sm.setStep(y, ZONE_PERIODS.filter(p => st.facts.zones.geo.features.some(x => x.properties.return_period === p)));
    renderZones();
    ctx.announce(t("zone")(y));
  }

  // ---- "Around you" ---------------------------------------------------------------------------------------------------
  function renderDial() {
    const box = $("st-dial"), feed = ctx.feed(), kind = feedKind(feed);
    if (!st.pin || !st.munis) { box.hidden = true; box.replaceChildren(); return; }
    box.hidden = false;
    const f = st.facts, R = st.radius * 1000;
    const levels = levelsOnDay(feed, st.day);
    const items = around(st.pin.lat, st.pin.lon, st.munis, levels, R);
    const model = dialModel(st.pin.lat, st.pin.lon, st.munis, levels, R);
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
      " ", h("b", null, i.name), ` · ${i.hazards.map(x => ctx.hz(x).toLowerCase()).join(", ")}, `, i.inside ? t("stHere") : `${fmtDist(i.d)} ${dirWord(i.bearing)}`)));
  }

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
