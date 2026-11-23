// Map side of the "Stand here" mode: low oblique camera, terrain, sky, toned base map, warning colours for the chosen day,
// NVE flood zones by return period, a pin and name labels. Everything added here is removed again on exit.
import { prefersReducedMotion, LEVEL_HEX, LEVEL_LINE, ZONE_HEX, ZONE_PERIODS } from "./util.js";

const EMPTY = { type: "FeatureCollection", features: [] };
const SKY_OFF = { "sky-color": "transparent", "horizon-color": "transparent", "fog-color": "transparent", "fog-ground-blend": 1, "atmosphere-blend": 0 };
const SKY_ON = { "sky-color": "#3d5f8f", "horizon-color": "#cfdcea", "fog-color": "#d6e0ea", "sky-horizon-blend": 0.6,
  "horizon-fog-blend": 0.6, "fog-ground-blend": 0.4, "atmosphere-blend": 0.8 };
const PITCH = 79, ZOOM = 12.8, MAX_PITCH = 80;
const levelLine = ["match", ["coalesce", ["feature-state", "level"], 0], 2, LEVEL_LINE[2], 3, LEVEL_LINE[3], 4, LEVEL_LINE[4], "rgba(0,0,0,0)"];
const levelFill = ["match", ["coalesce", ["feature-state", "level"], 0], 2, LEVEL_HEX[2], 3, LEVEL_HEX[3], 4, LEVEL_HEX[4], "rgba(0,0,0,0)"];

