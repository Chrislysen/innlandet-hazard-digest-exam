"""Fetch the static map data for the phone app into app/data/ (run once; needs network, HydAPI key in .env).

  municipalities.geojson   46 Innlandet municipality outlines (Kartverket kommuneinfo), coordinates rounded to ~10 m
  floodzones/<id>.geojson  NVE flood zones (20-, 200-, 1000-year) that intersect the municipality (Flomsoner2)
  floodzones/index.json    per municipality and return period: available, verified-empty, partial or unavailable
  floodzones/climate/<id>.geojson  the same for NVE's klima layers (zones with climate surcharge), each zone with
                           "climate": true; their index is the "climate" key of floodzones/index.json
  mjosa.json               Mjøsa level at Hamar (HydAPI 2.101.0, NN1954 -> NN2000) and NVE's statistical flood levels
  sources.json             what came from where, when (per source), with status and the required credits

  python scripts/fetch_map_data.py                 # everything
  python scripts/fetch_map_data.py --only-mjosa    # refresh the gauge only (updates its entry in sources.json)
  python scripts/fetch_map_data.py --only-climate  # add/refresh the climate-surcharge zones; plain zone files and
                                                   # municipalities.geojson are not touched. Writes nothing if any
                                                   # municipality could not be fetched in full (exit status 1)

Build-time dependency: shapely (requirements-build.txt), for the municipality-polygon intersection test. The pipeline
and the app do not need it.
"""
import json
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from shapely.geometry import shape
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hazard import config  # noqa: E402

OUT = ROOT / "app" / "data"
UA = {"User-Agent": "hazard-digest-student-project/1.0", "Accept": "application/json"}
KOMMUNE = "https://ws.geonorge.no/kommuneinfo/v1/kommuner/{id}"
ZONES = "https://kart.nve.no/enterprise/rest/services/Flomsoner2/MapServer/{layer}/query"
ZONE_LAYERS = {20: 14, 200: 17, 1000: 19}  # layer ids of Flomsone_<n>arsflom (without climate allowance)
CLIMATE_LAYERS = {20: 20, 200: 21, 1000: 22}  # layer ids of Flomsone_<n>arsflom_klima (with NVE's climate allowance)
CLIMATE_NOTE = ("NVE's flood zones with climate surcharge (klimapåslag) for the 20-, 200- and 1000-year floods, from "
                "the klima layers of Flomsoner2; stored separately from the zones without surcharge.")
CLIMATE_PAUSE = 0.3  # seconds between layer queries in the climate run
ZONE_FIELDS = "objectid,flomsoneid,gjentaksinterval,statuskartlegging,statusdato,opphav,globalid"
PAGE = 1000  # below the layers' maxRecordCount (2000)
HYDAPI = "https://hydapi.nve.no/api/v1/Observations"
NN1954_TO_NN2000_HAMAR = 0.21  # NVE report 3/2025, sect. 2.2
MJOSA_LEVELS_NN2000 = {"mean": 123.7, "5": 124.1, "10": 124.4, "20": 124.8, "50": 125.7, "100": 126.3, "200": 127.0,
                       "1000": 128.9}  # NVE report 3/2025, Table 1-1
DAILY_RANGES = [("2023-08-01", "2023-09-15"), ("2025-09-28", "2025-10-12")]  # Hans; Oct 2025 scenario
MJOSA_MUNICIPALITIES = ["3403", "3405", "3407", "3411", "3413", "3442"]  # Hamar, Lillehammer, Gjøvik, Ringsaker, Stange, Østre Toten


