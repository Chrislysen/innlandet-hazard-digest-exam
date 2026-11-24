// Map side of the "Stand here" mode: a street-level oblique view with buildings in 3D, NVE's calculated flood areas drawn
// as water for the chosen flood size, the buildings that touch that water, warning colours for the chosen day, a pin and
// name labels. Everything added here is removed again on exit.
import { prefersReducedMotion, LEVEL_HEX, LEVEL_LINE, ZONE_HEX, ZONE_PERIODS } from "./util.js";
import { polygonsOf, terrariumHeight, tileOf } from "./geo.js";
import { growPolygon, reachedBy, zoneIndex } from "./wet.js";

const EMPTY = { type: "FeatureCollection", features: [] };
const SKY_OFF = { "sky-color": "transparent", "horizon-color": "transparent", "fog-color": "transparent", "fog-ground-blend": 1, "atmosphere-blend": 0 };
const SKY_ON = { "sky-color": "#3d5f8f", "horizon-color": "#cfdcea", "fog-color": "#d6e0ea", "sky-horizon-blend": 0.6,
  "horizon-fog-blend": 0.6, "fog-ground-blend": 0.4, "atmosphere-blend": 0.8 };
// Building outlines with heights from OpenStreetMap (OpenMapTiles schema). Requested only while this mode is open; no key.
const BUILDINGS = "https://tiles.openfreemap.org/planet";
// NVE's nationwide map of where flooding can occur (coarse). Requested only while the layer is switched on.
const FLOMAKT = "https://kart.nve.no/enterprise/rest/services/Flomaktsomhet/MapServer/export?bbox={bbox-epsg-3857}"
  + "&bboxSR=3857&imageSR=3857&size=512,512&layers=show:1&format=png32&transparent=true&f=image";  // few large images, as for the landslide map
// Measured at Hamar: at 62 degrees a frame took several times longer than at 30, because far more of the map is in view.
export const VIEWS = { street: { zoom: 16.3, pitch: 56 }, area: { zoom: 13.2, pitch: 58 } };
// Flood sizes are bands: the area a 20-year flood reaches is darkest, what only a 200-year flood reaches is lighter, and
// what only a 1000-year flood reaches lightest (ZONE_HEX). They are blues on purpose: yellow, orange and red mean NVE's
// warning levels in this app, and a green zone would read as "safe". A building takes the shade of the band it stands in.
export const BUILDING_HEX = { dry: "#e4e8ee", wet: { 20: "#0b2545", 200: "#2a4f7c", 1000: "#5d7fa6" } };
const MAX_PITCH = 70, BUILDING_MINZOOM = 14, SHELL_M = 0.5, MAX_SEEN = 80000, LABEL_MAXZOOM = 12.5;
const levelLine = ["match", ["coalesce", ["feature-state", "level"], 0], 2, LEVEL_LINE[2], 3, LEVEL_LINE[3], 4, LEVEL_LINE[4], "rgba(0,0,0,0)"];
const levelFill = ["match", ["coalesce", ["feature-state", "level"], 0], 2, LEVEL_HEX[2], 3, LEVEL_HEX[3], 4, LEVEL_HEX[4], "rgba(0,0,0,0)"];
const OWN_LAYERS = ["stand-warn", "stand-warn-glow", "stand-bld", "stand-wet", "stand-flomakt", ...ZONE_PERIODS.flatMap(y => [`sz${y}`, `sl${y}`])];
const OWN_SOURCES = ["stand-zones", "stand-bld", "stand-wet", "stand-flomakt"];

