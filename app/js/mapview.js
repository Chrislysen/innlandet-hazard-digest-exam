// One persistent MapLibre map. Selection, day and layer changes update sources, paint and feature state; the map is
// never rebuilt for a language or day change. If WebGL is unavailable the app works without it.
import { LEVEL_HEX, LEVEL_LINE, SLIDE_HEX, ZONE_HEX, ZONE_PERIODS, getJSON, prefersReducedMotion } from "./util.js";

const TOPO = "https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/{z}/{y}/{x}.png";
const DEM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";
// NVE's own map image of "aktsomhetsområder for jord- og flomskred"; requested only while the layer is switched on.
// The map is drawn from a 10 m terrain model, so it is asked for in a few large images at about that resolution (512 px
// tiles, no finer than zoom 12) instead of many small ones: at street level that was 45 requests to NVE at a time, each
// redrawing the map when it arrived.
const AKT = "https://kart.nve.no/enterprise/rest/services/JordFlomskredAktsomhet/MapServer/export?bbox={bbox-epsg-3857}"
  + "&bboxSR=3857&imageSR=3857&size=512,512&format=png32&transparent=true&f=image";
const INNLANDET = [[8.0, 59.8], [12.9, 62.7]];
const EMPTY = { type: "FeatureCollection", features: [] };
const levelColour = ["match", ["coalesce", ["feature-state", "level"], 0],
  2, LEVEL_HEX[2], 3, LEVEL_HEX[3], 4, LEVEL_HEX[4], "rgba(0,0,0,0)"];
const levelLine = ["match", ["coalesce", ["feature-state", "level"], 0],
  2, LEVEL_LINE[2], 3, LEVEL_LINE[3], 4, LEVEL_LINE[4], "#1b2230"];

let munisP = null;
export function loadMunis() {  // fetched and parsed once; also used by the "Stand here" card when there is no map
  return munisP || (munisP = getJSON("data/municipalities.geojson").catch(() => { munisP = null; return null; }));
}

// Over terrain the map finds the ground under a point on the screen by reading a pixel back from the graphics card, and the
// read makes the page wait until the card has drawn everything it was given: 25 to 50 ms each time on a laptop's built-in
// graphics. MapLibre does it for every mouse move, press and release and every touch on the map, to give the event a
// position, also when nothing reads that position; and its scroll zoom does it for every step of the wheel. Here an event's
// position is worked out the first time something reads it. A press on the map reads it while the event is handled, before
// anything has moved, so it gets the same point as before. During one scroll the point found is reused while the pointer
// stays put (the zoom keeps that point under the pointer, so it would be found again). #lazy=0 leaves MapLibre's own way,
// for measuring (scripts/measure_map_motion.mjs).
export function lazyLngLat(find) {
  let found = null;
  const get = () => found || (found = find());
  const ll = Object.create(maplibregl.LngLat.prototype);
  for (const k of ["lng", "lat"]) {
    Object.defineProperty(ll, k, { enumerable: true, get: () => get()[k], set: v => { get()[k] = v; } });
  }
  return ll;
}
export function askGroundOnlyWhenNeeded(map) {
  const exact = map.unproject.bind(map);
  map.unproject = point => {
    const at = Array.isArray(point) ? [point[0], point[1]] : [point.x, point.y];  // the event may reuse its point object
    return lazyLngLat(() => exact(at));
  };
  const scroll = map.scrollZoom && map.scrollZoom._tr;
  if (!scroll || typeof scroll.unproject !== "function") return;
  const ground = scroll.unproject.bind(scroll);
  let last = null;
  for (const ev of ["mousedown", "touchstart", "dragstart"]) map.on(ev, () => { last = null; });  // another gesture moves the map
  scroll.unproject = point => {
    const x = Array.isArray(point) ? point[0] : point.x, y = Array.isArray(point) ? point[1] : point.y, now = performance.now();
    if (last && Math.abs(last.x - x) < 3 && Math.abs(last.y - y) < 3 && now - last.t < 400) { last.t = now; return last.ll; }
    last = { x, y, t: now, ll: ground(point) };
    return last.ll;
  };
}