class SourceError(RuntimeError):
    """The provider answered, but not with usable data (ArcGIS error envelope, unexpected shape)."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get(url, headers=None, timeout=90, tries=4):
    for n in range(tries):  # Kartverket and NVE answer 502/503 now and then
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            if n == tries - 1 or (isinstance(e, urllib.error.HTTPError) and e.code < 500):
                raise
            time.sleep(3 * (n + 1))


def rnd(coords, nd):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], nd), round(coords[1], nd)]
    out = [rnd(c, nd) for c in coords]
    if out and isinstance(out[0][0], float):  # a ring: drop points that became identical
        out = [p for i, p in enumerate(out) if i == 0 or p != out[i - 1]]
    return out


def municipalities(write=True):
    """Writes the rounded outlines (unless write is False); returns them with the full-resolution polygon used for
    the intersection test."""
    feats, polys = [], {}
    for mid, name in config.expected_municipalities().items():
        info = get(KOMMUNE.format(id=mid))
        area = get(KOMMUNE.format(id=mid) + "/omrade")["omrade"]
        bbox = info["avgrensningsboks"]["coordinates"][0]
        xs, ys = [p[0] for p in bbox], [p[1] for p in bbox]
        polys[mid] = make_valid(shape({"type": area["type"], "coordinates": area["coordinates"]}))
        feats.append({"type": "Feature", "geometry": {"type": area["type"], "coordinates": rnd(area["coordinates"], 4)},
                      "properties": {"id": mid, "name": name, "center": info["punktIOmrade"]["coordinates"],
                                     "bbox": [min(xs), min(ys), max(xs), max(ys)]}})
        print("  municipality", mid, name)
    if write:
        (OUT / "municipalities.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                                               ensure_ascii=False), encoding="utf-8")
    return feats, polys


def query_layer(layer: int, bbox: list[float]) -> list[dict]:
    """All features of one layer whose geometry meets the bounding box, page by page. Raises on any provider error."""
    env = ",".join(str(x) for x in bbox)
    out, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"geometry": env, "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                                    "outSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": ZONE_FIELDS,
                                    "returnGeometry": "true", "geometryPrecision": 5,
                                    "maxAllowableOffset": 0.00004,  # ~3 m simplification
                                    "orderByFields": "objectid", "resultOffset": offset, "resultRecordCount": PAGE,
                                    "f": "geojson"})
        g = get(ZONES.format(layer=layer) + "?" + q, timeout=180)
        if not isinstance(g, dict) or "error" in g:  # ArcGIS reports errors with HTTP 200
            raise SourceError(f"layer {layer}: {json.dumps(g.get('error') if isinstance(g, dict) else g)[:300]}")
        if not isinstance(g.get("features"), list):
            raise SourceError(f"layer {layer}: no feature list in the response")
        out += g["features"]
        more = g.get("exceededTransferLimit") or (g.get("properties") or {}).get("exceededTransferLimit")
        if not more:
            return out
        if not g["features"]:
            raise SourceError(f"layer {layer}: transfer limit reported but an empty page returned at offset {offset}")
        offset += len(g["features"])


def municipality_zones(p, poly, layers, extra=None, pause=0.0):
    """One municipality, the given layers: (zones kept, state per return period, errors, bbox candidates). A failed
    layer is 'unavailable', never an empty result. extra is added to each kept zone's properties."""
    zones, periods, errors, bbox_hits = [], {}, [], 0
    for years, layer in layers.items():
        if pause:
            time.sleep(pause)
        try:
            got = query_layer(layer, p["bbox"])
        except (SourceError, urllib.error.URLError, TimeoutError, ValueError) as e:
            periods[str(years)] = "unavailable"
            errors.append(f"{years}-year: {str(e)[:200]}")
            continue
        bbox_hits += len(got)
        keep = [z for z in got if z.get("geometry") and poly.intersects(make_valid(shape(z["geometry"])))]
        periods[str(years)] = "available" if keep else "verified-empty"
        for z in keep:
            props = z.get("properties") or {}
            z["properties"] = {"return_period": years, "layer": layer,
                               **{k: props.get(k) for k in ZONE_FIELDS.split(",")}, **(extra or {})}
            z["geometry"]["coordinates"] = rnd(z["geometry"]["coordinates"], 5)
            zones.append(z)
    return zones, periods, errors, bbox_hits


def municipality_status(periods, zones):
    states = set(periods.values())
    if "unavailable" in states:
        return "partial" if "available" in states else "unavailable"
    return "available" if zones else "verified-empty"


