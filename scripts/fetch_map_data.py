"""Fetch the static map data for the phone app into app/data/ (run once; needs network, HydAPI key in .env).

  municipalities.geojson   46 Innlandet municipality outlines (Kartverket kommuneinfo), coordinates rounded to ~10 m
  floodzones/<id>.geojson  NVE flood zones (20-, 200-, 1000-year) for municipalities that have them (Flomsoner2)
  mjosa.json               Mjøsa level at Hamar (HydAPI 2.101.0, NN1954 -> NN2000) and NVE's statistical flood levels
  sources.json             what came from where, when, and the required credits
"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hazard import config  # noqa: E402

OUT = ROOT / "app" / "data"
UA = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
KOMMUNE = "https://ws.geonorge.no/kommuneinfo/v1/kommuner/{id}"
ZONES = "https://kart.nve.no/enterprise/rest/services/Flomsoner2/MapServer/{layer}/query"
ZONE_LAYERS = {20: 14, 200: 17, 1000: 19}  # layer ids of Flomsone_<n>arsflom (without climate allowance)
HYDAPI = "https://hydapi.nve.no/api/v1/Observations"
NN1954_TO_NN2000_HAMAR = 0.21  # NVE report 3/2025, sect. 2.2
MJOSA_LEVELS_NN2000 = {"mean": 123.7, "5": 124.1, "10": 124.4, "20": 124.8, "50": 125.7, "100": 126.3, "200": 127.0,
                       "1000": 128.9}  # NVE report 3/2025, Table 1-1
DAILY_RANGES = [("2023-08-01", "2023-09-15"), ("2025-09-28", "2025-10-12")]  # Hans; Oct 2025 scenario
MJOSA_MUNICIPALITIES = ["3403", "3405", "3407", "3411", "3413", "3442"]  # Hamar, Lillehammer, Gjøvik, Ringsaker, Stange, Østre Toten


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


def municipalities():
    feats = []
    for mid, name in config.expected_municipalities().items():
        info = get(KOMMUNE.format(id=mid))
        area = get(KOMMUNE.format(id=mid) + "/omrade")["omrade"]
        bbox = info["avgrensningsboks"]["coordinates"][0]
        xs, ys = [p[0] for p in bbox], [p[1] for p in bbox]
        feats.append({"type": "Feature", "geometry": {"type": area["type"], "coordinates": rnd(area["coordinates"], 4)},
                      "properties": {"id": mid, "name": name, "center": info["punktIOmrade"]["coordinates"],
                                     "bbox": [min(xs), min(ys), max(xs), max(ys)]}})
        print("  municipality", mid, name)
    (OUT / "municipalities.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                                           ensure_ascii=False), encoding="utf-8")
    return feats


def floodzones(feats):
    d = OUT / "floodzones"
    d.mkdir(exist_ok=True)
    covered = {}
    for f in feats:
        p = f["properties"]
        env = ",".join(str(x) for x in p["bbox"])
        zones = []
        for years, layer in ZONE_LAYERS.items():
            q = urllib.parse.urlencode({"geometry": env, "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                                        "outSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "flomsoneid",
                                        "returnGeometry": "true", "geometryPrecision": 5,
                                        "maxAllowableOffset": 0.00004, "f": "geojson"})  # ~3 m simplification
            g = get(ZONES.format(layer=layer) + "?" + q, timeout=180)
            for z in g.get("features", []):
                z["properties"] = {"return_period": years, "flomsoneid": z["properties"].get("flomsoneid")}
                z["geometry"]["coordinates"] = rnd(z["geometry"]["coordinates"], 5)
                zones.append(z)
        if zones:
            (d / f"{p['id']}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": zones}), "utf-8")
            covered[p["id"]] = len(zones)
            print("  flood zones", p["id"], p["name"], len(zones))
    return covered


def mjosa():
    env = ROOT / ".env"
    key = None
    if env.exists():
        key = dict(l.strip().split("=", 1) for l in env.read_text(encoding="utf-8").splitlines() if "=" in l).get("NVE_HYDAPI_KEY")
    if not key:
        print("  no NVE_HYDAPI_KEY in .env: Mjøsa gauge skipped")
        return None
    h = {"X-API-Key": key, "Accept": "application/json"}
    latest = get(HYDAPI + "?" + urllib.parse.urlencode({"StationId": "2.101.0", "Parameter": "1000", "ResolutionTime": "0"}), h)
    obs = [o for o in latest["data"][0]["observations"] if o.get("value") is not None][-1]
    hans = get(HYDAPI + "?" + urllib.parse.urlencode({"StationId": "2.101.0", "Parameter": "1000", "ResolutionTime": "day",
                                                      "ReferenceTime": "2023-08-01/2023-09-15"}), h)
    peak = max((o for o in hans["data"][0]["observations"] if o.get("value") is not None), key=lambda o: o["value"])
    daily = {}
    for start, end in DAILY_RANGES:  # daily means around the real scenario dates, so the app can show "on that day"
        g = get(HYDAPI + "?" + urllib.parse.urlencode({"StationId": "2.101.0", "Parameter": "1000", "ResolutionTime": "day",
                                                       "ReferenceTime": f"{start}/{end}"}), h)
        daily.update({o["time"][:10]: round(o["value"] + NN1954_TO_NN2000_HAMAR, 2)
                      for o in g["data"][0]["observations"] if o.get("value") is not None})
    out = {"station": "2.101.0 Hamar (Mjøsa)", "datum": "NN2000",
           "conversion": f"NN2000 = NN1954 + {NN1954_TO_NN2000_HAMAR} m (NVE report 3/2025)",
           "latest": {"time": obs["time"], "nn1954": obs["value"], "nn2000": round(obs["value"] + NN1954_TO_NN2000_HAMAR, 2)},
           "hans_2023_peak": {"date": peak["time"][:10], "kind": "highest daily mean", "nn1954": peak["value"],
                              "nn2000": round(peak["value"] + NN1954_TO_NN2000_HAMAR, 2)},
           "daily_mean_nn2000": dict(sorted(daily.items())),
           "statistical_levels_nn2000": MJOSA_LEVELS_NN2000, "municipalities": MJOSA_MUNICIPALITIES,
           "note": "Statistical flood levels for the lake surface, not a forecast. Warning colours are set from river "
                   "flow per area and are not the same as these levels."}
    (OUT / "mjosa.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  Mjøsa", out["latest"], out["hans_2023_peak"])
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if "--only-mjosa" in sys.argv:  # refresh the gauge without refetching outlines and flood zones
        mjosa()
        sys.exit(0)
    feats = municipalities()
    covered = floodzones(feats)
    m = mjosa()
    (OUT / "sources.json").write_text(json.dumps({
        "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "municipality_outlines": {"source": "Kartverket kommuneinfo API", "url": KOMMUNE.format(id="{id}") + "/omrade",
                                  "credit": "© Kartverket"},
        "flood_zones": {"source": "NVE Flomsoner2", "url": ZONES.format(layer="{14,17,19}"), "credit": "Kilde: NVE",
                        "licence": "NLOD", "municipalities": covered},
        "water_level": {"source": "NVE HydAPI", "station": "2.101.0", "credit": "Kilde: NVE (HydAPI)", "licence": "NLOD",
                        "available": m is not None},
        "flood_levels": {"source": "NVE report 3/2025, Flomsonekart for Mjøsa, Table 1-1"},
        "basemap": {"source": "Kartverket topo (online tiles, not bundled)", "credit": "© Kartverket"},
        "terrain": {"source": "Terrarium elevation tiles (AWS Open Data, Tilezen/Joerd)",
                    "credit": "Terrain: Tilezen Joerd / AWS Open Data; includes data from Kartverket"},
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT, "on", date.today())
