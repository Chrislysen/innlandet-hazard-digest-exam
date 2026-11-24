"""Independent cross-check of the "Stand here" geometry (app/js/geo.js, app/js/standpoint.js).

For a fixed set of points (presets, random points in municipalities with and without zones, points just beside zone
edges and municipality borders, points outside Innlandet) it computes with shapely (GEOS) in UTM 33N (EPSG:25833, an
ellipsoidal projection implemented here from the Kruger series) what the browser code should answer:
  - the municipality (shapely contains on the lon/lat polygon),
  - per return period 20/200/1000: inside / outside / empty (verified-empty) / unavailable and the distance to the nearest
    zone edge, over the zones of the municipality plus neighbours whose border is within 15 km (same rule as standpoint.js),
  - for 50 km: which municipalities with a (synthetic, seeded) warning level lie within reach, and how far.
It then runs the same points through the real JavaScript modules with node and writes the comparison to
logs/standpoint_check.md. Distances: geo.js measures on a sphere (azimuthal equidistant plane around the point), this script
on the GRS80 ellipsoid projected to UTM and divided by the local scale factor; tolerance 5 m + 0.5 %.

Build-time only (needs shapely and node). Usage: python scripts/check_standpoint.py
"""
from __future__ import annotations

import json
import math
import random
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Point, shape
from shapely.ops import nearest_points

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "data"
LOG = ROOT / "logs" / "standpoint_check.md"
NEAR_M = 15000
TOL_ABS, TOL_REL = 5.0, 0.005
PERIODS = ("20", "200", "1000")

# ---- UTM 33N, GRS80, Kruger series -------------------------------------------------------------------------------
A, F = 6378137.0, 1 / 298.257222101
K0, LON0 = 0.9996, math.radians(15.0)
N_ = F / (2 - F)
E_ = math.sqrt(F * (2 - F))
AA = A / (1 + N_) * (1 + N_ ** 2 / 4 + N_ ** 4 / 64)
AL = [N_ / 2 - 2 * N_ ** 2 / 3 + 5 * N_ ** 3 / 16, 13 * N_ ** 2 / 48 - 3 * N_ ** 3 / 5, 61 * N_ ** 3 / 240]


def utm(lon, lat):
    """arrays of degrees -> easting, northing (metres), vectorised"""
    p, dl = np.radians(lat), np.radians(lon) - LON0
    t = np.sinh(np.arctanh(np.sin(p)) - E_ * np.arctanh(E_ * np.sin(p)))
    xi0 = np.arctan2(t, np.cos(dl))
    eta0 = np.arctanh(np.sin(dl) / np.sqrt(1 + t * t))
    xi, eta = xi0.copy(), eta0.copy()
    for j, a in enumerate(AL, 1):
        xi += a * np.sin(2 * j * xi0) * np.cosh(2 * j * eta0)
        eta += a * np.cos(2 * j * xi0) * np.sinh(2 * j * eta0)
    return 500000.0 + K0 * AA * eta, K0 * AA * xi


def to_utm(geom):
    return shapely.transform(geom, lambda c: np.column_stack(utm(c[:, 0], c[:, 1])))


def scale_k(easting):
    return K0 * (1 + ((easting - 500000.0) / (K0 * 6371000.0)) ** 2 / 2)


def true_distance(a, b):  # grid distance between two UTM points -> ground distance (local scale factor at the midpoint)
    d = math.hypot(a[0] - b[0], a[1] - b[1])
    return d / scale_k((a[0] + b[0]) / 2)


def true_bearing(p_lon, p_lat, a, b):  # grid bearing a -> b corrected by the meridian convergence at a
    grid = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
    gamma = math.degrees((math.radians(p_lon) - LON0) * math.sin(math.radians(p_lat)))
    return (grid + gamma + 360) % 360


# ---- data -------------------------------------------------------------------------------------------------------
def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