def floodzones(feats, polys):
    """Keep only zones whose geometry intersects the municipality polygon (not just its bounding box). Geometry is
    not clipped: a zone crossing the boundary is stored whole, as NVE published it. Everything is written to a new
    directory that replaces the old one only when complete, so a run never leaves a mix of old and new files. The
    climate files and their index entry (see climate_floodzones) are carried over unchanged."""
    tmp = OUT / "floodzones.new"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    index = {"generated": now(), "source": {str(y): ZONES.format(layer=l).rsplit("/", 1)[0] for y, l in ZONE_LAYERS.items()},
             "method": "bounding-box query, then shapely intersects() with the full-resolution Kartverket municipality "
                       "polygon (make_valid applied); zones are stored whole, not clipped",
             "states": {"available": "at least one zone intersects the municipality",
                        "verified-empty": "the query succeeded and no zone intersects the municipality",
                        "partial": "some return periods could not be fetched",
                        "unavailable": "the request failed; nothing is known"},
             "municipalities": {}}
    for f in feats:
        p = f["properties"]
        poly = polys[p["id"]]
        zones, periods, errors, bbox_hits = municipality_zones(p, poly, ZONE_LAYERS)
        status = municipality_status(periods, zones)
        if zones:
            (tmp / f"{p['id']}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": zones}), "utf-8")
        index["municipalities"][p["id"]] = {"name": p["name"], "status": status, "periods": periods,
                                            "features": len(zones), "bbox_candidates": bbox_hits,
                                            "retrieved": now(), "error": "; ".join(errors) or None}
        print(f"  flood zones {p['id']} {p['name']:16} {status:15} kept {len(zones):4} of {bbox_hits:4} in bbox  {periods}")
    old = OUT / "floodzones"
    if (old / "climate").is_dir():
        shutil.copytree(old / "climate", tmp / "climate")
    if (old / "index.json").exists():
        carried = json.loads((old / "index.json").read_text(encoding="utf-8")).get("climate")
        if carried:
            index["climate"] = carried
    (tmp / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    if old.exists():
        shutil.rmtree(OUT / "floodzones.old", ignore_errors=True)
        old.rename(OUT / "floodzones.old")
    tmp.rename(old)
    shutil.rmtree(OUT / "floodzones.old", ignore_errors=True)
    return index


def climate_floodzones(feats, polys):
    """The same selection as floodzones() for NVE's klima layers (20, 21, 22): bounding-box query, then intersects with
    the full-resolution municipality polygon, zones stored whole. Files go to floodzones/climate.new/<id>.geojson with
    "climate": true on every zone; nothing existing is touched until install_climate(). Returns (index block, dir)."""
    tmp = OUT / "floodzones" / "climate.new"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    block = {"generated": now(),
             "source": {str(y): ZONES.format(layer=l).rsplit("/", 1)[0] for y, l in CLIMATE_LAYERS.items()},
             "note": CLIMATE_NOTE, "municipalities": {}}
    for f in feats:
        p = f["properties"]
        zones, periods, errors, _ = municipality_zones(p, polys[p["id"]], CLIMATE_LAYERS, {"climate": True}, CLIMATE_PAUSE)
        status = municipality_status(periods, zones)
        if zones:
            (tmp / f"{p['id']}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": zones}), "utf-8")
        block["municipalities"][p["id"]] = {"name": p["name"], "status": status, "periods": periods,
                                            "features": len(zones), "retrieved": now(), "error": "; ".join(errors) or None}
        print(f"  climate zones {p['id']} {p['name']:16} {status:15} kept {len(zones):4}  {periods}")
    return block, tmp


def _text_roundtrip(path: Path):
    """(document, newline) of a JSON file this script writes with indent=1; refuses a file whose bytes it could not
    reproduce, so adding a key never alters what is already there."""
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    doc = json.loads(raw)
    if json.dumps(doc, ensure_ascii=False, indent=1).replace("\n", nl) != raw:
        raise SourceError(f"{path.name} is not in the format this script writes; not rewriting it")
    return doc, nl


def _write_json(path: Path, doc, nl: str):
    tmp = path.with_name(path.name + ".new")
    tmp.write_bytes(json.dumps(doc, ensure_ascii=False, indent=1).replace("\n", nl).encode("utf-8"))
    tmp.replace(path)


