"""Fetch NVE's registered landslide events for the app into app/data/landslide/ (run once; needs network).

  events.json   registered events of the kinds NVE's landslide warning covers (jordskred, flomskred, sørpeskred and
                unspecified løsmasseskred) inside the 46 Innlandet municipalities: position, kind, year, the position
                accuracy NVE registered, municipality. No names, descriptions or consequence fields are kept.

  python scripts/fetch_landslide_data.py

These are events that have been reported and registered (NVE, Skredhendelser), not a hazard map and not a forecast:
many slides are never registered, and a place without events is not thereby safe. The susceptibility map
(JordFlomskredAktsomhet) is shown in the app as NVE's own map image and is not stored here.

Build-time dependency: shapely (requirements-build.txt), for the municipality membership test.
"""
import json
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_map_data import PAGE, SourceError, get, now  # noqa: E402

OUT = ROOT / "app" / "data" / "landslide"
LAYER = "https://kart.nve.no/enterprise/rest/services/Skredhendelser2/MapServer/0"
SUSCEPTIBILITY = "https://kart.nve.no/enterprise/rest/services/JordFlomskredAktsomhet/MapServer"
KINDS = (133, 140, 142, 144, 145)  # sørpeskred, løsmasseskred uspes., flomskred, jordskred, jordskred uspes.
FIELDS = "objectid,skredtype,skredtidspunkt,noyposisjon,noyskredtidspunkt,regstatus"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MARGIN = 0.1  # degrees added around the municipality outlines in the query box


def kind_names() -> dict[int, str]:
    """NVE's own names for the kinds, from the layer's coded-value domain."""
    meta = get(LAYER + "?f=json")
    dom = next(f["domain"] for f in meta["fields"] if f["name"] == "skredtype")
    names = {c["code"]: c["name"] for c in dom["codedValues"]}
    missing = [k for k in KINDS if k not in names]
    if missing:
        raise SourceError(f"kind codes not in NVE's domain any more: {missing}")
    return {k: names[k] for k in KINDS}


def query_box(geometries) -> str:
    """Envelope of all municipality outlines plus MARGIN, as "xmin,ymin,xmax,ymax". Membership is decided afterwards
    against the polygons, so the box only has to cover them."""
    xs0, ys0, xs1, ys1 = zip(*(shape(g).bounds for g in geometries))
    return ",".join(f"{v:.3f}" for v in (min(xs0) - MARGIN, min(ys0) - MARGIN, max(xs1) + MARGIN, max(ys1) + MARGIN))


def fetch_all(box: str) -> list[dict]:
    feats, offset = [], 0
    while True:
        q = urllib.parse.urlencode({
            "where": f"skredtype IN ({','.join(map(str, KINDS))})", "geometry": box,
            "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
            "outFields": FIELDS, "outSR": 4326, "orderByFields": "objectid", "resultOffset": offset,
            "resultRecordCount": PAGE, "f": "json"})
        d = get(f"{LAYER}/query?{q}")
        if "error" in d or "features" not in d:
            raise SourceError(f"NVE answered without features: {str(d)[:200]}")
        feats += d["features"]
        if not d.get("exceededTransferLimit") or not d["features"]:
            return feats
        offset += len(d["features"])


def main():
    names = kind_names()
    outlines = json.loads((ROOT / "app" / "data" / "municipalities.geojson").read_text(encoding="utf-8"))["features"]
    munis = [(f["properties"]["id"], make_valid(shape(f["geometry"]))) for f in outlines]
    raw = fetch_all(query_box(f["geometry"] for f in outlines))
    events, outside, no_geom, seen = [], 0, 0, set()
    for f in raw:
        a, g = f["attributes"], f.get("geometry")
        if a["objectid"] in seen:
            continue
        seen.add(a["objectid"])
        if not g or g.get("x") is None:
            no_geom += 1
            continue
        p = Point(g["x"], g["y"])
        mid = next((i for i, poly in munis if poly.covers(p)), None)
        if mid is None:
            outside += 1
            continue
        t = a.get("skredtidspunkt")
        # epoch milliseconds, negative before 1970 (fromtimestamp cannot take those on Windows)
        year = (EPOCH + timedelta(milliseconds=t)).year if isinstance(t, (int, float)) else None
        events.append([round(g["x"], 5), round(g["y"], 5), a["skredtype"], year, a.get("noyposisjon"), mid])
    events.sort(key=lambda e: (e[5], e[3] or 0, e[0], e[1]))
    per_muni = {}
    for e in events:
        per_muni[e[5]] = per_muni.get(e[5], 0) + 1
    OUT.mkdir(parents=True, exist_ok=True)
    doc = {
        "retrieved": now(), "source": "NVE Skredhendelser (registered landslide events)", "url": LAYER + "/query",
        "credit": "Kilde: NVE", "kinds": {str(k): v for k, v in names.items()},
        "columns": ["lon", "lat", "kind", "year", "position_accuracy", "municipality_id"],
        "note": "Registered events only. Many slides are never registered; a place without events is not thereby "
                "safe. Position accuracy is the value NVE registered (text, may be missing).",
        "counts": {"from_nve_in_bbox": len(raw), "kept": len(events), "outside_innlandet": outside,
                   "without_position": no_geom, "per_municipality": dict(sorted(per_muni.items()))},
        "events": events,
    }
    (OUT / "events.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    src_file = ROOT / "app" / "data" / "sources.json"
    src = json.loads(src_file.read_text(encoding="utf-8"))
    src["landslide_events"] = {"source": doc["source"], "url": doc["url"], "credit": doc["credit"], "licence": "NLOD",
                               "retrieved": doc["retrieved"], "status": "ok", "file": "landslide/events.json",
                               "kept": len(events)}
    src["landslide_susceptibility"] = {
        "source": "NVE JordFlomskredAktsomhet (aktsomhetsområder for jord- og flomskred)", "url": SUSCEPTIBILITY,
        "credit": "Kilde: NVE", "licence": "NLOD", "use": "online map image only (export), not stored", "checked": now()}
    src_file.write_text(json.dumps(src, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(raw)} from NVE, kept {len(events)} in {len(per_muni)} municipalities, "
          f"{outside} outside Innlandet, {no_geom} without position")


if __name__ == "__main__":
    main()
