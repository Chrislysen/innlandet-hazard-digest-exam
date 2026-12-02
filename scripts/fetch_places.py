"""Fetch named places in Innlandet for the app's offline place search (run once; needs network).

  app/data/places.json   places where people live (towns, built-up areas, villages, hamlets, districts, housing areas)
                         from Kartverket's place-name register, plus the 46 municipalities from municipalities.geojson.
                         Columnar rows: [name, type, municipality_id, lat, lon]. The app searches this file in the
                         browser; nothing a user types is ever sent anywhere.

  python scripts/fetch_places.py

The municipality of each place is decided by the municipality polygons (not by the API's own field); places outside all
46 polygons are dropped. On any failure nothing is written and the exit code is non-zero.

Build-time dependency: shapely (requirements-build.txt), for the municipality membership test.
"""
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.prepared import prep
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "data"
BASE = "https://api.kartverket.no/stedsnavn/v1"  # ws.geonorge.no/stedsnavn/v1 is a proxy to this
UA = {"User-Agent": "hazard-digest-student-project/1.0", "Accept": "application/json"}
COUNTY = "34"
PAGE = 500  # the API's maximum per page
DELAY = 0.4  # seconds between requests
# object type codes (see /navneobjekttyper), most town-like first: the order is also the ranking order in the app
TYPES = {"by": "Town", "tettsted": "Built-up area", "tettbebyggelse": "Settlement", "tettsteddel": "Part of a built-up area",
         "bydel": "City district", "bygdelagBygd": "Village", "grend": "Hamlet", "boligfelt": "Housing area"}
KOMMUNE = ("kommune", "Municipality")
# spellings the register accepts or prioritises (not historisk, privat or a bare foreslått/uvurdert alternative)
SPELLINGS = {"godkjent og prioritert", "godkjent", "vedtatt", "foreslått og prioritert", "uvurdert og prioritert"}
DUP_METRES = 300


class SourceError(RuntimeError):
    """The provider answered, but not with usable data."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get(path: str, params=(), tries=4, timeout=60):
    url = f"{BASE}/{path}?{urllib.parse.urlencode(list(params))}"
    for n in range(tries):
        time.sleep(DELAY)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            if n == tries - 1 or (isinstance(e, urllib.error.HTTPError) and e.code < 500):
                raise
            time.sleep(3 * (n + 1))


def haversine(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(a))


def type_labels() -> dict[str, str]:
    """The register's own Norwegian names for the object types; also checks that every code still exists."""
    d = get("navneobjekttyper")
    names = {t["navneobjekttypekode"]: t["navneobjekttype"] for t in d}
    missing = [c for c in [*TYPES, KOMMUNE[0]] if c not in names]
    if missing:
        raise SourceError(f"object types not in the register any more: {missing}")
    return names


def fetch_type(code: str) -> list[dict]:
    """All places of one type in the county, one per place number (the API repeats some)."""
    places, got, side = {}, 0, 1
    while True:
        d = get("sted", [("fnr", COUNTY), ("navneobjekttype", code), ("treffPerSide", PAGE), ("side", side)])
        if not isinstance(d, dict) or not isinstance(d.get("navn"), list) or "metadata" not in d:
            raise SourceError(f"{code}: unexpected answer: {str(d)[:200]}")
        for p in d["navn"]:
            places.setdefault(p["stedsnummer"], p)
        got += len(d["navn"])
        if len(d["navn"]) < PAGE:
            break
        side += 1
    if got != d["metadata"]["totaltAntallTreff"]:
        raise SourceError(f"{code}: read {got} entries, the API reports {d['metadata']['totaltAntallTreff']}")
    return list(places.values())