MUNIS = {f["properties"]["id"]: f for f in load(DATA / "municipalities.geojson")["features"]}
MGEOM = {i: shape(f["geometry"]) for i, f in MUNIS.items()}
MUTM = {i: to_utm(g) for i, g in MGEOM.items()}
_INDEX = load(DATA / "floodzones" / "index.json")
INDEX = _INDEX["municipalities"]
CINDEX = (_INDEX.get("climate") or {}).get("municipalities", {})   # NVE's zones calculated with a climate surcharge
_zcache: dict[tuple, list] = {}


def usable(geometry):
    """shapely shape of a stored zone; rings that rounding left with fewer than 4 points are dropped, as geo.js ignores them"""
    polys = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    keep = [[r for r in p if len(r) >= 4] for p in polys]
    keep = [p for p in keep if p]
    return shape({"type": "MultiPolygon", "coordinates": keep}) if keep else None


def zones(mid, climate=False):
    key = (mid, climate)
    if key not in _zcache:
        fc = load(DATA / "floodzones" / ("climate" if climate else "") / f"{mid}.geojson")
        rows = []
        for f in fc["features"]:
            g = usable(f["geometry"])
            if g is not None and not g.is_empty:
                rows.append((str(f["properties"]["return_period"]), f["properties"]["objectid"], g, to_utm(g)))
        _zcache[key] = rows
    return _zcache[key]


def js_presets():
    src = (ROOT / "app" / "js" / "standpoint.js").read_text(encoding="utf-8")
    import re
    out = {}
    for m in re.finditer(r'^\s+"?([a-z-]+)"?: \{ lat: ([\d.]+), lon: ([\d.]+),', src, re.M):
        out[m.group(1)] = (float(m.group(2)), float(m.group(3)))
    return out


# ---- the expected answer ----------------------------------------------------------------------------------------
def expected(lat, lon, climate=False):
    index = CINDEX if climate else INDEX
    pt = Point(lon, lat)
    mid = next((i for i, g in MGEOM.items() if g.contains(pt) or g.touches(pt)), None)
    ex = {"muni": mid, "periods": {}}
    e, n = utm(np.array([lon]), np.array([lat]))
    p_utm = Point(float(e[0]), float(n[0]))
    if mid is None:
        ex["periods"] = {y: {"kind": "unknown"} for y in PERIODS}
        return ex, p_utm
    ent = index.get(mid)
    if ent is None:
        ex["periods"] = {y: {"kind": "unknown"} for y in PERIODS}
        return ex, p_utm
    has = lambda x: x and x["status"] in ("available", "partial")  # noqa: E731
    near = [i for i in MUTM if i != mid and has(index.get(i)) and MUTM[i].distance(p_utm) / scale_k(p_utm.x) <= NEAR_M]
    ids = ([mid] if has(ent) else []) + near
    seen, feats = set(), []
    for i in ids:
        for y, oid, g, gu in zones(i, climate):
            if (y, oid) not in seen:
                seen.add((y, oid)); feats.append((y, g, gu))
    for y in PERIODS:
        st = (ent.get("periods") or {}).get(y) or ent["status"]
        fs = [(g, gu) for yy, g, gu in feats if yy == y]
        if st == "unavailable":
            ex["periods"][y] = {"kind": "unavailable"}; continue
        if not fs:
            ex["periods"][y] = {"kind": "empty"}; continue
        if any(g.intersects(pt) for g, _ in fs):
            ex["periods"][y] = {"kind": "inside"}
            continue
        best, bp = None, None
        for _, gu in fs:
            q = nearest_points(gu, p_utm)[0]
            d = true_distance((p_utm.x, p_utm.y), (q.x, q.y))
            if best is None or d < best:
                best, bp = d, (q.x, q.y)
        brg = true_bearing(lon, lat, (p_utm.x, p_utm.y), bp)
        if st == "verified-empty":
            ex["periods"][y] = {"kind": "empty", "near": {"d": best, "bearing": brg}} if best <= NEAR_M else {"kind": "empty"}
        else:
            ex["periods"][y] = {"kind": "outside", "d": best, "bearing": brg, "far": best > NEAR_M}
    return ex, p_utm


