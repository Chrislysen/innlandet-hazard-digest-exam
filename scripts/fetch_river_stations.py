"""Fetch NVE's river gauging stations in Innlandet that have flood sizes (run once; needs network and the NVE key).

  app/data/river_stations.json   stations where NVE publishes a measured discharge and its own flood sizes (the mean flood,
                                 the 5-year flood and the 50-year flood). Columnar rows:
                                 [id, name, river, municipality_id, lat, lon, masl, qm, q5, q50], flows in m3/s.
                                 The app shows the measured flow next to these sizes; nothing here is calculated or
                                 predicted, the numbers are NVE's, rounded to one decimal.

  python scripts/fetch_river_stations.py

A station is kept when it is in Innlandet, its own status (stationStatusName) is "Aktiv", it has a discharge series
(parameter 1001) that is not ended (serieTo is null), and culQm, culQ5 and culQ50 are numbers with 0 < culQm < culQ5 < culQ50.
The flood sizes are the cul* fields (NVE: "based on the timestep for the observed values"), not the qm/q5/q50 fields (NVE:
"based on daily values"), because the app sets them against the latest instantaneous value.

The key is read from NVE_HYDAPI_KEY in the git-ignored .env and is never printed or written. With no key, or on any other
failure, nothing is written and the exit code is non-zero.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "data"
URL = "https://hydapi.nve.no/api/v1/Stations"
UA = {"User-Agent": "hazard-digest-student-project/1.0", "Accept": "application/json"}
COUNTY = "Innlandet"
DISCHARGE = 1001  # HydAPI parameter "Vannføring" (Discharge), unit m³/s
# NVE's own descriptions of the Station fields (swagger definition of HydAPI v1), word for word
SIZES = {
    "qm": "The mean flooding, based on the timestep for the observed values (NVE field culQm)",
    "q5": "Flood with a return period of 5 years. There is a 20% probability each year that a flood of this size will be "
          "exceeded, based on the timestep for the observed values (NVE field culQ5)",
    "q50": "Flood with a return period of 50 years. There is a 2% probability each year that a flood of this size will be "
           "exceeded, based on the timestep for the observed values (NVE field culQ50)",
}
FIELDS = {"qm": "culQm", "q5": "culQ5", "q50": "culQ50"}


class SourceError(RuntimeError):
    """The provider answered, but not with usable data."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_key():
    env = ROOT / ".env"
    if not env.exists():
        return None
    pairs = dict(l.strip().split("=", 1) for l in env.read_text(encoding="utf-8").splitlines() if "=" in l)
    return pairs.get("NVE_HYDAPI_KEY") or None


def get(url, headers, timeout=90, tries=4):
    for n in range(tries):  # NVE answers 502/503 now and then
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            if n == tries - 1 or (isinstance(e, urllib.error.HTTPError) and e.code < 500):
                raise
            time.sleep(3 * (n + 1))


def is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def id_key(station_id: str):
    return tuple(int(p) for p in station_id.split("."))


def open_discharge(station) -> bool:
    return any(isinstance(s, dict) and s.get("parameter") == DISCHARGE and s.get("serieTo") is None
               for s in station.get("seriesList") or [])


def main() -> int:
    key = read_key()
    if not key:
        print("fetch_river_stations: no NVE_HYDAPI_KEY in .env; nothing written", file=sys.stderr)
        return 1
    muni_ids = {f["properties"]["id"] for f in
                json.loads((DATA / "municipalities.geojson").read_text(encoding="utf-8"))["features"]}
    if len(muni_ids) != 46:
        raise SourceError(f"expected 46 municipalities, found {len(muni_ids)}")

    query = urllib.parse.urlencode({"Active": "1", "CountyName": COUNTY})
    d = get(f"{URL}?{query}", {**UA, "X-API-Key": key})
    if not isinstance(d, dict) or not isinstance(d.get("data"), list):
        raise SourceError(f"unexpected answer: {str(d)[:200]}")
    stations = d["data"]
    if d.get("itemCount") != len(stations):
        raise SourceError(f"read {len(stations)} stations, the API reports {d.get('itemCount')}")

    c = {"api_stations": len(stations), "other_county": 0, "status_not_active": 0, "no_open_discharge_series": 0,
         "no_flood_sizes": 0, "sizes_not_increasing": 0, "no_position": 0, "council_not_in_innlandet": 0}
    rows, seen = [], set()
    for s in stations:
        if s.get("countyName") != COUNTY:
            c["other_county"] += 1
        elif s.get("stationStatusName") != "Aktiv":
            c["status_not_active"] += 1
        elif not open_discharge(s):
            c["no_open_discharge_series"] += 1
        elif not all(is_number(s.get(f)) for f in FIELDS.values()):
            c["no_flood_sizes"] += 1
        else:
            qm, q5, q50 = (round(float(s[f]), 1) for f in FIELDS.values())
            lat, lon, masl = s.get("latitude"), s.get("longitude"), s.get("masl")
            if not (0 < qm < q5 < q50):
                c["sizes_not_increasing"] += 1
            elif not is_number(lat) or not is_number(lon):
                c["no_position"] += 1
            elif s.get("councilNumber") not in muni_ids:
                c["council_not_in_innlandet"] += 1
            else:
                sid = s["stationId"]
                if sid in seen:
                    raise SourceError(f"station {sid} listed twice")
                seen.add(sid)
                rows.append([sid, (s.get("stationName") or "").strip(), (s.get("riverName") or "").strip(),
                             s["councilNumber"], round(lat, 5), round(lon, 5),
                             round(masl) if is_number(masl) else None, qm, q5, q50])
    rows.sort(key=lambda r: id_key(r[0]))
    if not rows:
        raise SourceError("no station kept")
    municipalities = {r[3] for r in rows}
    c["kept"] = len(rows)
    c["municipalities"] = len(municipalities)

    doc = {
        "retrieved": now(), "source": "NVE HydAPI", "url": f"{URL}?{query}", "licence": "NLOD",
        "credit": "Kilde: NVE (HydAPI)", "unit": "m3/s", "sizes": SIZES, "counts": c,
        "columns": ["id", "name", "river", "municipality_id", "lat", "lon", "masl", "qm", "q5", "q50"],
        "rows": rows,
    }
    out = DATA / "river_stations.json"
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, out)
    print(f"{len(stations)} stations from the API, kept {len(rows)} in {len(municipalities)} municipalities "
          f"({out.stat().st_size // 1024} KB)")
    print(c)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # nothing has been written yet, or the previous file is intact (writes are atomic)
        print(f"fetch_river_stations failed: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
