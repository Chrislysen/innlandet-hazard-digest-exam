import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DATA = ROOT / "app" / "data"

try:
    from shapely.geometry import Point, shape
    from shapely.validation import make_valid
except ImportError:  # build-time dependency (requirements-build.txt)
    shape = None

COLUMNS = ["name", "type", "municipality_id", "lat", "lon"]
# Innlandet county, with margin: lon 7.3-12.9, lat 59.8-62.8 (the municipality outlines span 7.34-12.87 / 59.84-62.70)
BBOX = (7.3, 59.8, 12.9, 62.8)


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


class PlacesFileTests(unittest.TestCase):
    """The bundled place list behind the offline place search (scripts/fetch_places.py)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = _load(DATA / "places.json")
        cls.munis = {f["properties"]["id"]: f for f in _load(DATA / "municipalities.geojson")["features"]}

    def test_columns_and_row_shape(self):
        self.assertEqual(self.doc["columns"], COLUMNS)
        self.assertTrue(self.doc["retrieved"])
        self.assertTrue(self.doc["source"])
        self.assertEqual(self.doc["credit"], "© Kartverket")
        for r in self.doc["rows"]:
            self.assertEqual(len(r), len(COLUMNS), r)
            name, typ, mid, lat, lon = r
            self.assertTrue(isinstance(name, str) and name.strip() == name and name, r)
            self.assertIsInstance(typ, str, r)
            self.assertIsInstance(mid, str, r)
            self.assertTrue(isinstance(lat, float) and isinstance(lon, float), r)
            self.assertEqual((round(lat, 5), round(lon, 5)), (lat, lon), f"{r}: more than 5 decimals")

    def test_types_are_described_in_both_languages(self):
        self.assertIn("kommune", self.doc["types"])
        self.assertEqual(next(iter(self.doc["types"])), "kommune", "the order of the types is the ranking order")
        for code, t in self.doc["types"].items():
            self.assertTrue(t["nb"] and t["en"], code)
        self.assertEqual({r[1] for r in self.doc["rows"]} - set(self.doc["types"]), set())

    def test_every_municipality_id_is_one_of_the_46(self):
        self.assertEqual(len(self.munis), 46)
        self.assertEqual({r[2] for r in self.doc["rows"]} - set(self.munis), set())

    def test_coordinates_are_inside_innlandet(self):
        w, s, e, n = BBOX
        for name, _, mid, lat, lon in self.doc["rows"]:
            self.assertTrue(s <= lat <= n and w <= lon <= e, f"{name} ({mid}): {lat}, {lon}")
            x0, y0, x1, y1 = self.munis[mid]["properties"]["bbox"]
            self.assertTrue(y0 <= lat <= y1 and x0 <= lon <= x1, f"{name}: outside the bbox of {mid}")

    @unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
    def test_every_place_lies_in_the_polygon_of_its_municipality(self):
        polys = {mid: make_valid(shape(f["geometry"])) for mid, f in self.munis.items()}
        for name, _, mid, lat, lon in self.doc["rows"]:
            # positions are rounded to 5 decimals (~1 m), the polygons are not
            self.assertLess(polys[mid].distance(Point(lon, lat)), 0.0001, f"{name} is not in {mid}")

    def test_no_duplicate_name_municipality_position(self):
        seen = set()
        for name, _, mid, lat, lon in self.doc["rows"]:
            key = (name.casefold(), mid, round(lat, 5), round(lon, 5))
            self.assertNotIn(key, seen, f"duplicate: {name} in {mid}")
            seen.add(key)

    def test_all_46_municipalities_are_present_as_kommune_at_their_centre(self):
        kommune = {r[2]: r for r in self.doc["rows"] if r[1] == "kommune"}
        self.assertEqual(set(kommune), set(self.munis))
        self.assertEqual(sum(r[1] == "kommune" for r in self.doc["rows"]), 46)
        for mid, f in self.munis.items():
            name, _, _, lat, lon = kommune[mid]
            self.assertEqual(name, f["properties"]["name"], mid)
            self.assertAlmostEqual(lon, f["properties"]["center"][0], places=4, msg=mid)
            self.assertAlmostEqual(lat, f["properties"]["center"][1], places=4, msg=mid)

    def test_the_towns_people_look_for_are_there(self):
        by = {}
        for name, typ, mid, *_ in self.doc["rows"]:
            by.setdefault(name, set()).add((typ, mid))
        for name, mid in (("Rena", "3422"), ("Otta", "3437"), ("Brandbu", "3446"), ("Lillehammer", "3405"), ("Hamar", "3403")):
            self.assertTrue(any(m == mid for _, m in by.get(name, ())), f"{name} not found in {mid}")

    def test_the_file_is_small_enough_to_ship(self):
        self.assertLess((DATA / "places.json").stat().st_size, 400 * 1024)
        self.assertGreater(len(self.doc["rows"]), 500)

    def test_sources_entry_matches_the_file(self):
        src = _load(DATA / "sources.json")["places"]
        self.assertEqual(src["file"], "places.json")
        self.assertEqual(src["kept"], len(self.doc["rows"]))
        self.assertEqual(src["retrieved"], self.doc["retrieved"])
        self.assertEqual(src["credit"], self.doc["credit"])


if __name__ == "__main__":
    unittest.main()