def expected_around(p_utm, lon, lat, levels, radius):
    out = {}
    pt = Point(lon, lat)
    for mid, lv in levels.items():
        inside = MGEOM[mid].contains(pt)
        q = nearest_points(MUTM[mid], p_utm)[0]
        d = 0.0 if inside else true_distance((p_utm.x, p_utm.y), (q.x, q.y))
        if d <= radius:
            out[mid] = {"level": lv, "d": d, "inside": inside}
    return out


# ---- the points -------------------------------------------------------------------------------------------------
def random_in(rng, mid):
    g = MGEOM[mid]
    x0, y0, x1, y1 = g.bounds
    while True:
        p = Point(rng.uniform(x0, x1), rng.uniform(y0, y1))
        if g.contains(p):
            return p.y, p.x


def make_points():
    rng = random.Random(20261123)
    pts = []
    for k, (lat, lon) in js_presets().items():
        pts.append((f"preset {k}", lat, lon))
    pts += [("Oslo (outside)", 59.91, 10.75), ("Trondheim (outside)", 63.43, 10.40), ("Swedish side", 60.2, 13.3)]
    for mid in ["3401", "3403", "3405", "3407", "3411", "3413", "3421", "3446", "3437", "3420", "3415", "3423"]:
        for i in range(3):
            lat, lon = random_in(rng, mid)
            pts.append((f"random in {MUNIS[mid]['properties']['name']} #{i + 1}", lat, lon))
    for mid in ["3434", "3412", "3443", "3441", "3453"]:
        for i in range(2):
            lat, lon = random_in(rng, mid)
            pts.append((f"random in {MUNIS[mid]['properties']['name']} (verified-empty) #{i + 1}", lat, lon))
    # beside zone edges: 20 m to 1.5 km from a vertex of a random zone polygon
    for mid in ["3403", "3405", "3407", "3411", "3413", "3401", "3446", "3417", "3418", "3422", "3437", "3451"]:
        rows = [r for r in zones(mid) if r[0] == "20" or r[0] == "200"]
        _, _, g, _ = rng.choice(rows)
        coords = list(g.exterior.coords) if g.geom_type == "Polygon" else list(g.geoms[0].exterior.coords)
        x, y = coords[rng.randrange(len(coords))]
        d, a = rng.uniform(20, 1500), rng.uniform(0, 2 * math.pi)
        lat = y + d * math.cos(a) / 111195.0
        lon = x + d * math.sin(a) / (111195.0 * math.cos(math.radians(y)))
        pts.append((f"{int(d)} m from a zone vertex, {MUNIS[mid]['properties']['name']}", lat, lon))
    # NVE's zones with a climate surcharge: a town that only they cover, municipalities that have no other zones, and
    # points beside the edges of such zones
    pts.append(("Otta centre (only the klima zones cover it)", 61.7712, 9.5352))
    for mid in ["3440", "3435", "3449", "3416"]:
        lat, lon = random_in(rng, mid)
        pts.append((f"random in {MUNIS[mid]['properties']['name']} (klima zones only)", lat, lon))
    for mid in ["3437", "3440", "3405", "3434", "3441", "3454"]:
        rows = zones(mid, True)
        _, _, g, _ = rng.choice(rows)
        part = g.geoms[0] if g.geom_type == "MultiPolygon" else g
        coords = list(part.exterior.coords)
        x, y = coords[rng.randrange(len(coords))]
        d, a = rng.uniform(5, 800), rng.uniform(0, 2 * math.pi)
        lat = y + d * math.cos(a) / 111195.0
        lon = x + d * math.sin(a) / (111195.0 * math.cos(math.radians(y)))
        pts.append((f"{int(d)} m from a klima zone vertex, {MUNIS[mid]['properties']['name']}", lat, lon))
    # beside municipality borders
    for a_, b_ in [("3403", "3411"), ("3405", "3441"), ("3446", "3447"), ("3407", "3443")]:
        line = MGEOM[a_].boundary.intersection(MGEOM[b_].buffer(1e-4))
        if line.is_empty:
            continue
        c = line.centroid
        for dx in (-0.002, 0.002):
            pts.append((f"beside the {MUNIS[a_]['properties']['name']}/{MUNIS[b_]['properties']['name']} border", c.y, c.x + dx))
    return pts


