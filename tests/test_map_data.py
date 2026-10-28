import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DATA = ROOT / "app" / "data"

try:
    from shapely.geometry import shape
    from shapely.validation import make_valid
except ImportError:  # build-time dependency (requirements-build.txt)
    shape = None

STATES = {"available", "verified-empty", "partial", "unavailable"}
# Outlines are stored rounded to 4 decimals (~10 m); the fetch tested against the full-resolution polygon.
ROUNDING_TOLERANCE_DEG = 0.0003


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


class FloodZoneIndexTests(unittest.TestCase):
    """Finding H/I: a zone file only advertises coverage it really has; the index states what is known."""

    @classmethod
    def setUpClass(cls):
        cls.index = _load(DATA / "floodzones" / "index.json")
        cls.munis = {f["properties"]["id"]: f for f in _load(DATA / "municipalities.geojson")["features"]}

    def test_index_covers_every_municipality_with_known_states(self):
        from hazard import config
        self.assertEqual(set(self.index["municipalities"]), set(config.expected_municipalities()))
        for mid, m in self.index["municipalities"].items():
            self.assertIn(m["status"], STATES, mid)
            self.assertEqual(set(m["periods"]), {"20", "200", "1000"}, mid)
            self.assertTrue(set(m["periods"].values()) <= STATES - {"partial"}, mid)
            self.assertTrue(m["retrieved"], mid)
            if m["status"] in ("unavailable", "partial"):
                self.assertTrue(m["error"], f"{mid}: failed request without an error message")

    def test_files_agree_with_the_index(self):
        files = {p.stem for p in (DATA / "floodzones").glob("34*.geojson")}
        for mid, m in self.index["municipalities"].items():
            path = DATA / "floodzones" / f"{mid}.geojson"
            if m["features"] == 0:
                self.assertNotIn(mid, files, f"{mid}: file exists although the index has no zones")
                self.assertNotEqual(m["status"], "available", mid)
                continue
            feats = _load(path)["features"]
            self.assertEqual(len(feats), m["features"], mid)
            periods = {str(z["properties"]["return_period"]) for z in feats}
            for years, state in m["periods"].items():
                self.assertEqual(years in periods, state == "available", f"{mid} {years}-year: index says {state}")
            for z in feats:
                self.assertTrue(z["properties"].get("objectid") is not None or z["properties"].get("flomsoneid"),
                                f"{mid}: zone without a source id")

    def test_reviewed_disjoint_cases_do_not_advertise_coverage(self):
        # Lom, Øyer and Gausdal: the previous files held only zones from neighbouring municipalities (bbox query).
        # In the 2026-10-28 snapshot every one of those zones lies in Skjåk or Ringebu, so none is stored here.
        for mid in ("3434", "3440", "3441"):
            m = self.index["municipalities"][mid]
            self.assertEqual((m["status"], m["features"]), ("verified-empty", 0), mid)
            self.assertGreater(m["bbox_candidates"], 0, f"{mid}: the bbox query should still see the neighbours' zones")

    def test_known_intersecting_controls_still_have_zones(self):
        for mid in ("3403", "3446"):  # Hamar, Gran
            self.assertEqual(self.index["municipalities"][mid]["status"], "available", mid)

    @unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
    def test_every_stored_zone_intersects_its_municipality(self):
        for mid, m in self.index["municipalities"].items():
            if m["features"]:
                self.assertTrue(self._all_intersect(mid), mid)

    def _all_intersect(self, mid: str) -> bool:
        if shape is None:
            self.skipTest("shapely not installed (build-time dependency)")
        poly = make_valid(shape(self.munis[mid]["geometry"])).buffer(ROUNDING_TOLERANCE_DEG)
        feats = _load(DATA / "floodzones" / f"{mid}.geojson")["features"]
        return all(poly.intersects(make_valid(shape(z["geometry"]))) for z in feats)


@unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
class FetchErrorHandlingTests(unittest.TestCase):
    """Finding I: a provider error is 'unavailable', never an empty 'no zones' result."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("fetch_map_data", ROOT / "scripts" / "fetch_map_data.py")
        self.fm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.fm)

    def test_arcgis_error_envelope_raises(self):
        self.fm.get = lambda *a, **k: {"error": {"code": 400, "message": "Invalid query"}}
        with self.assertRaises(self.fm.SourceError):
            self.fm.query_layer(17, [10.0, 60.0, 10.1, 60.1])

    def test_transfer_limit_is_paged(self):
        pages = [{"type": "FeatureCollection", "features": [{"id": 1}], "exceededTransferLimit": True},
                 {"type": "FeatureCollection", "features": [{"id": 2}]}]
        offsets = []

        def fake_get(url, *a, **k):
            offsets.append(int(url.split("resultOffset=")[1].split("&")[0]))
            return pages[len(offsets) - 1]

        self.fm.get = fake_get
        self.assertEqual([f["id"] for f in self.fm.query_layer(17, [10.0, 60.0, 10.1, 60.1])], [1, 2])
        self.assertEqual(offsets, [0, 1])

    def test_failed_period_marks_municipality_unavailable_not_empty(self):
        import tempfile
        from shapely.geometry import box
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fm.OUT = Path(tmp.name)
        self.fm.get = lambda *a, **k: {"error": {"code": 500, "message": "Server busy"}}
        feats = [{"properties": {"id": "3403", "name": "Hamar", "bbox": [11.0, 60.7, 11.2, 60.9]}}]
        idx = self.fm.floodzones(feats, {"3403": box(11.0, 60.7, 11.2, 60.9)})
        m = idx["municipalities"]["3403"]
        self.assertEqual(m["status"], "unavailable")
        self.assertEqual(set(m["periods"].values()), {"unavailable"})
        self.assertIn("Server busy", m["error"])
        self.assertFalse((Path(tmp.name) / "floodzones" / "3403.geojson").exists())


class MjosaDataTests(unittest.TestCase):
    """Finding J (data side): retrieval time, observation time and method are stated; known values preserved."""

    @classmethod
    def setUpClass(cls):
        cls.m = _load(DATA / "mjosa.json")

    def test_hans_warning_days_range_is_preserved(self):
        d = self.m["daily_mean_nn2000"]
        vals = [d[k] for k in ("2023-08-10", "2023-08-11", "2023-08-12")]
        self.assertEqual((min(vals), max(vals)), (124.63, 125.28))

    def test_conversion_applied_once(self):
        lt = self.m["latest"]
        self.assertAlmostEqual(lt["nn2000"], round(lt["nn1954"] + 0.21, 2), places=2)
        pk = self.m["hans_2023_peak"]
        self.assertAlmostEqual(pk["nn2000"], round(pk["nn1954"] + 0.21, 2), places=2)
        self.assertEqual(pk["kind"], "highest daily mean")

    def test_times_and_method_are_recorded(self):
        self.assertTrue(self.m.get("retrieved"))
        self.assertEqual(self.m.get("latest_time"), self.m["latest"]["time"])
        for name, s in self.m["series"].items():
            self.assertTrue(s.get("method"), name)
            self.assertTrue(s.get("requested_resolution"), name)
        d = self.m["daily_mean_nn2000"]
        for window, c in self.m["daily_mean_coverage"].items():
            self.assertEqual(c["days_with_value"] + len(c["missing_days"]), c["days_requested"], window)
            self.assertFalse(set(c["missing_days"]) & set(d), f"{window}: a 'missing' day has a value")

    def test_sources_have_their_own_retrieval_time(self):
        s = _load(DATA / "sources.json")
        for k in ("municipality_outlines", "flood_zones", "water_level"):
            self.assertTrue(s[k].get("retrieved"), k)
            self.assertTrue(s[k].get("status"), k)


if __name__ == "__main__":
    unittest.main()