export function createStandMap(view, host) {
  const map = view.map;
  const sm = { on: false, orbiting: false, labels: [], step: 0, view: "street" };
  let saved = null, pin = null, pickCb = null, orbitRaf = 0, orbitCb = null, labelRaf = 0;
  let zidx = [], zstamp = 0;
  const wet = { key: "", seen: new Set(), queue: [], shells: [], timer: 0, soon: 0, drawn: 0, dirty: true };
  const dur = ms => (prefersReducedMotion() ? 0 : ms);
  const safe = fn => { try { fn(); } catch (e) { console.error(e); } };

  const onClick = e => { if (sm.on && pickCb && !e.originalEvent.target.closest(".st-label")) pickCb(e.lngLat.lat, e.lngLat.lng); };
  const onKey = e => {
    if (!sm.on || e.altKey || e.ctrlKey || e.metaKey) return;
    const k = e.key;
    if (k === "ArrowLeft" || k === "ArrowRight") sm.rotate(k === "ArrowLeft" ? -15 : 15);
    else if (k === "ArrowUp" || k === "ArrowDown") go({ pitch: Math.max(30, Math.min(MAX_PITCH, map.getPitch() + (k === "ArrowUp" ? 4 : -4))) }, 200);
    else return;
    e.preventDefault(); e.stopPropagation();
  };
  const stopOrbit = () => { if (sm.orbiting) sm.orbit(false); };
  let creditsOpen = false;
  const onCredits = e => { if (e.target.closest && e.target.closest(".maplibregl-ctrl-attrib-button")) creditsOpen = !creditsOpen; };
  const fold = () => { if (!creditsOpen) host.querySelectorAll(".maplibregl-ctrl-attrib").forEach(e => e.classList.remove("maplibregl-compact-show")); };

  sm.enter = () => {
    if (sm.on) return;
    saved = { maxPitch: map.getMaxPitch(), mode: view.mode, pitch: map.getPitch(), bearing: map.getBearing() };
    sm.on = true; sm.view = "street"; view.standing = true;
    map.stop();
    fit();  // the panel has just changed the page: take the frame's new size now, not when the map is told
    map.setMaxPitch(MAX_PITCH);
    map.setTerrain({ source: "dem", exaggeration: 1.0 });
    view.mode = "3d";
    map.setSky(SKY_ON);
    safe(() => map.setLight({ anchor: "viewport", position: [1.3, 215, 38], intensity: 0.42, color: "#ffffff" }));
    map.setPaintProperty("bg", "background-color", "#cdd6de");
    // close up the map itself must stay readable (streets, names), so the municipality colour fades to a faint tint there;
    // the warning colour is carried by the outline of the municipality and by the panel
    map.setPaintProperty("topo", "raster-saturation", -0.25);
    map.setPaintProperty("topo", "raster-opacity", 1);
    map.setPaintProperty("shade", "hillshade-exaggeration", 0.45);
    map.setLayerZoomRange("shade", 0, 13.5);  // close to the ground the hillshade shows next to nothing and costs a pass and tiles
    map.setPaintProperty("muni-fill", "fill-opacity", ["interpolate", ["linear"], ["zoom"], 8, 0.34, 11, 0.2, 14, 0.05]);
    map.setPaintProperty("muni-line", "line-opacity", 0.35);
    map.addSource("stand-zones", { type: "geojson", data: EMPTY, attribution: "Flomsoner: Kilde: NVE" });
    for (const y of [1000, 200, 20]) {
      map.addLayer({ id: `sz${y}`, type: "fill", source: "stand-zones", filter: ["==", ["get", "return_period"], y],
        paint: { "fill-color": ZONE_HEX[y], "fill-opacity": 0, "fill-opacity-transition": { duration: dur(700) } } }, "muni-line");
      map.addLayer({ id: `sl${y}`, type: "line", source: "stand-zones", filter: ["==", ["get", "return_period"], y],
        paint: { "line-color": "#eaf6ff", "line-width": 1, "line-opacity": 0, "line-opacity-transition": { duration: dur(700) } } }, "muni-line");
    }
    map.addLayer({ id: "stand-warn", type: "line", source: "muni", paint: { "line-color": levelLine,
      "line-width": ["interpolate", ["linear"], ["zoom"], 6, 1, 10, 2, 14, 3.2] } });
    map.addLayer({ id: "stand-warn-glow", type: "line", source: "muni", paint: { "line-color": levelFill,
      "line-width": ["interpolate", ["linear"], ["zoom"], 6, 2, 10, 6, 14, 10], "line-blur": ["interpolate", ["linear"], ["zoom"], 6, 2, 14, 8],
      "line-opacity": ["interpolate", ["linear"], ["zoom"], 6, 0.25, 12, 0.5] } }, "stand-warn");
    safe(() => {
      map.addSource("stand-bld", { type: "vector", url: BUILDINGS });
      map.addLayer({ id: "stand-bld", type: "fill-extrusion", source: "stand-bld", "source-layer": "building", minzoom: BUILDING_MINZOOM, paint: {
        "fill-extrusion-color": ["interpolate", ["linear"], ["coalesce", ["get", "render_height"], 6], 3, BUILDING_HEX.dry, 30, "#cfd6e0", 80, "#b9c2cf"],
        "fill-extrusion-height": ["max", ["coalesce", ["get", "render_height"], 6], 3],
        "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0] } });
      map.addSource("stand-wet", { type: "geojson", data: EMPTY, maxzoom: 15, buffer: 16 });
      map.addLayer({ id: "stand-wet", type: "fill-extrusion", source: "stand-wet", minzoom: BUILDING_MINZOOM, paint: {
        "fill-extrusion-color": ["match", ["get", "y"], 20, BUILDING_HEX.wet[20], 200, BUILDING_HEX.wet[200], BUILDING_HEX.wet[1000]],
        "fill-extrusion-height": ["get", "h"], "fill-extrusion-base": ["get", "b"] } });
    });
    map.on("click", onClick);
    host.addEventListener("keydown", onKey, true);
    for (const ev of ["mousedown", "touchstart", "wheel"]) map.on(ev, stopOrbit);
    map.on("move", scheduleLabels);
    map.on("zoomend", onZoomEnd);
    // "idle" waits for every source, also NVE's slow map images, so the buildings are also looked at as soon as their own
    // tiles arrive and after each move
    map.on("idle", refreshWet);
    map.on("moveend", soonWet);
    map.on("moveend", layoutMine);
    map.on("sourcedata", onBuildingData);
    map.on("movestart", onUserMove);
    // every new source reopens the credits box; it stays folded behind its (i) button unless the person opens it
    creditsOpen = false;
    host.addEventListener("click", onCredits, true);
    map.on("idle", fold);
    fold();
  };

  sm.exit = () => {
    if (!sm.on) return;
    sm.on = false; view.standing = false;
    safe(() => sm.orbit(false));
    safe(() => map.stop());
    safe(() => map.off("click", onClick));
    safe(() => host.removeEventListener("keydown", onKey, true));
    safe(() => { for (const ev of ["mousedown", "touchstart", "wheel"]) map.off(ev, stopOrbit); });
    safe(() => map.off("move", scheduleLabels));
    safe(() => map.off("zoomend", onZoomEnd));
    safe(() => map.off("idle", refreshWet));
    safe(() => map.off("idle", fold));
    safe(() => host.removeEventListener("click", onCredits, true));
    safe(() => map.off("moveend", soonWet));
    safe(() => map.off("moveend", layoutMine));
    safe(() => map.off("sourcedata", onBuildingData));
    safe(() => map.off("movestart", onUserMove));
    clearTimeout(wet.soon); wet.soon = 0;
    aim++;
    clearTimeout(wet.timer); wet.timer = 0; wet.queue = []; wet.shells = []; wet.seen.clear(); wet.key = ""; wet.drawn = 0; wet.dirty = true; zidx = [];
    clearTimeout(labelLate); labelLate = 0;
    for (const id of OWN_LAYERS) safe(() => { if (map.getLayer(id)) map.removeLayer(id); });
    for (const id of OWN_SOURCES) safe(() => { if (map.getSource(id)) map.removeSource(id); });
    safe(() => map.setSky(SKY_OFF));
    safe(() => map.setLight({ anchor: "viewport", position: [1.15, 210, 30], intensity: 0.5, color: "#ffffff" }));
    safe(() => map.setPaintProperty("bg", "background-color", "#e9ece6"));
    safe(() => map.setPaintProperty("topo", "raster-saturation", -0.35));
    safe(() => map.setPaintProperty("topo", "raster-opacity", 0.9));
    safe(() => map.setPaintProperty("shade", "hillshade-exaggeration", 0.25));
    safe(() => map.setLayerZoomRange("shade", 0, 24));
    safe(() => map.setPaintProperty("muni-fill", "fill-opacity", ["case", ["boolean", ["feature-state", "selected"], false], 0.18, 0.24]));
    safe(() => map.setPaintProperty("muni-line", "line-opacity", 0.7));
    safe(() => map.setPadding({ left: 0, right: 0, top: 0, bottom: 0 }));
    safe(() => map.setMaxPitch(saved.maxPitch));
    safe(() => { if (pin) { pin.remove(); pin = null; } });
    safe(() => sm.setLabels([]));
    safe(() => sm.setMine([]));
    view.mode = saved.mode;
    safe(() => map.setTerrain(saved.mode === "3d" ? { source: "dem", exaggeration: 1.0 } : null));
  };

  sm.setPin = (lat, lon, label) => {
    if (!pin) {
      const el = document.createElement("div");
      el.className = "st-pin"; el.setAttribute("aria-hidden", "true");
      el.innerHTML = '<span class="st-pin-tag"></span><span class="st-pin-stem"></span><span class="st-pin-ring"></span><span class="st-pin-dot"></span>';
      // the ring at the foot of the pin sits on the point; the pin stays fully visible when a hill or the shore line is in front
      pin = always(new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, 17], opacityWhenCovered: "1" }));
    }
    pin.getElement().firstChild.textContent = label || "";
    pin.setLngLat([lon, lat]).addTo(map);
  };

  // ---- the camera and the height of the ground ------------------------------------------------------------------------
  // MapLibre 4 frames a camera move against the height the centre of the view had when the move started, and keeps that
  // height afterwards. Coming from the county overview that is sea level, so on high ground the target landed hundreds of
  // pixels above the middle of the view (Otta, 290 m), and where the ground is higher than the camera would be, the view
  // broke altogether (Lom, 380 m). The height of the ground at the target is therefore read straight from the terrain tile
  // and given to the view before each move. That works at any altitude and does not depend on which tiles the map has.
  const HEIGHT_ZOOM = 12, tiles = new Map();
  function heightTile(z, x, y) {
    const key = `${z}/${x}/${y}`;
    if (!tiles.has(key)) {
      if (tiles.size > 24) tiles.clear();
      tiles.set(key, (async () => {
        const r = await fetch(view.demTiles.replace("{z}", z).replace("{x}", x).replace("{y}", y));
        if (!r.ok) throw new Error(`terrain tile ${key}: ${r.status}`);
        const bmp = await createImageBitmap(await r.blob());
        const c = document.createElement("canvas");
        c.width = bmp.width; c.height = bmp.height;
        const g = c.getContext("2d", { willReadFrequently: true });
        g.drawImage(bmp, 0, 0);
        return g.getImageData(0, 0, c.width, c.height);
      })().catch(e => { tiles.delete(key); throw e; }));
    }
    return tiles.get(key);
  }
  // metres above sea level, or null when the tile cannot be read in time
  sm.groundHeight = async (lat, lon, ms = 1500) => {
    try {
      const t = tileOf(lat, lon, HEIGHT_ZOOM);
      const img = await Promise.race([heightTile(t.z, t.x, t.y), new Promise((_, no) => setTimeout(() => no(new Error("terrain tile: timeout")), ms))]);
      const i = (Math.min(img.height - 1, Math.floor(t.py * img.height / 256)) * img.width + Math.min(img.width - 1, Math.floor(t.px * img.width / 256))) * 4;
      const h = terrariumHeight(img.data[i], img.data[i + 1], img.data[i + 2]);
      return Number.isFinite(h) && h > -500 && h < 3000 ? h : null;
    } catch (e) { console.warn(String(e)); return null; }
  };
  // what the map itself knows about the ground at a point once its terrain tiles are in (0 before that)
  const mapHeight = (lat, lon) => {
    try { return map.terrain ? map.terrain.getElevationForLngLatZoom(new maplibregl.LngLat(lon, lat), map.transform.tileZoom) || 0 : 0; } catch (e) { return 0; }
  };
  const setHeight = h => safe(() => {
    if (!Number.isFinite(h)) return;
    if (typeof map._getTransformForUpdate === "function") map._getTransformForUpdate().elevation = h;
    map.transform.elevation = h;
  });
  const go = (o, ms, fly) => {
    const d = dur(ms);
    if (fly && d) map.flyTo({ ...o, speed: 1.5, maxDuration: d, essential: false });  // short hops are quick; long flights are capped
    else map.easeTo({ ...o, duration: d, essential: false });
  };
  // The map hears about a new size of its frame a moment late (through a ResizeObserver). Opening this mode changes the
  // frame at once: on a desktop the map grows from the column between the two panels to the whole width. A move made
  // before the news arrived was worked out for the old size, and the pin lay 340 px off the middle until it came (F32,
  // found by scripts/check_map.py on a slow machine). So the size is read from the frame itself before every move.
  const fit = () => safe(() => {
    const box = map.getContainer();
    if (box.clientWidth && box.clientHeight && (map.transform.width !== box.clientWidth || map.transform.height !== box.clientHeight)) map.resize();
  });
  // A move to a target: read the ground height, then move. `aim` numbers the moves, so a newer move, or a gesture by the
  // person, cancels an older one that is still waiting for its height or for its check.
  let aim = 0;
  const onUserMove = e => { if (e.originalEvent) aim++; };
  async function moveTo(lat, lon, o, ms, fly) {
    const id = ++aim;
    map.stop();
    fit();
    // near the current view the map already has the terrain, so the move starts at once; otherwise the tile is read first
    const known = mapHeight(lat, lon);
    const h = known > 0 ? known : await sm.groundHeight(lat, lon);
    if (id !== aim || !sm.on) return;
    fit();  // the frame may have changed while the height was read
    setHeight(h ?? known);
    check(id, lat, lon, o, 2);
    go({ ...o, center: [lon, lat] }, ms, fly);
  }
  // after the move, and once more when everything has loaded: is the target in the middle of the free part of the map, at
  // the zoom that was asked for, and is the view sound? If not, take the height the map now has for the spot and correct.
  function check(id, lat, lon, o, tries) {
    const look = () => {
      if (id !== aim || !sm.on) return;
      fit();
      const pad = o.padding || {}, l = pad.left || 0, r = pad.right || 0, t = pad.top || 0, b = pad.bottom || 0;
      const cx = l + (host.clientWidth - l - r) / 2, cy = t + (host.clientHeight - t - b) / 2;
      const zoom = o.zoom ?? map.getZoom(), sound = Number.isFinite(map.getZoom()) && Number.isFinite(map.getCenter().lng);
      let p = null;
      try { p = sound ? map.project([lon, lat]) : null; } catch (e) { p = null; }
      if (p && Math.hypot(p.x - cx, p.y - cy) < 24 && Math.abs(map.getZoom() - zoom) < 0.1) return;
      if (tries <= 0) return;
      setHeight(mapHeight(lat, lon));
      check(id, lat, lon, o, tries - 1);
      const target = { center: [lon, lat], zoom, padding: o.padding };
      if (sound) go(target, 350); else safe(() => map.jumpTo({ ...target, pitch: o.pitch ?? VIEWS[sm.view].pitch, bearing: o.bearing ?? 0 }));
    };
    map.once("moveend", () => { look(); if (id === aim) map.once("idle", look); });
  }

  sm.flyTo = (lat, lon, bearing, padding, kind = sm.view) => {
    sm.view = kind in VIEWS ? kind : "street";
    return moveTo(lat, lon, { ...VIEWS[sm.view], bearing, padding, curve: 1.3 }, 2600, true);
  };
  sm.overview = padding => {  // no pin yet: the whole county from above
    aim++; map.stop(); fit(); setHeight(0);
    go({ center: [10.2, 61.35], zoom: 6.9, pitch: 45, bearing: 0, padding }, 1800, true);
  };
  sm.recenter = (lat, lon, padding) => moveTo(lat, lon, { zoom: map.getZoom(), padding }, 500);
  // street: close enough to recognise streets and houses; area: the town or valley around the pin
  sm.setView = (kind, lat, lon, padding) => {
    sm.view = kind in VIEWS ? kind : "street";
    return moveTo(lat, lon, { ...VIEWS[sm.view], padding }, 1100);
  };
  // pull back to a whole municipality (the area a warning covers); bbox is [west, south, east, north]
  sm.showArea = (bbox, padding) => {
    let cam = null;
    try { cam = map.cameraForBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding }); } catch (e) { cam = null; }
    const ok = cam && cam.center && Number.isFinite(cam.zoom);
    const lon = ok ? cam.center.lng : (bbox[0] + bbox[2]) / 2, lat = ok ? cam.center.lat : (bbox[1] + bbox[3]) / 2;
    sm.view = "area";
    return moveTo(lat, lon, { zoom: ok ? cam.zoom - 0.3 : 9.5, pitch: 40, bearing: 0, padding }, 1600, true);
  };
  // look at another point (the nearest edge of a flood area) without moving the pin
  sm.lookAt = (lat, lon, padding) => moveTo(lat, lon, { zoom: Math.max(Number.isFinite(map.getZoom()) ? map.getZoom() : 0, 15.2), padding }, 1400);
  sm.rotate = deg => { map.stop(); aim++; go({ bearing: map.getBearing() + deg, easing: t => t * (2 - t) }, 320); };
  sm.bearing = () => map.getBearing();

  sm.orbit = (on, cb) => {
    if (cb) orbitCb = cb;
    cancelAnimationFrame(orbitRaf);
    const was = sm.orbiting;
    sm.orbiting = !!on && !prefersReducedMotion();
    if (sm.orbiting) aim++;
    if (sm.orbiting) {
      let t0 = performance.now();
      const tick = t => { map.setBearing(map.getBearing() + (t - t0) * 0.004); t0 = t; orbitRaf = requestAnimationFrame(tick); };
      orbitRaf = requestAnimationFrame(tick);
    }
    if (was !== sm.orbiting && orbitCb) orbitCb(sm.orbiting);
  };

  sm.onPick = cb => { pickCb = cb; };

  sm.setLevels = (levels, selectedId) => view.setLevels(Object.fromEntries(levels), selectedId);

  sm.setZones = geo => {
    const s = map.getSource("stand-zones");
    if (s) s.setData(geo || EMPTY);
    zidx = zoneIndex(geo); zstamp++;
    refreshWet();
  };
  // step 20 | 200 | 1000 (0 = none): fades in the water of that flood size and of the smaller ones
  sm.setStep = (step, periods) => {
    sm.step = step;
    for (const y of ZONE_PERIODS) {
      const show = step > 0 && y <= step && periods.includes(y);
      if (!map.getLayer(`sz${y}`)) continue;
      map.setPaintProperty(`sz${y}`, "fill-opacity", show ? 0.74 : 0);
      map.setPaintProperty(`sl${y}`, "line-opacity", show && y === Math.max(...periods.filter(p => p <= step)) ? 0.95 : 0);
      map.setPaintProperty(`sl${y}`, "line-width", 1.6);
    }
    refreshWet();
  };

  // NVE's coarse nationwide flood susceptibility map: the source is only added (and requested) once it is switched on
  sm.setFlomakt = on => {
    safe(() => {
      if (on && !map.getSource("stand-flomakt")) {
        map.addSource("stand-flomakt", { type: "raster", tiles: [FLOMAKT], tileSize: 512, minzoom: 10, maxzoom: 12, attribution: "Aktsomhetskart flom: Kilde: NVE" });
        map.addLayer({ id: "stand-flomakt", type: "raster", source: "stand-flomakt", paint: { "raster-opacity": 0.55 } }, "sz1000");
      }
      if (map.getLayer("stand-flomakt")) map.setLayoutProperty("stand-flomakt", "visibility", on ? "visible" : "none");
    });
  };

  // ---- buildings that touch the water ---------------------------------------------------------------------------------
  // The tiles merge many buildings into one feature, so every outline is tested on its own, once per flood size and in short
  // slices so the page stays responsive. An outline that touches the water is drawn again in its own layer as a slightly larger shell.
  // Reading the buildings out of the tiles is the costly step, so it runs only when something may have changed (a move has
  // ended, building tiles have arrived, another flood size or set of areas) and never while the map is moving.
  function soonWet() { wet.dirty = true; if (!wet.soon) wet.soon = setTimeout(() => { wet.soon = 0; refreshWet(); }, 180); }
  function onBuildingData(e) { if (e.sourceId === "stand-bld" && (e.tile || e.isSourceLoaded)) soonWet(); }
  function drawWet() {
    const s = map.getSource("stand-wet");
    if (s) s.setData({ type: "FeatureCollection", features: wet.shells });
    wet.drawn = wet.shells.length;
  }
  function refreshWet() {
    if (!sm.on || !map.getLayer("stand-wet")) return;
    const key = `${zstamp}:${sm.step}`;
    if (key === wet.key && !wet.dirty) return;
    if (map.isMoving()) { soonWet(); return; }
    wet.dirty = false;
    if (key !== wet.key || wet.seen.size > MAX_SEEN) {
      wet.key = key; wet.queue = []; wet.shells = []; wet.seen.clear();
      if (wet.drawn) drawWet();
    }
    if (!zidx.length || !sm.step || map.getZoom() < BUILDING_MINZOOM) return;
    let feats = [];
    try { feats = map.querySourceFeatures("stand-bld", { sourceLayer: "building" }); } catch (e) { return; }
    for (const f of feats) {
      const p = f.properties || {}, h = Math.max(Number(p.render_height) || 6, 3), base = Number(p.render_min_height) || 0;
      for (const poly of polygonsOf(f.geometry)) {
        const r = poly[0];
        if (!r || r.length < 4) continue;
        const sig = `${r.length}:${r[0][0].toFixed(6)},${r[0][1].toFixed(6)}:${r[1][0].toFixed(6)},${r[1][1].toFixed(6)}`;
        if (wet.seen.has(sig)) continue;
        wet.seen.add(sig); wet.queue.push([poly, h, base]);
      }
    }
    if (wet.queue.length && !wet.timer) wet.timer = setTimeout(workWet, 0);
  }
  function workWet() {
    wet.timer = 0;
    if (!sm.on) return;
    const t0 = performance.now();
    while (wet.queue.length && performance.now() - t0 < 10) {
      const [poly, h, base] = wet.queue.pop();
      const y = reachedBy({ type: "Polygon", coordinates: poly }, zidx, sm.step);
      if (!y) continue;
      const shell = growPolygon(poly, SHELL_M);
      if (shell) wet.shells.push({ type: "Feature", properties: { h: h + SHELL_M, b: base, y }, geometry: { type: "Polygon", coordinates: shell } });
    }
    if (wet.queue.length) wet.timer = setTimeout(workWet, 0);
    if (wet.shells.length !== wet.drawn && (!wet.queue.length || wet.shells.length - wet.drawn >= 150)) drawWet();
  }
  sm.wetState = () => {
    const bands = {};
    for (const s of wet.shells) bands[s.properties.y] = (bands[s.properties.y] || 0) + 1;
    return { tested: wet.seen.size, waiting: wet.queue.length, marked: wet.shells.length, drawn: wet.drawn, bands };
  };

  // A marker over terrain asks the graphics card, several times a second while the map moves, whether the ground hides it
  // (a read-back that stalls drawing). Our markers are meant to stay visible anyway, so they skip that question.
  function always(marker) {
    if (typeof marker._updateOpacity === "function") marker._updateOpacity = () => {};
    return marker;
  }
  // the person's saved places: a small named dot each ({ id, lat, lon, name, level }); a press goes to the place
  // The marker itself is a point of no size on the place; the button hangs on it with its dot on the point. That way a name
  // can be moved to the other side of the dot (or left out) with a class, without touching how the map places the marker.
  let mine = [];
  sm.setMine = (items, go) => {
    for (const m of mine) m.marker.remove();
    mine = !sm.on ? [] : (items || []).map(it => {
      const el = document.createElement("div"), btn = document.createElement("button");
      el.className = "st-mine-at";
      btn.type = "button"; btn.className = `st-mine-pin l${it.level}${it.unk ? " unk" : ""}`; btn.title = it.name;
      btn.innerHTML = '<i></i><b></b>';
      btn.lastChild.textContent = it.name;
      btn.addEventListener("click", e => { e.stopPropagation(); go(it.id); });
      el.append(btn);
      return { el, btn, marker: always(new maplibregl.Marker({ element: el, anchor: "center", opacityWhenCovered: "1" })).setLngLat([it.lon, it.lat]).addTo(map) };
    });
    layoutMine();
  };
  // Names give way: in the order given, a name that would lie on an earlier one moves to the left of its dot, and if it still
  // does, only the dot is left (the name is then the button's title). Done after each move; a dozen places at most.
  function layoutMine() {
    if (!mine.length) return;
    const hit = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top, taken = [];
    for (const m of mine) m.el.classList.remove("flip", "bare");
    for (const m of mine) {
      let r = m.btn.getBoundingClientRect();
      if (taken.some(b => hit(r, b))) { m.el.classList.add("flip"); r = m.btn.getBoundingClientRect(); }
      if (taken.some(b => hit(r, b))) { m.el.classList.remove("flip"); m.el.classList.add("bare"); r = m.btn.getBoundingClientRect(); }
      taken.push(r);
    }
  }
  // labels for warned municipalities: items [{ lon, lat, name, word, level }] in priority order; overlapping ones are hidden.
  // They name whole municipalities, so they are on the map only when it is zoomed out far enough for that to mean anything;
  // close to the ground they would be nine more things to move on every frame.
  let labelItems = [];
  sm.setLabels = items => { labelItems = items || []; syncLabels(true); };
  function syncLabels(force) {
    const want = sm.on && map.getZoom() < LABEL_MAXZOOM ? labelItems : [];
    if (!force && (want.length > 0) === (sm.labels.length > 0)) return;
    for (const l of sm.labels) l.marker.remove();
    sm.labels = want.map(it => {
      const el = document.createElement("div");
      el.className = `st-label l${it.level}`;
      el.innerHTML = '<b></b><span></span>';
      el.firstChild.textContent = it.name; el.lastChild.textContent = it.word;
      return { it, el, marker: always(new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, -6], opacityWhenCovered: "1" })).setLngLat([it.lon, it.lat]).addTo(map) };
    });
    scheduleLabels();
  }
  const onZoomEnd = () => syncLabels(false);
  // Measuring the labels forces the browser to lay the page out, so during a move it happens at most a few times a second,
  // and once more when the move has ended.
  let labelAt = 0, labelLate = 0;
  function scheduleLabels() {
    if (!sm.labels.length || labelRaf) return;
    const wait = 160 - (performance.now() - labelAt);
    if (wait > 0) { if (!labelLate) labelLate = setTimeout(() => { labelLate = 0; scheduleLabels(); }, wait); return; }
    labelRaf = requestAnimationFrame(() => { labelRaf = 0; labelAt = performance.now(); declutter(); });
  }
  function declutter() {
    const box = host.getBoundingClientRect(), taken = [];
    for (const l of sm.labels) {
      const r = l.el.getBoundingClientRect();
      const ok = r.width && r.right > box.left + 8 && r.left < box.right - 8 && r.top > box.top + 8 && r.bottom < box.bottom - 8
        && !taken.some(t => r.left < t.right + 4 && r.right > t.left - 4 && r.top < t.bottom + 2 && r.bottom > t.top - 2);
      l.el.style.visibility = ok ? "" : "hidden";
      if (ok) taken.push(r);
    }
  }
  return sm;
}
