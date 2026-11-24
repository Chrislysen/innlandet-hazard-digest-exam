// A scripted check of the map side of "Stand here", run in a real browser by scripts/check_map.py (the page is opened
// with #selftest=1; nothing here is loaded otherwise). It drives the mode the way a person would and reads back what the
// map holds: layers, paint values, the camera, the pin, what is left after leaving. The result is written into the page as
// JSON. It makes no claim about how the map looks; that still takes eyes.
import { STORE_KEY } from "./myplaces.js";

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function until(cond, ms = 8000) {
  const t0 = performance.now();
  while (performance.now() - t0 < ms) { try { if (cond()) return true; } catch (e) { /* not yet */ } await sleep(50); }
  return false;
}
const square = (lon, lat, d = 0.00008) => ({ type: "Polygon", coordinates: [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d], [lon - d, lat + d], [lon - d, lat - d]]] });
const OWN_LAYERS = ["stand-warn", "stand-warn-glow", "stand-bld", "stand-wet", "stand-flomakt", "sz20", "sl20", "sz200", "sl200", "sz1000", "sl1000"];
const OWN_SOURCES = ["stand-zones", "stand-bld", "stand-wet", "stand-flomakt"];

export async function run({ view, stand, state }) {
  const map = view.map, checks = [], errors = [];
  const check = (name, ok, detail = "") => checks.push({ name, ok: !!ok, detail: String(detail) });
  window.addEventListener("error", e => errors.push(String(e.message || e)));
  window.addEventListener("unhandledrejection", e => errors.push(String(e.reason && e.reason.message || e.reason)));
  const $ = sel => document.querySelector(sel);
  const press = key => { const el = $(`[data-key="${key}"]`); if (el) el.click(); return !!el; };
  const moved = async () => { await until(() => !map.isMoving(), 15000); await sleep(1200); await until(() => !map.isMoving(), 8000); };
  const wide = () => document.getElementById("map-host").clientWidth >= 1000;
  const centre = () => {  // the middle of the part of the map the panels leave free, as the panel itself reports it
    const host = document.getElementById("map-host"), pad = stand.diagnostics().padding;
    return [pad.left + (host.clientWidth - pad.left - pad.right) / 2, pad.top + (host.clientHeight - pad.top - pad.bottom) / 2];
  };
  const pinOff = () => { const d = stand.diagnostics(), p = map.project([d.pin.lon, d.pin.lat]), c = centre(); return Math.hypot(p.x - c[0], p.y - c[1]); };
  const opacity = y => map.getPaintProperty(`sz${y}`, "fill-opacity");
  const sound = () => [map.getZoom(), map.getPitch(), map.getBearing(), map.getCenter().lng, map.getCenter().lat].every(Number.isFinite);

  try {
    if (!view.ok) { check("the map started", false, [...state.mapIssues].join(", ")); return finish(); }
    if (stand.active) stand.close();
    const before = { fill: JSON.stringify(map.getPaintProperty("muni-fill", "fill-opacity")), pitch: map.getPitch(), maxPitch: map.getMaxPitch(), layers: map.getStyle().layers.length };

    // ---- into the mode at the Hamar waterfront, 200-year flood
    // two saved places, as the browser's own store would hold them (taken out again at the end)
    const ownStore = localStorage.getItem(STORE_KEY);
    localStorage.setItem(STORE_KEY, JSON.stringify({ v: 1, seen: {}, places: [
      { id: "t1", name: "Testhytta", lat: 61.7712, lon: 9.5352, muni: "3437", muniName: "Sel", added: null },
      { id: "t2", name: "Testhjem", lat: 61.1153, lon: 10.4662, muni: "3405", muniName: "Lillehammer", added: null },
      { id: "t3", name: "Testnabo", lat: 61.1163, lon: 10.4672, muni: "3405", muniName: "Lillehammer", added: null }] }));  // a hundred metres from the one before
    stand.setFlood("200");
    const opening = stand.open({ preset: "hamar" });
    // Read straight after the call, before the browser has had a turn to tell the map that its frame changed: opening the
    // mode changes the frame, and a move worked out for the old size put the pin far off the middle (F32).
    const box = map.getContainer();
    check("the map takes the new size of its frame at once when the mode opens", map.transform.width === box.clientWidth && map.transform.height === box.clientHeight,
      `map ${map.transform.width}x${map.transform.height}, frame ${box.clientWidth}x${box.clientHeight}`);
    await opening;
    await moved();
    check("standing mode is on", stand.active && view.standing === true);
    const dots = () => [...document.querySelectorAll(".st-mine-pin")].map(e => e.textContent).sort().join(", ");
    check("the saved places are on the map as named dots", dots() === "Testhjem, Testhytta, Testnabo", dots());
    check("its layers and sources are there", OWN_LAYERS.filter(id => id !== "stand-flomakt").every(id => map.getLayer(id)) && ["stand-zones", "stand-bld", "stand-wet"].every(id => map.getSource(id)));
    const order = map.getStyle().layers.map(l => l.id);
    check("water is drawn under the buildings and over the base map", order.indexOf("topo") < order.indexOf("sz1000") && order.indexOf("sz1000") < order.indexOf("sz200")
      && order.indexOf("sz200") < order.indexOf("sz20") && order.indexOf("sz20") < order.indexOf("stand-bld") && order.indexOf("stand-bld") < order.indexOf("stand-wet"), order.join(" "));
    check("200-year flood: the 20- and 200-year areas are drawn, the 1000-year area is not", opacity(20) > 0.5 && opacity(200) > 0.5 && opacity(1000) === 0, `${opacity(20)} ${opacity(200)} ${opacity(1000)}`);
    check("the view is sound (no number missing)", sound(), `zoom ${map.getZoom()} pitch ${map.getPitch()}`);
    const where = () => { const d = stand.diagnostics(), p = map.project([d.pin.lon, d.pin.lat]), host = document.getElementById("map-host");
      return `${pinOff().toFixed(0)} px off; pin at ${p.x.toFixed(0)},${p.y.toFixed(0)} in ${host.clientWidth}x${host.clientHeight}, free part ${JSON.stringify(d.padding)}`; };
    check("the pin is in the middle of the free part of the map", pinOff() < 30, where());
    // on a wide window the controls on the map belong between the panel and the compass, not under them (F33)
    const rectOf = id => document.getElementById(id).getBoundingClientRect(), ctl = rectOf("st-controls"), panel = rectOf("st-a"), dial = rectOf("st-dial");
    check("the controls on the map lie between the panel and the compass", !wide() || (ctl.left >= panel.right - 1 && ctl.right <= dial.left + 1),
      `controls ${Math.round(ctl.left)}-${Math.round(ctl.right)}, panel ends ${Math.round(panel.right)}, compass starts ${Math.round(dial.left)}`);
    check("street level: zoom and tilt as asked", Math.abs(map.getZoom() - 16.3) < 0.15 && Math.abs(map.getPitch() - 56) < 2, `zoom ${map.getZoom().toFixed(2)} pitch ${map.getPitch().toFixed(0)}`);
    check("no municipality labels close to the ground", document.querySelectorAll(".st-label").length === 0, document.querySelectorAll(".st-label").length);
    check("exactly one pin", document.querySelectorAll(".st-pin").length === 1);

    // ---- buildings: three stand-ins, one in the 20-year band, one only in the 200-year band, one on dry ground
    const real = map.querySourceFeatures.bind(map);
    map.querySourceFeatures = (src, o) => (src === "stand-bld" ? [
      { id: 1, properties: { render_height: 9 }, geometry: square(11.06359, 60.79353) },
      { id: 2, properties: { render_height: 12 }, geometry: square(11.0729, 60.7890) },   // 44 m outside the 20-year area
      { id: 3, properties: { render_height: 6 }, geometry: square(11.10, 60.83) }] : real(src, o));
    await moved();
    map.fire("moveend");
    await until(() => { const w = stand.diagnostics().wet; return w.tested >= 3 && w.waiting === 0 && w.drawn === w.marked; }, 8000);
    let w = stand.diagnostics().wet;
    check("200-year flood: two of three buildings are marked, each in its own band", w.marked === 2 && w.bands[20] === 1 && w.bands[200] === 1 && !w.bands[1000], JSON.stringify(w));
    press("fl:20");
    await until(() => { const x = stand.diagnostics().wet; return x.tested >= 3 && x.waiting === 0 && x.marked === 1; }, 6000);
    w = stand.diagnostics().wet;
    check("20-year flood: only the building in the 20-year band is marked", w.marked === 1 && w.bands[20] === 1, JSON.stringify(w));
    check("20-year flood: only the 20-year area is drawn", opacity(20) > 0.5 && opacity(200) === 0 && opacity(1000) === 0, `${opacity(20)} ${opacity(200)} ${opacity(1000)}`);
    press("fl:1000");
    await until(() => stand.diagnostics().wet.marked === 2 && stand.diagnostics().wet.waiting === 0, 6000);
    check("1000-year flood: all three areas are drawn", opacity(20) > 0.5 && opacity(200) > 0.5 && opacity(1000) > 0.5, `${opacity(20)} ${opacity(200)} ${opacity(1000)}`);
    press("fl:0");
    await until(() => stand.diagnostics().wet.marked === 0, 6000);
    check("water off: nothing is drawn and no building is marked", opacity(20) === 0 && opacity(200) === 0 && opacity(1000) === 0 && stand.diagnostics().wet.marked === 0, JSON.stringify(stand.diagnostics().wet));
    press("fl:200");
    map.querySourceFeatures = real;

    // ---- the camera
    const had = press("zoom");
    await until(() => map.isMoving() || Math.abs(map.getZoom() - 13.2) < 0.2, 4000);
    await moved();
    check("zoomed out: the pin is still in the middle and the view is sound", sound() && pinOff() < 30 && Math.abs(map.getZoom() - 13.2) < 0.2,
      `${pinOff().toFixed(0)} px off, zoom ${map.getZoom().toFixed(2)}, button ${had ? "pressed" : "missing"}, panel says ${stand.diagnostics().zoom}`);
    press("zoom");
    await until(() => map.isMoving() || Math.abs(map.getZoom() - 16.3) < 0.15, 4000);
    await moved();
    check("back at street level", Math.abs(map.getZoom() - 16.3) < 0.15 && pinOff() < 30, `zoom ${map.getZoom().toFixed(2)}, ${pinOff().toFixed(0)} px off`);

    // ---- another place, by coordinates on high ground (Otta, about 290 m above the sea)
    stand.close();
    await stand.open({ lat: 61.7712, lon: 9.5352, raw: "61.7712,9.5352" });
    await moved();
    check("Otta: the pin is in the middle and the view is sound", sound() && pinOff() < 30, `${sound() ? pinOff().toFixed(0) + " px off" : "a number is missing"}, zoom ${map.getZoom()}`);
    check("Otta: NVE's calculation with a climate surcharge was chosen by itself", stand.climate() === "1");
    const ottaWarn = document.querySelector('#st-a [data-key^="area:"]');
    if (ottaWarn) {
      ottaWarn.click();
      await moved();
      const m = (await view.loadMunicipalities()).features.find(f => f.properties.id === "3437").properties.bbox;
      const host = document.getElementById("map-host"), inView = [[m[0], m[1]], [m[2], m[3]], [m[0], m[3]], [m[2], m[1]]].map(c => map.project(c));
      const mid = map.project([(m[0] + m[2]) / 2, (m[1] + m[3]) / 2]);
      check("show the area: the middle of the municipality is in view and the map is zoomed out to it", sound() && mid.x > 0 && mid.x < host.clientWidth && mid.y > 0 && mid.y < host.clientHeight && map.getZoom() < 12,
        `zoom ${map.getZoom().toFixed(2)}, middle at ${mid.x.toFixed(0)},${mid.y.toFixed(0)}, corners ${inView.map(p => `${p.x.toFixed(0)},${p.y.toFixed(0)}`).join(" ")}`);
      check("zoomed out to a municipality: its neighbours' labels are on the map", document.querySelectorAll(".st-label").length > 0, document.querySelectorAll(".st-label").length);
    } else check("show the area: a warning card with the button", false, "no warning card for Sel in the test feed");

    // ---- a phone-sized window: nothing sticks out, and neither the buttons nor the sheet cover the pin
    if (!wide()) {
      press("topin");
      await moved();
      const box = el => el.getBoundingClientRect();
      const hits = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
      const buttons = [...document.querySelectorAll("#st-controls button")].filter(b => b.offsetParent !== null).map(box);
      const dot = box(document.querySelector(".st-pin-dot")), sheet = box(document.getElementById("st-hud"));
      check("phone: every button on the map is inside the screen", buttons.length > 0 && buttons.every(b => b.left >= 0 && b.right <= window.innerWidth + 1), `${buttons.length} buttons, widest right edge ${Math.max(...buttons.map(b => b.right)).toFixed(0)} of ${window.innerWidth}`);
      check("phone: no button covers the pin", !buttons.some(b => hits(b, dot)), `pin at ${dot.left.toFixed(0)},${dot.top.toFixed(0)}`);
      check("phone: the sheet does not cover the pin", !hits(sheet, dot), `sheet top ${sheet.top.toFixed(0)}, pin bottom ${dot.bottom.toFixed(0)}`);
      check("phone: the page does not scroll sideways", document.documentElement.scrollWidth <= window.innerWidth + 1, `${document.documentElement.scrollWidth} of ${window.innerWidth}`);
      check("phone: the short answer is the first thing in the sheet", !!document.querySelector("#st-a .st-answer") && box(document.querySelector("#st-a .st-answer")).top < sheet.top + 140);
    }

    // ---- the first screen, the whole county: two saved places a hundred metres apart are one spot at this scale
    stand.close();
    await stand.open({ blank: true });
    await moved();
    await sleep(400);
    const names = [...document.querySelectorAll(".st-mine-pin b")].filter(e => e.offsetParent && e.getBoundingClientRect().width > 0).map(e => e.getBoundingClientRect());
    const cross = names.some((a, i) => names.some((b, j) => j > i && a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top));
    check("on the first screen every saved place has its dot, and no name lies on another", document.querySelectorAll(".st-mine-pin").length === 3 && !cross,
      `${document.querySelectorAll(".st-mine-pin").length} dots, ${names.length} names shown, ${document.querySelectorAll(".st-mine-at.flip").length} moved to the left, ${document.querySelectorAll(".st-mine-at.bare").length} dot only`);

    // ---- a place with no calculated zone nearby (Sjusjøen): NVE's coarse map is drawn in purple by itself, and says what it is
    stand.close();
    await stand.open({ lat: 61.153, lon: 10.6918, raw: "61.153,10.6918" });
    await moved();
    await until(() => !!map.getLayer("stand-flomakt"), 6000);
    const keys = () => ({ panel: document.querySelectorAll(".st-keyline").length, map: [...document.querySelectorAll(".st-mapkey")].filter(e => e.offsetParent).length });
    const drawn = !!map.getLayer("stand-flomakt") && map.getLayoutProperty("stand-flomakt", "visibility") !== "none";
    check("the purple layer is drawn where nothing is calculated nearby, with its key under the flood line", drawn && keys().panel === 1, `drawn ${drawn}, keys ${JSON.stringify(keys())}`);
    check("on a wide window the key is on the map as well", !wide() || keys().map === 1, JSON.stringify(keys()));
    const off = document.querySelector('[data-key="purple-off"]');
    if (off) off.click(); else document.querySelector('[data-key="flomakt"]').click();
    await sleep(300);
    const shown = () => !!map.getLayer("stand-flomakt") && map.getLayoutProperty("stand-flomakt", "visibility") !== "none";
    check("taking the purple layer away hides it and removes both keys", !shown() && keys().panel === 0 && keys().map === 0, `shown ${shown()}, keys ${JSON.stringify(keys())}`);

    // ---- out again: everything the mode added is gone and the ordinary map is as it was
    stand.close();
    await moved();
    check("after leaving: no layer or source of the mode is left", OWN_LAYERS.every(id => !map.getLayer(id)) && OWN_SOURCES.every(id => !map.getSource(id)),
      [...OWN_LAYERS.filter(id => map.getLayer(id)), ...OWN_SOURCES.filter(id => map.getSource(id))].join(" "));
    check("after leaving: the ordinary map's paint is back", JSON.stringify(map.getPaintProperty("muni-fill", "fill-opacity")) === before.fill && map.getStyle().layers.length === before.layers && map.getMaxPitch() === before.maxPitch);
    check("after leaving: no pin, label or saved-place dot is left, and the flag is off", document.querySelectorAll(".st-pin, .st-label, .st-mine-pin").length === 0 && !view.standing && !stand.active);
    if (ownStore === null) localStorage.removeItem(STORE_KEY); else localStorage.setItem(STORE_KEY, ownStore);
    check("after leaving: the view is sound", sound());
    // in and out twice more: nothing piles up
    for (let i = 0; i < 2; i++) { await stand.open({ preset: "lillehammer" }); await moved(); stand.close(); await sleep(300); }
    check("in and out twice more: nothing is left behind", OWN_LAYERS.every(id => !map.getLayer(id)) && OWN_SOURCES.every(id => !map.getSource(id)) && map.getStyle().layers.length === before.layers && document.querySelectorAll(".st-pin").length === 0);
  } catch (e) {
    check("the check ran to the end", false, String(e && e.stack || e));
  }
  return finish();

  function finish() {
    check("no error was thrown on the page", errors.length === 0, errors.join(" | "));
    check("the map did not give up", !state.mapIssues.has("mapFailed"), [...state.mapIssues].join(", "));
    const out = { width: window.innerWidth, height: window.innerHeight, wide: wide(), issues: [...state.mapIssues], checks };
    const pre = document.createElement("pre");
    pre.id = "selftest-result"; pre.hidden = true; pre.textContent = JSON.stringify(out);
    document.body.append(pre);
    document.body.setAttribute("data-selftest", checks.every(c => c.ok) ? "pass" : "fail");
    return out;
  }
}