def ok_distance(exp, got):
    return abs(exp - got) <= TOL_ABS + TOL_REL * exp


NODE = r"""
import fs from "node:fs";
import { pathToFileURL } from "node:url";
const [root, inp] = process.argv.slice(2);
const sp = await import(pathToFileURL(root + "/app/js/standpoint.js").href);
const input = JSON.parse(fs.readFileSync(inp, "utf8"));
const munis = JSON.parse(fs.readFileSync(root + "/app/data/municipalities.geojson", "utf8"));
const zonesIndex = JSON.parse(fs.readFileSync(root + "/app/data/floodzones/index.json", "utf8"));
const cache = new Map();
const loadZones = async id => { if (!cache.has(id)) cache.set(id, JSON.parse(fs.readFileSync(`${root}/app/data/floodzones/${id}.geojson`, "utf8"))); return cache.get(id); };
const loadClimateZones = async id => { const k = "c" + id; if (!cache.has(k)) cache.set(k, JSON.parse(fs.readFileSync(`${root}/app/data/floodzones/climate/${id}.geojson`, "utf8"))); return cache.get(k); };
const levels = new Map(input.levels.map(([id, lv]) => [id, { level: lv, hazards: ["flood"] }]));
const out = [];
for (const p of input.points) {
  const f = await sp.standFacts(p.lat, p.lon, munis, { zonesIndex, loadZones, loadClimateZones });
  const ar = sp.around(p.lat, p.lon, munis, levels, 50000).map(i => ({ id: i.id, level: i.level, d: i.d, inside: i.inside }));
  out.push({ muni: f.muni && f.muni.id, periods: f.zones.periods, climate: f.climate.periods, around: ar });
}
console.log(JSON.stringify(out));
"""