def main() -> int:
    feats = json.loads((DATA / "municipalities.geojson").read_text(encoding="utf-8"))["features"]
    munis = [(f["properties"]["id"], f["properties"]["name"], f["properties"]["center"],
              prep(make_valid(shape(f["geometry"])))) for f in feats]
    if len(munis) != 46:
        raise SourceError(f"expected 46 municipality polygons, found {len(munis)}")
    ids = {m[0] for m in munis}
    labels = type_labels()

    cand, c = [], {"api_places": 0, "no_position": 0, "no_official_spelling": 0, "outside_innlandet": 0,
                   "municipality_differs_from_api": 0, "duplicates": 0, "kommune_centre_outside_polygon": 0}
    per_type = {}
    for code in TYPES:
        places = fetch_type(code)
        per_type[code] = {"api_places": len(places), "kept": 0}
        c["api_places"] += len(places)
        for p in places:
            if p.get("stedstatus") != "aktiv":
                continue
            rp = p.get("representasjonspunkt") or {}
            lat, lon = rp.get("nord"), rp.get("øst")
            if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
                c["no_position"] += 1
                continue
            names = list(dict.fromkeys(s["skrivemåte"].strip() for s in p["stedsnavn"]
                                       if s["skrivemåtestatus"] in SPELLINGS and s["skrivemåte"].strip()))
            if not names:
                c["no_official_spelling"] += 1
                continue
            pt = Point(lon, lat)
            hit = [m for m in munis if m[3].covers(pt)]
            if not hit:
                c["outside_innlandet"] += 1
                continue
            api_ids = {k["kommunenummer"] for k in p.get("kommuner", [])}
            api_hit = [m for m in hit if m[0] in api_ids]
            mid = (api_hit or hit)[0][0]  # a point on a shared border: prefer the API's municipality
            if mid not in api_ids:
                c["municipality_differs_from_api"] += 1
            per_type[code]["kept"] += 1
            cand += [(n, code, mid, lat, lon) for n in names]

    for mid, name, (lon, lat), poly in munis:
        if not poly.covers(Point(lon, lat)):
            c["kommune_centre_outside_polygon"] += 1
        cand.append((name, KOMMUNE[0], mid, lat, lon))

    rank = {KOMMUNE[0]: -1, **{k: i for i, k in enumerate(TYPES)}}
    cand.sort(key=lambda r: (rank[r[1]], r[0], r[2], r[3], r[4]))
    kept, by_key = [], {}
    for r in cand:
        near = by_key.setdefault((r[0].casefold(), r[2]), [])
        if any(haversine(r[3], r[4], k[3], k[4]) <= DUP_METRES for k in near):
            c["duplicates"] += 1
            continue
        near.append(r)
        kept.append(r)
    kept.sort(key=lambda r: (r[2], r[0].casefold(), rank[r[1]], r[3], r[4]))

    rows = [[n, t, m, round(la, 5), round(lo, 5)] for n, t, m, la, lo in kept]
    final = {}
    for r in rows:
        final[r[1]] = final.get(r[1], 0) + 1
    types = {KOMMUNE[0]: {"nb": "Kommune", "en": KOMMUNE[1]}, **{k: {"nb": labels[k], "en": en} for k, en in TYPES.items()}}
    doc = {
        "retrieved": now(), "source": "Kartverket stedsnavn (open place-name API) and the app's municipality file",
        "url": f"{BASE}/sted", "credit": "© Kartverket", "types": types,
        "columns": ["name", "type", "municipality_id", "lat", "lon"],
        "note": "Places where people live, by the register's spelling, plus the 46 municipalities (position = their "
                "centre). Municipality = the polygon the position lies in. Not every address or farm is listed.",
        "counts": {**c, "api_per_type": {k: v["api_places"] for k, v in per_type.items()}, "rows_per_type": final, "kept": len(rows)}, "rows": rows,
    }
    if not set(ids) <= {r[2] for r in rows if r[1] == KOMMUNE[0]}:
        raise SourceError("a municipality is missing from the output")

    out = DATA / "places.json"
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, out)

    # sources.json is stored with CRLF line endings and no final newline: keep both
    src_file = DATA / "sources.json"
    text = src_file.read_bytes().decode("utf-8")  # read_text would translate CRLF
    src = json.loads(text)
    src["places"] = {"source": doc["source"], "url": doc["url"], "credit": doc["credit"], "licence": "CC BY 4.0",
                     "retrieved": doc["retrieved"], "status": "ok", "file": "places.json", "kept": len(rows)}
    nl = "\r\n" if "\r\n" in text else "\n"
    tmp = src_file.with_suffix(".json.tmp")
    tmp.write_bytes(json.dumps(src, ensure_ascii=False, indent=1).replace("\n", nl).encode("utf-8"))
    os.replace(tmp, src_file)

    print(f"{c['api_places']} places from the API, kept {len(rows)} rows ({out.stat().st_size // 1024} KB)")
    print("rows per type:", dict(sorted(final.items(), key=lambda kv: -kv[1])))
    print({k: v for k, v in c.items() if k != "api_places"})
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # nothing has been written yet, or the previous file is intact (writes are atomic)
        print(f"fetch_places failed: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