export function createMapView(host, onIssue) {
  const view = { ok: false, mode: "2d", munis: null, issues: new Set() };
  const issue = kind => {  // reported asynchronously, so the caller always has the returned view first
    if (!view.issues.has(kind)) { view.issues.add(kind); queueMicrotask(() => onIssue(kind)); }
  };
  if (!window.maplibregl) { issue("mapFailed"); return stub(view); }
  let map;
  try {
    // test switch for the failure path: #nomap=1 behaves as if WebGL could not start
    const hashQ = new URLSearchParams(location.hash.slice(1));
    if (hashQ.get("nomap") === "1") throw new Error("map disabled by #nomap=1");
    // Smoothed edges (multisampling) only show on the edges of 3D buildings, and on a laptop's built-in graphics they
    // doubled the work of every frame in the street view (about 95 against 180 frames a second, measured on Intel graphics).
    // So they are off; #aa=1 turns them on, for comparing.
    const antialias = hashQ.get("aa") === "1";
    map = new maplibregl.Map({
      container: host, bounds: INNLANDET, fitBoundsOptions: { padding: 24 }, attributionControl: false,
      maxPitch: 60, pixelRatio: Math.min(window.devicePixelRatio || 1, 2), dragRotate: true,
      antialias,
      style: {
        version: 8,
        sources: {
          topo: { type: "raster", tiles: [TOPO], tileSize: 256, maxzoom: 18, attribution: "© Kartverket" },
          dem: { type: "raster-dem", tiles: [DEM], tileSize: 256, maxzoom: 14, encoding: "terrarium",
            attribution: "Terrain: Tilezen Joerd / AWS Open Data; Norway terrain data © Kartverket" },
          dem2: { type: "raster-dem", tiles: [DEM], tileSize: 256, maxzoom: 14, encoding: "terrarium" },  // hillshade has its own source
          muni: { type: "geojson", data: EMPTY, promoteId: "id", attribution: "Kommunegrenser: © Kartverket" },
          zones: { type: "geojson", data: EMPTY, attribution: "Flomsoner: Kilde: NVE" },
          akt: { type: "raster", tiles: [AKT], tileSize: 512, minzoom: 7, maxzoom: 12, attribution: "Aktsomhetskart skred: Kilde: NVE" },
          slides: { type: "geojson", data: EMPTY, attribution: "Skredhendelser: Kilde: NVE" },
        },
        layers: [
          { id: "bg", type: "background", paint: { "background-color": "#e9ece6" } },
          { id: "topo", type: "raster", source: "topo", paint: { "raster-saturation": -0.35, "raster-opacity": 0.9 } },
          { id: "shade", type: "hillshade", source: "dem2", paint: { "hillshade-exaggeration": 0.25 } },
          { id: "akt", type: "raster", source: "akt", layout: { visibility: "none" }, paint: { "raster-opacity": 0.6 } },
          { id: "muni-fill", type: "fill", source: "muni", paint: { "fill-color": levelColour,
            "fill-opacity": ["case", ["boolean", ["feature-state", "selected"], false], 0.18, 0.24] } },
          ...[1000, 200, 20].map(y => ({ id: `z${y}`, type: "fill", source: "zones",
            filter: ["==", ["get", "return_period"], y], paint: { "fill-color": ZONE_HEX[y], "fill-opacity": y === 20 ? 0.8 : 0.6 } })),
          { id: "muni-line", type: "line", source: "muni", paint: { "line-color": "#5b6474", "line-width": 0.6, "line-opacity": 0.7 } },
          { id: "muni-sel", type: "line", source: "muni", paint: { "line-color": levelLine,
            "line-width": ["case", ["boolean", ["feature-state", "selected"], false], 3, 0],
            "line-opacity": ["case", ["boolean", ["feature-state", "selected"], false], 1, 0] } },
          { id: "slides", type: "circle", source: "slides", layout: { visibility: "none" }, paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 2.2, 11, 4.5, 14, 7], "circle-color": SLIDE_HEX,
            "circle-stroke-color": "#fff", "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 7, 0.6, 12, 1.5] } },
        ],
      },
    });
  } catch (e) {
    issue("mapFailed");
    return stub(view);
  }
  view.ok = true;
  view.map = map;
  view.demTiles = DEM;
  if (new URLSearchParams(location.hash.slice(1)).get("lazy") !== "0") askGroundOnlyWhenNeeded(map);
  map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
  map.on("error", e => {
    const src = e && (e.sourceId || (e.source && e.source.id));
    if (src === "topo") issue("basemapDown");
    else if (src === "akt") issue("aktDown");
    else if (src === "stand-bld") issue("buildingsDown");
    else if (src === "stand-flomakt") issue("flomaktDown");
    else if (src === "dem" || src === "dem2") {
      // "Stand here" keeps its view when a terrain tile fails: the ground is drawn flat there, everything else still works
      if (view.standing) { issue("terrainGaps"); console.warn("terrain tile failed", e && e.error && e.error.message); }
      else { issue("terrainDown"); if (view.mode === "3d") view.setMode("2d"); }
    }
  });
  map.on("webglcontextlost", () => issue("mapFailed"));
  map.once("idle", () => {
    const ab = host.querySelector(".maplibregl-ctrl-attrib");
    if (ab) ab.classList.remove("maplibregl-compact-show");
  });
  new ResizeObserver(() => map.resize()).observe(host);
  // the inline style is ready long before tiles finish ("load" waits for tiles), so wait only for the style
  const loaded = new Promise(res => (map.style && map.style._loaded ? res() : map.once("style.load", res)));

  let outlinesP = null;
  view.loadMunicipalities = async () => {
    if (!view.munis) { view.munis = await loadMunis(); if (!view.munis) { view.munis = EMPTY; issue("outlinesDown"); } }
    return view.munis;
  };
  const outlines = () => outlinesP || (outlinesP = (async () => {
    await view.loadMunicipalities();
    await loaded;
    map.getSource("muni").setData(view.munis);
  })());
  const bboxOf = id => {
    const f = (view.munis || EMPTY).features.find(x => x.properties.id === id);
    return f ? [[f.properties.bbox[0], f.properties.bbox[1]], [f.properties.bbox[2], f.properties.bbox[3]]] : null;
  };

  view.setLevels = async (levels, selectedId) => {  // levels: {municipality id: level}
    await outlines();
    map.removeFeatureState({ source: "muni" });
    for (const [id, lv] of Object.entries(levels)) map.setFeatureState({ source: "muni", id }, { level: lv });
    if (selectedId) map.setFeatureState({ source: "muni", id: selectedId }, { selected: true, level: levels[selectedId] || 0 });
  };

  view.setZones = async (geojson, periods) => {
    await loaded;
    map.getSource("zones").setData(geojson || EMPTY);
    for (const y of ZONE_PERIODS) map.setLayoutProperty(`z${y}`, "visibility", periods.includes(y) ? "visible" : "none");
  };

  // landslide layers: NVE's susceptibility map image (online) and the registered events stored in app/data
  view.setLandslide = async (on, geojson) => {
    await loaded;
    map.setLayoutProperty("akt", "visibility", on.akt ? "visible" : "none");
    if (on.events && geojson) map.getSource("slides").setData(geojson);
    map.setLayoutProperty("slides", "visibility", on.events && geojson ? "visible" : "none");
  };

  view.frame = async (id, animate) => {
    await view.loadMunicipalities();
    map.resize();  // the panel may just have become visible; framing needs its real size
    const b = (id && bboxOf(id)) || INNLANDET;
    const narrow = host.clientWidth < 520;
    const pitch = view.mode === "3d" ? (narrow ? 30 : 40) : 0;
    const pad = narrow ? 24 : 48, below = (view.inset || 0) + (view.inset ? 8 : 0);  // below: the bottom sheet covers the map
    const cam = map.cameraForBounds(b, { padding: { top: pad + (narrow ? 40 : 0), left: pad, right: pad, bottom: pad + below }, bearing: 0 });
    if (!cam) return;
    const target = { center: cam.center, zoom: cam.zoom - (pitch ? 0.3 : 0), pitch, bearing: 0 };
    map.stop();  // a new selection interrupts an earlier flight
    if (!animate || prefersReducedMotion()) map.jumpTo(target);
    else map.easeTo({ ...target, duration: 800, essential: false });
  };

  view.setMode = mode => {
    if (mode === "3d" && view.issues.has("terrainDown")) mode = "2d";
    view.mode = mode;
    map.setTerrain(mode === "3d" ? { source: "dem", exaggeration: 1.0 } : null);
    const narrow = host.clientWidth < 520;
    const pitch = mode === "3d" ? (narrow ? 30 : 40) : 0;
    map.stop();
    if (prefersReducedMotion()) map.jumpTo({ pitch });
    else map.easeTo({ pitch, duration: 600, essential: false });
  };
  return view;
}

function stub(view) {
  return Object.assign(view, { loadMunicipalities: async () => null, setLevels: async () => {}, setZones: async () => {}, setLandslide: async () => {},
    frame: async () => {}, setMode: () => {} });
}