def main():
    pts = make_points()
    rng = random.Random(7)
    levels = {mid: rng.choice([2, 3, 4]) for mid in rng.sample(sorted(MUNIS), 18)}
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / "in.json"
        inp.write_text(json.dumps({"points": [{"lat": p[1], "lon": p[2]} for p in pts], "levels": list(levels.items())}), encoding="utf-8")
        script = Path(td) / "run.mjs"
        script.write_text(NODE, encoding="utf-8")
        r = subprocess.run(["node", str(script), str(ROOT), str(inp)], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit("node failed:\n" + r.stderr[-2000:])
    got = json.loads(r.stdout)

    rows, bad, checks, agree = [], [], 0, 0
    kinds, max_rel = Counter(), 0.0
    for (label, lat, lon), g in zip(pts, got):
        ex, p_utm = expected(lat, lon)
        cells, problems = [], []
        if ex["muni"] != g["muni"]:
            problems.append(f"municipality {ex['muni']} vs {g['muni']}")
        exc, _ = expected(lat, lon, climate=True)
        for tag, exx, got_periods in (("", ex, g["periods"]), ("klima ", exc, g["climate"])):
            for y in PERIODS:
                e, j = exx["periods"][y], got_periods[y]
                checks += 1
                good = e["kind"] == j["kind"]
                note = ""
                if good and e["kind"] == "outside":
                    good = bool(e["far"]) == bool(j.get("far")) and ok_distance(e["d"], j["d"])
                    db = abs((e["bearing"] - j["bearing"] + 540) % 360 - 180)
                    good = good and db <= 1.5
                    max_rel = max(max_rel, abs(e["d"] - j["d"]) / max(e["d"], 1))
                    note = f"{e['d']:.0f} m / {j['d']:.0f} m, bearing {e['bearing']:.0f}/{j['bearing']:.0f}"
                elif good and e["kind"] == "empty" and ("near" in e) != ("near" in j):
                    eb = e.get("near", {}).get("d") or j.get("near", {}).get("d")
                    good = abs(eb - NEAR_M) < 0.01 * NEAR_M  # only a threshold effect counts as agreement
                    note = f"near {eb:.0f} m"
                elif good and e["kind"] == "empty" and "near" in e:
                    good = ok_distance(e["near"]["d"], j["near"]["d"])
                    note = f"near {e['near']['d']:.0f} m / {j['near']['d']:.0f} m"
                kinds[e["kind"]] += 1
                agree += good
                if not good:
                    problems.append(f"{tag}{y}-year: expected {e} got {j}")
                cells.append(f"{e['kind']}{' (' + note + ')' if note else ''}" if good else f"**{e['kind']} vs {j['kind']}**")
        # around you
        ea = expected_around(p_utm, lon, lat, levels, 50000)
        ga = {a["id"]: a for a in g["around"]}
        checks += 1
        diff = []
        for mid in sorted(set(ea) | set(ga)):
            a, b = ea.get(mid), ga.get(mid)
            if a and b:
                if a["inside"] != b["inside"] or a["level"] != b["level"] or not ok_distance(a["d"], b["d"]):
                    diff.append(f"{mid}: {a} vs {b}")
                else:
                    max_rel = max(max_rel, abs(a["d"] - b["d"]) / max(a["d"], 1))
            elif (a or b) and abs((a or b)["d"] - 50000) > 0.01 * 50000:
                diff.append(f"{mid}: only one side lists it: {a or b}")
        agree += not diff
        problems += [f"around: {d}" for d in diff]
        cells.append(f"{len(ea)} in 50 km" + ("" if not diff else " **differs**"))
        rows.append((label, lat, lon, ex["muni"], g["muni"], cells, not problems))
        if problems:
            bad.append((label, problems))

    ok_points = sum(1 for r in rows if r[-1])
    lines = ["# Cross-check of the \"Stand here\" geometry", "",
             "Generated by `scripts/check_standpoint.py`. Reference: shapely (GEOS) on UTM 33N (GRS80, Kruger series), distances divided by the "
             "local scale factor, bearings corrected for meridian convergence. Subject: `app/js/geo.js` and `app/js/standpoint.js` run under node "
             "(sphere, azimuthal equidistant plane around the point). Tolerance: 5 m + 0.5 % of the distance, 1.5 degrees for the bearing.", "",
             f"- Points: {len(rows)}; points with every check agreeing: **{ok_points} / {len(rows)}**.",
             f"- Individual checks (municipality is checked per point, then 3 return periods in each of the two zone sets, today's climate and with NVE's climate surcharge, and the 'around you' list per point): "
             f"**{agree} / {checks}** agree.",
             f"- Largest relative distance difference seen: {max_rel * 100:.3f} %.",
             f"- Expected kinds over the zone checks: {dict(kinds)}.",
             "- Tolerated, systematic difference: geo.js measures on a sphere (R = 6371.009 km); at 60-62 N the ellipsoid's radius of curvature is "
             "about 6384-6396 km, so the browser reads distances about 0.2-0.4 % shorter than the ellipsoidal reference. At 20 km that is 40-80 m, "
             "far below what the card shows (it rounds to 0.1 km under 10 km and to whole km above). Municipality membership and inside/outside "
             "answers use the same lon/lat polygons in both and must agree exactly.", ""]
    if bad:
        lines += ["## Disagreements", ""]
        for label, ps in bad:
            lines += [f"- {label}", *[f"  - {p}" for p in ps]]
        lines.append("")
    else:
        lines += ["## Disagreements", "", "None.", ""]
    lines += ["## Table", "", "| point | lat, lon | municipality (shapely / js) | 20-year | 200-year | 1000-year | klima 20 | klima 200 | klima 1000 | around you | ok |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for label, lat, lon, em, gm, cells, good in rows:
        lines.append(f"| {label} | {lat:.5f}, {lon:.5f} | {em} / {gm} | " + " | ".join(cells) + f" | {'yes' if good else '**NO**'} |")
    LOG.parent.mkdir(exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{ok_points}/{len(rows)} points, {agree}/{checks} checks agree; max relative difference {max_rel * 100:.3f} %; wrote {LOG}")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