def climate_source(block) -> dict:
    ms = block["municipalities"]
    return {"source": "NVE Flomsoner2, klima layers (flood zones with climate surcharge)",
            "url": ZONES.format(layer="{20,21,22}"), "credit": "Kilde: NVE. Norsk lisens for offentlige data (NLOD)", "licence": "NLOD",
            "retrieved": block["generated"], "dir": "floodzones/climate",
            "status": "ok" if all(v["status"] in ("available", "verified-empty") for v in ms.values()) else "incomplete",
            "municipalities": {k: v["features"] for k, v in ms.items()
                               if v["status"] in ("available", "partial") and v["features"]}}


def install_climate(block, tmp: Path):
    """Replace floodzones/climate with the new files and add (or replace) the "climate" key of index.json and the
    climate entry of sources.json. Refuses, touching nothing, if any municipality could not be fetched in full."""
    failed = {k: v["error"] for k, v in block["municipalities"].items() if v["status"] in ("partial", "unavailable")}
    index_file, sources_file = OUT / "floodzones" / "index.json", OUT / "sources.json"
    index, index_nl = _text_roundtrip(index_file)
    sources, sources_nl = _text_roundtrip(sources_file)
    if failed:
        shutil.rmtree(tmp, ignore_errors=True)
        raise SourceError(f"{len(failed)} municipalities not fetched in full, nothing written: {failed}")
    index["climate"] = block
    sources["flood_zones"]["climate"] = climate_source(block)
    dest = OUT / "floodzones" / "climate"
    shutil.rmtree(OUT / "floodzones" / "climate.old", ignore_errors=True)
    if dest.exists():
        dest.rename(OUT / "floodzones" / "climate.old")
    tmp.rename(dest)
    shutil.rmtree(OUT / "floodzones" / "climate.old", ignore_errors=True)
    _write_json(index_file, index, index_nl)
    _write_json(sources_file, sources, sources_nl)


def _series_meta(series: dict, resolution: str) -> dict:
    """HydAPI states method, unit and series version; the resolution is the one we requested (not echoed back)."""
    return {"requested_resolution": resolution,
            **{k: series.get(k) for k in ("method", "unit", "parameterName", "serieVersionNo", "observationCount")}}


def mjosa():
    env = ROOT / ".env"
    key = None
    if env.exists():
        key = dict(l.strip().split("=", 1) for l in env.read_text(encoding="utf-8").splitlines() if "=" in l).get("NVE_HYDAPI_KEY")
    if not key:
        print("  no NVE_HYDAPI_KEY in .env: Mjøsa gauge skipped")
        return None
    h = {"X-API-Key": key, "Accept": "application/json"}
    retrieved = now()
    latest_s = get(HYDAPI + "?" + urllib.parse.urlencode({"StationId": "2.101.0", "Parameter": "1000", "ResolutionTime": "0"}), h)["data"][0]
    obs = [o for o in latest_s["observations"] if o.get("value") is not None][-1]
    daily, series = {}, {"latest": _series_meta(latest_s, "0 (instantaneous)")}
    requested = {}
    for start, end in DAILY_RANGES:  # daily means around the real scenario dates, so the app can show "on that day"
        s = get(HYDAPI + "?" + urllib.parse.urlencode({"StationId": "2.101.0", "Parameter": "1000", "ResolutionTime": "day",
                                                       "ReferenceTime": f"{start}/{end}"}), h)["data"][0]
        got = [o for o in s["observations"] if o.get("value") is not None]
        daily.update({o["time"][:10]: round(o["value"] + NN1954_TO_NN2000_HAMAR, 2) for o in got})
        series[f"daily_{start}_{end}"] = _series_meta(s, "day")
        span = [(date.fromisoformat(start) + timedelta(days=i)).isoformat()
                for i in range((date.fromisoformat(end) - date.fromisoformat(start)).days + 1)]
        have = {o["time"][:10] for o in got}
        requested[f"{start}/{end}"] = {"days_requested": len(span), "days_with_value": len(have),
                                       "missing_days": [d for d in span if d not in have]}
        if start == "2023-08-01":
            peak = max(got, key=lambda o: o["value"])
    out = {"station": "2.101.0 Hamar (Mjøsa)", "datum": "NN2000",
           "conversion": f"NN2000 = NN1954 + {NN1954_TO_NN2000_HAMAR} m (NVE report 3/2025)",
           "retrieved": retrieved, "latest_time": obs["time"],
           "latest": {"time": obs["time"], "nn1954": obs["value"], "nn2000": round(obs["value"] + NN1954_TO_NN2000_HAMAR, 2),
                      "quality": obs.get("quality"), "correction": obs.get("correction"),
                      "note": "saved observation at the time of retrieval, not a live value"},
           "hans_2023_peak": {"date": peak["time"][:10], "kind": "highest daily mean",
                              "window": "2023-08-01/2023-09-15", "nn1954": peak["value"],
                              "nn2000": round(peak["value"] + NN1954_TO_NN2000_HAMAR, 2)},
           "daily_mean_nn2000": dict(sorted(daily.items())),
           "daily_mean_coverage": requested,
           "series": series,
           "statistical_levels_nn2000": MJOSA_LEVELS_NN2000, "municipalities": MJOSA_MUNICIPALITIES,
           "note": "Statistical flood levels for the lake surface, not a forecast. Warning colours are set from river "
                   "flow per area and are not the same as these levels."}
    (OUT / "mjosa.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  Mjøsa", out["latest"], out["hans_2023_peak"])
    return out