export function createStandMap(view, host) {
  const map = view.map;
  const sm = { on: false, orbiting: false, labels: [], step: 0 };
  let saved = null, pin = null, pickCb = null, orbitRaf = 0, orbitCb = null, labelItems = [], labelRaf = 0;
  const dur = ms => (prefersReducedMotion() ? 0 : ms);

  const onClick = e => { if (sm.on && pickCb && !e.originalEvent.target.closest(".st-label")) pickCb(e.lngLat.lat, e.lngLat.lng); };
  const onKey = e => {
    if (!sm.on || e.altKey || e.ctrlKey || e.metaKey) return;
    const k = e.key;
    if (k === "ArrowLeft" || k === "ArrowRight") sm.rotate(k === "ArrowLeft" ? -15 : 15);
    else if (k === "ArrowUp" || k === "ArrowDown") map.easeTo({ pitch: Math.max(45, Math.min(MAX_PITCH, map.getPitch() + (k === "ArrowUp" ? 4 : -4))), duration: dur(200) });
    else return;
    e.preventDefault(); e.stopPropagation();
  };
  const stopOrbit = () => { if (sm.orbiting) sm.orbit(false); };

  sm.enter = () => {
    if (sm.on) return;
    saved = { maxPitch: map.getMaxPitch(), mode: view.mode, pitch: map.getPitch(), bearing: map.getBearing() };
    sm.on = true;
    map.stop();
    map.setMaxPitch(MAX_PITCH);
    map.setTerrain({ source: "dem", exaggeration: 1.0 });
    view.mode = "3d";
    map.setSky(SKY_ON);
    map.setPaintProperty("bg", "background-color", "#cdd6de");
    // the municipality colour is a tint over a readable map, so lakes, roads and NVE's zones stay visible under it
    map.setPaintProperty("topo", "raster-saturation", -0.45);
    map.setPaintProperty("topo", "raster-opacity", 0.92);
    map.setPaintProperty("shade", "hillshade-exaggeration", 0.6);
    map.setPaintProperty("muni-fill", "fill-opacity", 0.2);
    map.setPaintProperty("muni-line", "line-opacity", 0.35);
    map.addSource("stand-zones", { type: "geojson", data: EMPTY, attribution: "Flomsoner: Kilde: NVE" });
    for (const y of [1000, 200, 20]) {
      map.addLayer({ id: `sz${y}`, type: "fill", source: "stand-zones", filter: ["==", ["get", "return_period"], y],
        paint: { "fill-color": ZONE_HEX[y], "fill-opacity": 0, "fill-opacity-transition": { duration: dur(700) } } }, "muni-line");
      map.addLayer({ id: `sl${y}`, type: "line", source: "stand-zones", filter: ["==", ["get", "return_period"], y],
        paint: { "line-color": ZONE_HEX[20], "line-width": 1, "line-opacity": 0, "line-opacity-transition": { duration: dur(700) } } }, "muni-line");
    }
    map.addLayer({ id: "stand-warn", type: "line", source: "muni", paint: { "line-color": levelLine, "line-width": 3.2 } });
    map.addLayer({ id: "stand-warn-glow", type: "line", source: "muni", paint: { "line-color": levelFill, "line-width": 10, "line-blur": 8, "line-opacity": 0.5 } }, "stand-warn");
    map.on("click", onClick);
    host.addEventListener("keydown", onKey, true);
    for (const ev of ["mousedown", "touchstart", "wheel"]) map.on(ev, stopOrbit);
    map.on("move", scheduleLabels);
    // the new sources reopen the credits box; keep it folded behind its (i) button so it never covers the view
    const fold = () => host.querySelectorAll(".maplibregl-ctrl-attrib").forEach(e => e.classList.remove("maplibregl-compact-show"));
    fold(); map.once("idle", fold);
  };

  sm.exit = () => {
    if (!sm.on) return;
    sm.on = false;
    const safe = fn => { try { fn(); } catch (e) { console.error(e); } };  // restore as much as possible even if one step fails
    safe(() => sm.orbit(false));
    safe(() => map.stop());
    safe(() => map.off("click", onClick));
    safe(() => host.removeEventListener("keydown", onKey, true));
    safe(() => { for (const ev of ["mousedown", "touchstart", "wheel"]) map.off(ev, stopOrbit); });
    safe(() => map.off("move", scheduleLabels));
    for (const id of ["stand-warn", "stand-warn-glow", ...ZONE_PERIODS.flatMap(y => [`sz${y}`, `sl${y}`])]) safe(() => { if (map.getLayer(id)) map.removeLayer(id); });
    safe(() => { if (map.getSource("stand-zones")) map.removeSource("stand-zones"); });
    safe(() => map.setSky(SKY_OFF));
    safe(() => map.setPaintProperty("bg", "background-color", "#e9ece6"));
    safe(() => map.setPaintProperty("topo", "raster-saturation", -0.35));
    safe(() => map.setPaintProperty("topo", "raster-opacity", 0.9));
    safe(() => map.setPaintProperty("shade", "hillshade-exaggeration", 0.25));
    safe(() => map.setPaintProperty("muni-fill", "fill-opacity", ["case", ["boolean", ["feature-state", "selected"], false], 0.18, 0.24]));
    safe(() => map.setPaintProperty("muni-line", "line-opacity", 0.7));
    safe(() => map.setPadding({ left: 0, right: 0, top: 0, bottom: 0 }));
    safe(() => map.setMaxPitch(saved.maxPitch));
    safe(() => { if (pin) { pin.remove(); pin = null; } });
    safe(() => sm.setLabels([]));
    view.mode = saved.mode;
    safe(() => map.setTerrain(saved.mode === "3d" ? { source: "dem", exaggeration: 1.0 } : null));
  };

  sm.setPin = (lat, lon) => {
    if (!pin) {
      const el = document.createElement("div");
      el.className = "st-pin"; el.setAttribute("aria-hidden", "true");
      el.innerHTML = '<span class="st-pin-ring"></span><span class="st-pin-dot"></span>';
      pin = new maplibregl.Marker({ element: el, anchor: "center" });
    }
    pin.setLngLat([lon, lat]).addTo(map);
  };

  sm.flyTo = (lat, lon, bearing, padding) => {
    const o = { center: [lon, lat], zoom: ZOOM, pitch: PITCH, bearing, padding };
    map.stop();
    if (prefersReducedMotion()) map.jumpTo(o);
    else map.flyTo({ ...o, duration: 2600, curve: 1.3, essential: false });
  };
  sm.recenter = (lat, lon, padding) => map.easeTo({ center: [lon, lat], padding, duration: dur(500) });
  sm.rotate = deg => { map.stop(); map.easeTo({ bearing: map.getBearing() + deg, duration: dur(320), easing: t => t * (2 - t) }); };
  sm.bearing = () => map.getBearing();

  sm.orbit = (on, cb) => {
    if (cb) orbitCb = cb;
    cancelAnimationFrame(orbitRaf);
    const was = sm.orbiting;
    sm.orbiting = !!on && !prefersReducedMotion();
    if (sm.orbiting) {
      let t0 = performance.now();
      const tick = t => { map.setBearing(map.getBearing() + (t - t0) * 0.004); t0 = t; orbitRaf = requestAnimationFrame(tick); };
      orbitRaf = requestAnimationFrame(tick);
    }
    if (was !== sm.orbiting && orbitCb) orbitCb(sm.orbiting);
  };

  sm.onPick = cb => { pickCb = cb; };

  sm.setLevels = (levels, selectedId) => view.setLevels(Object.fromEntries(levels), selectedId);

  sm.setZones = geo => { const s = map.getSource("stand-zones"); if (s) s.setData(geo || EMPTY); };
  // step 20 | 200 | 1000 (0 = none): fades in the layers of that return period and the smaller ones
  sm.setStep = (step, periods) => {
    sm.step = step;
    for (const y of ZONE_PERIODS) {
      const show = step > 0 && y <= step && periods.includes(y);
      if (!map.getLayer(`sz${y}`)) continue;
      map.setPaintProperty(`sz${y}`, "fill-opacity", show ? (y === step ? 0.68 : y === 20 ? 0.6 : 0.4) : 0);
      map.setPaintProperty(`sl${y}`, "line-opacity", show ? 0.9 : 0);
      map.setPaintProperty(`sl${y}`, "line-color", y === 1000 ? "#3b7fb0" : ZONE_HEX[20]);
    }
  };

  // labels for warned municipalities: items [{ lon, lat, name, word, level }] in priority order; overlapping ones are hidden
  sm.setLabels = items => {
    for (const l of sm.labels) l.marker.remove();
    sm.labels = items.map(it => {
      const el = document.createElement("div");
      el.className = `st-label l${it.level}`;
      el.innerHTML = '<b></b><span></span>';
      el.firstChild.textContent = it.name; el.lastChild.textContent = it.word;
      return { it, el, marker: new maplibregl.Marker({ element: el, anchor: "bottom", offset: [0, -6] }).setLngLat([it.lon, it.lat]).addTo(map) };
    });
    scheduleLabels();
  };
  function scheduleLabels() { if (!labelRaf) labelRaf = requestAnimationFrame(() => { labelRaf = 0; declutter(); }); }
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
