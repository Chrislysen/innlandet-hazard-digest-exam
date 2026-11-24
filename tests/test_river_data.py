"""The bundled list of river gauging stations with NVE's flood sizes (scripts/fetch_river_stations.py)."""
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DATA = ROOT / "app" / "data"

COLUMNS = ["id", "name", "river", "municipality_id", "lat", "lon", "masl", "qm", "q5", "q50"]
# Innlandet county: the municipality outlines span lon 7.34-12.87, lat 59.84-62.70
BBOX = (7.3, 59.8, 12.9, 62.8)
MARGIN_KM = 5


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _id_key(i: str):
    return tuple(int(p) for p in i.split("."))


class RiverStationsFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = _load(DATA / "river_stations.json")
        cls.munis = {f["properties"]["id"] for f in _load(DATA / "municipalities.geojson")["features"]}

    def test_header(self):
        d = self.doc
        self.assertEqual(d["columns"], COLUMNS)
        self.assertEqual((d["source"], d["licence"], d["credit"], d["unit"]),
                         ("NVE HydAPI", "NLOD", "Kilde: NVE (HydAPI)", "m3/s"))
        self.assertRegex(d["retrieved"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
        self.assertTrue(d["url"].startswith("https://hydapi.nve.no/"))
        self.assertEqual(set(d["sizes"]), {"qm", "q5", "q50"})
        for k, text in d["sizes"].items():
            self.assertTrue(isinstance(text, str) and text.strip(), k)
        self.assertIn("5 years", d["sizes"]["q5"])
        self.assertIn("50 years", d["sizes"]["q50"])

    def test_row_shape(self):
        for r in self.doc["rows"]:
            self.assertEqual(len(r), len(COLUMNS), r)
            sid, name, river, mid, lat, lon, masl, qm, q5, q50 = r
            self.assertRegex(sid, r"^[0-9]+\.[0-9]+\.[0-9]+$")
            self.assertTrue(isinstance(name, str) and name and name.strip() == name, r)
            self.assertIsInstance(river, str, r)
            self.assertIsInstance(mid, str, r)
            self.assertTrue(isinstance(lat, float) and isinstance(lon, float), r)
            self.assertEqual((round(lat, 5), round(lon, 5)), (lat, lon), f"{r}: more than 5 decimals")
            self.assertTrue(masl is None or (isinstance(masl, int) and not isinstance(masl, bool)), r)
            for v in (qm, q5, q50):
                self.assertTrue(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v), r)
                self.assertEqual(round(v, 1), v, f"{r}: more than 1 decimal")

    def test_sorted_by_id_and_ids_unique(self):
        ids = [r[0] for r in self.doc["rows"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, sorted(ids, key=_id_key))

    def test_flood_sizes_increase(self):
        for sid, *_, qm, q5, q50 in self.doc["rows"]:
            self.assertTrue(0 < qm < q5 < q50, f"{sid}: {qm} {q5} {q50}")

    def test_inside_or_within_5_km_of_innlandets_box(self):
        w, s, e, n = BBOX
        for sid, name, _, _, lat, lon, *_ in self.doc["rows"]:
            dlat = MARGIN_KM / 111.2
            dlon = MARGIN_KM / (111.2 * math.cos(math.radians(lat)))
            self.assertTrue(s - dlat <= lat <= n + dlat and w - dlon <= lon <= e + dlon, f"{sid} {name}: {lat}, {lon}")

    def test_municipalities_are_among_the_46(self):
        self.assertEqual(len(self.munis), 46)
        self.assertEqual({r[3] for r in self.doc["rows"]} - self.munis, set())

    def test_counts_match_the_rows(self):
        c = self.doc["counts"]
        self.assertEqual(c["kept"], len(self.doc["rows"]))
        self.assertEqual(c["municipalities"], len({r[3] for r in self.doc["rows"]}))

    def test_a_known_station(self):
        row = next(r for r in self.doc["rows"] if r[0] == "103.3.0")
        self.assertEqual(row[1], "Rauma v/Stuguflåten")
        self.assertEqual(row[3], "3432")

    def test_the_file_is_small_and_has_stations(self):
        self.assertLess((DATA / "river_stations.json").stat().st_size, 100 * 1024)
        self.assertGreater(len(self.doc["rows"]), 50)

    def test_the_key_is_not_in_the_file(self):
        env = ROOT / ".env"
        if not env.exists():
            self.skipTest("no .env")
        pairs = dict(l.strip().split("=", 1) for l in env.read_text(encoding="utf-8").splitlines() if "=" in l)
        key = pairs.get("NVE_HYDAPI_KEY")
        if not key:
            self.skipTest("no key in .env")
        self.assertNotIn(key, (DATA / "river_stations.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