def water_level_source(m) -> dict:
    return {"source": "NVE HydAPI", "station": "2.101.0", "credit": "Kilde: NVE (HydAPI). NLOD", "licence": "NLOD",
            "available": m is not None, "status": "ok" if m else "skipped (no key)",
            "retrieved": m["retrieved"] if m else None}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if "--only-mjosa" in sys.argv:  # refresh the gauge without refetching outlines and flood zones
        m = mjosa()
        sp = OUT / "sources.json"
        s = json.loads(sp.read_text(encoding="utf-8"))
        s["water_level"] = water_level_source(m)
        sp.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        sys.exit(0)
    if "--only-climate" in sys.argv:  # add the climate-surcharge zones without refetching outlines or the plain zones
        feats, polys = municipalities(write=False)
        try:
            install_climate(*climate_floodzones(feats, polys))
        except SourceError as e:
            sys.exit(f"climate zones not written: {e}")
        sys.exit(0)
    t_outlines = now()
    feats, polys = municipalities()
    zi = floodzones(feats, polys)
    m = mjosa()
    (OUT / "sources.json").write_text(json.dumps({
        "retrieved": now(),  # end of the whole run; each source below has its own time
        "municipality_outlines": {"source": "Kartverket kommuneinfo API", "url": KOMMUNE.format(id="{id}") + "/omrade",
                                  "credit": "© Kartverket", "licence": "CC BY 4.0", "status": "ok", "retrieved": t_outlines},
        "flood_zones": {"source": "NVE Flomsoner2", "url": ZONES.format(layer="{14,17,19}"),
                        "credit": "Kilde: NVE. Norsk lisens for offentlige data (NLOD)", "licence": "NLOD", "retrieved": zi["generated"], "index": "floodzones/index.json",
                        "status": "ok" if all(v["status"] in ("available", "verified-empty")
                                              for v in zi["municipalities"].values()) else "incomplete",
                        "municipalities": {k: v["features"] for k, v in zi["municipalities"].items()
                                           if v["status"] in ("available", "partial") and v["features"]},
                        **({"climate": climate_source(zi["climate"])} if "climate" in zi else {})},
        "water_level": water_level_source(m),
        "flood_levels": {"source": "NVE report 3/2025, Flomsonekart for Mjøsa, Table 1-1"},
        "basemap": {"source": "Kartverket topo (online tiles, not bundled)", "credit": "© Kartverket (CC BY 4.0), kartverket.no", "licence": "CC BY 4.0"},
        "terrain": {"source": "Terrarium elevation tiles (AWS Open Data, Tilezen/Joerd)",
                    "credit": "Terrain: Tilezen Joerd / AWS Open Data; Norway terrain data © Kartverket (CC BY 4.0)",
                    "licence": "Norway terrain data: CC BY 4.0 (Kartverket digital terrain model, as the Joerd attribution list states)"},
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT, "on", date.today())
