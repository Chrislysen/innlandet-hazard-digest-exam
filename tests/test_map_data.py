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


CLIMATE_PERIOD = {20: 20, 21: 200, 22: 1000}  # klima layer id -> return period


def _usable_shape(g):
    """Rounding to 5 decimals leaves a few sliver parts with fewer than 4 points (no area); shapely cannot build those."""
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    polys = [[r for r in rings if len(r) >= 4] for rings in polys if len(rings[0]) >= 4]
    return make_valid(shape({"type": "MultiPolygon", "coordinates": polys}))


class ClimateZoneDataTests(unittest.TestCase):
    """NVE's klima layers (zones with climate surcharge) are stored apart from the plain zones and indexed under
    the "climate" key of the index."""

    @classmethod
    def setUpClass(cls):
        cls.index = _load(DATA / "floodzones" / "index.json")
        cls.climate = cls.index["climate"]
        cls.dir = DATA / "floodzones" / "climate"

    def test_index_block_names_its_sources_and_covers_every_municipality(self):
        from hazard import config
        c = self.climate
        self.assertTrue(c["generated"])
        self.assertEqual(set(c["source"]), {"20", "200", "1000"})
        for years, layer in (("20", 20), ("200", 21), ("1000", 22)):
            self.assertTrue(c["source"][years].endswith(f"/Flomsoner2/MapServer/{layer}"), years)
        self.assertIn("klimapåslag", c["note"])
        self.assertEqual(set(c["municipalities"]), set(config.expected_municipalities()))
        for mid, m in c["municipalities"].items():
            self.assertIn(m["status"], STATES, mid)
            self.assertEqual(set(m["periods"]), {"20", "200", "1000"}, mid)
            self.assertTrue(set(m["periods"].values()) <= STATES - {"partial"}, mid)
            self.assertTrue(m["retrieved"], mid)
            if m["status"] in ("unavailable", "partial"):
                self.assertTrue(m["error"], f"{mid}: failed request without an error message")

    def test_plain_index_entries_are_untouched_by_the_climate_block(self):
        self.assertEqual(set(self.index["municipalities"]), set(self.climate["municipalities"]))
        self.assertEqual(set(self.index["source"]), {"20", "200", "1000"})
        for k in ("20", "200", "1000"):
            self.assertNotEqual(self.index["source"][k], self.climate["source"][k])

    def test_a_file_exists_exactly_for_available_or_partial_municipalities(self):
        files = {p.stem for p in self.dir.glob("34*.geojson")}
        expected = {mid for mid, m in self.climate["municipalities"].items() if m["status"] in ("available", "partial")}
        self.assertEqual(files, expected)
        for mid, m in self.climate["municipalities"].items():
            self.assertEqual(m["features"] > 0, mid in files, mid)

    def test_features_are_flagged_and_match_their_layer(self):
        for mid, m in self.climate["municipalities"].items():
            if not m["features"]:
                continue
            feats = _load(self.dir / f"{mid}.geojson")["features"]
            self.assertEqual(len(feats), m["features"], mid)
            for z in feats:
                p = z["properties"]
                self.assertIs(p["climate"], True, mid)
                self.assertIn(p["layer"], CLIMATE_PERIOD, mid)
                self.assertEqual(p["return_period"], CLIMATE_PERIOD[p["layer"]], f"{mid}: period does not match layer")
                self.assertIsNotNone(p.get("objectid"), f"{mid}: zone without a source id")
            periods = {str(z["properties"]["return_period"]) for z in feats}
            for years, state in m["periods"].items():
                self.assertEqual(years in periods, state == "available", f"{mid} {years}-year: index says {state}")

    def test_plain_zone_files_carry_no_climate_flag(self):
        for p in (DATA / "floodzones").glob("34*.geojson"):
            for z in _load(p)["features"]:
                self.assertNotIn("climate", z["properties"], p.name)

    def test_sources_entry_agrees_with_the_index(self):
        c = _load(DATA / "sources.json")["flood_zones"]["climate"]
        self.assertEqual(c["retrieved"], self.climate["generated"])
        self.assertEqual(c["municipalities"], {mid: m["features"] for mid, m in self.climate["municipalities"].items()
                                               if m["status"] in ("available", "partial") and m["features"]})

    @unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
    def test_every_stored_zone_intersects_its_municipality(self):
        munis = {f["properties"]["id"]: f for f in _load(DATA / "municipalities.geojson")["features"]}
        for mid, m in self.climate["municipalities"].items():
            if not m["features"]:
                continue
            poly = make_valid(shape(munis[mid]["geometry"])).buffer(ROUNDING_TOLERANCE_DEG)
            for z in _load(self.dir / f"{mid}.geojson")["features"]:
                self.assertTrue(poly.intersects(_usable_shape(z["geometry"])), mid)

    @unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
    def test_otta_lies_in_a_climate_zone(self):
        from shapely.geometry import Point
        pt = Point(9.5352, 61.7712)  # Otta, Sel: no plain zone, NVE has zones only in the klima layers
        feats = _load(self.dir / "3437.geojson")["features"]
        hit = {z["properties"]["layer"] for z in feats if _usable_shape(z["geometry"]).contains(pt)}
        self.assertTrue(hit, "Otta is in no climate zone")

    @unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
    def test_otta_centre_is_at_the_edge_of_the_200_year_climate_zone(self):
        # The plain layers have no zone within 2.9 km of this point; the klima layers have: the point is inside the
        # 1000-year zone and a few metres outside the 200-year one (checked against NVE's live service, 24 Nov 2026).
        from shapely.geometry import Point
        pt = Point(9.5352, 61.7712)
        by_layer = {}
        for z in _load(self.dir / "3437.geojson")["features"]:
            by_layer.setdefault(z["properties"]["layer"], []).append(_usable_shape(z["geometry"]))
        self.assertTrue(any(g.contains(pt) for g in by_layer[22]), "inside the 1000-year klima zone")
        self.assertFalse(any(g.contains(pt) for g in by_layer[21]), "outside the 200-year klima zone")
        metres = min(g.distance(pt) for g in by_layer[21]) * 111320 * 0.473   # degrees of longitude at 61.8 N, roughly
        self.assertLess(metres, 60, "but within some tens of metres of it")
        plain = [_usable_shape(z["geometry"]) for z in _load(self.dir.parent / "3437.geojson")["features"]]
        self.assertGreater(min(g.distance(pt) for g in plain) * 111320 * 0.473, 1000, "the plain layers have nothing near")


def _zone(oid, x, y, d=0.01):
    return {"type": "Feature", "id": oid,
            "geometry": {"type": "Polygon", "coordinates": [[[x, y], [x + d, y], [x + d, y + d], [x, y + d], [x, y]]]},
            "properties": {"objectid": oid, "flomsoneid": "fs_1", "gjentaksinterval": 2100, "statuskartlegging": 1,
                           "statusdato": 1781740800000, "opphav": "Test", "globalid": None, "extra": "dropped"}}


@unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
class ClimateFetchTests(unittest.TestCase):
    """The climate run reads only layers 20/21/22, flags every zone, writes only below floodzones/climate and
    the "climate" keys, and refuses to install anything when a request failed."""

    def setUp(self):
        import importlib.util
        import tempfile
        from shapely.geometry import box
        spec = importlib.util.spec_from_file_location("fetch_map_data", ROOT / "scripts" / "fetch_map_data.py")
        self.fm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.fm)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.fm.OUT = self.out
        self.fm.CLIMATE_PAUSE = 0
        (self.out / "floodzones").mkdir()
        self.plain = b'{"type": "FeatureCollection", "features": []}'
        (self.out / "floodzones" / "3403.geojson").write_bytes(self.plain)
        self.index_text = ('{\r\n "generated": "x",\r\n "municipalities": {\r\n  "3403": {\r\n   "name": "Hamar"\r\n  }\r\n }\r\n}')
        (self.out / "floodzones" / "index.json").write_bytes(self.index_text.encode("utf-8"))
        self.src_text = '{\r\n "flood_zones": {\r\n  "status": "ok"\r\n },\r\n "basemap": {\r\n  "source": "k"\r\n }\r\n}'
        (self.out / "sources.json").write_bytes(self.src_text.encode("utf-8"))
        self.feats = [{"properties": {"id": "3403", "name": "Hamar", "bbox": [11.0, 60.7, 11.2, 60.9]}}]
        self.polys = {"3403": box(11.0, 60.7, 11.2, 60.9)}
        self.urls = []

    def _answer(self, by_layer):
        def fake_get(url, *a, **k):
            self.urls.append(url)
            layer = int(url.split("/MapServer/")[1].split("/")[0])
            return by_layer(layer)
        self.fm.get = fake_get

    def test_queries_only_the_climate_layers_and_flags_the_zones(self):
        self._answer(lambda layer: {"type": "FeatureCollection", "features": [
            _zone(layer * 10, 11.05, 60.75), _zone(layer * 10 + 1, 12.5, 60.75)]})  # the second is outside
        block, tmp = self.fm.climate_floodzones(self.feats, self.polys)
        self.assertEqual({int(u.split("/MapServer/")[1].split("/")[0]) for u in self.urls}, {20, 21, 22})
        m = block["municipalities"]["3403"]
        self.assertEqual((m["status"], m["features"], m["error"]), ("available", 3, None))
        self.assertEqual(m["periods"], {"20": "available", "200": "available", "1000": "available"})
        self.assertEqual(set(m), {"name", "status", "periods", "features", "retrieved", "error"})
        self.assertEqual(block["source"]["200"].rsplit("/", 2)[1:], ["MapServer", "21"])
        self.assertIn("klimapåslag", block["note"])
        feats = json.loads((tmp / "3403.geojson").read_text(encoding="utf-8"))["features"]
        self.assertEqual({(z["properties"]["layer"], z["properties"]["return_period"]) for z in feats},
                         {(20, 20), (21, 200), (22, 1000)})
        for z in feats:
            self.assertIs(z["properties"]["climate"], True)
            self.assertNotIn("extra", z["properties"])
            self.assertEqual(z["properties"]["gjentaksinterval"], 2100)
        self.assertEqual((self.out / "floodzones" / "3403.geojson").read_bytes(), self.plain)

    def test_empty_municipality_is_verified_empty_without_a_file(self):
        self._answer(lambda layer: {"type": "FeatureCollection", "features": []})
        block, tmp = self.fm.climate_floodzones(self.feats, self.polys)
        self.assertEqual(block["municipalities"]["3403"]["status"], "verified-empty")
        self.assertFalse((tmp / "3403.geojson").exists())

    def test_failed_layer_is_recorded_and_nothing_is_installed(self):
        def answer(layer):
            if layer == 21:
                return {"error": {"code": 500, "message": "Server busy"}}
            return {"type": "FeatureCollection", "features": [_zone(layer, 11.05, 60.75)]}
        self._answer(answer)
        block, tmp = self.fm.climate_floodzones(self.feats, self.polys)
        m = block["municipalities"]["3403"]
        self.assertEqual((m["status"], m["periods"]["200"]), ("partial", "unavailable"))
        self.assertIn("Server busy", m["error"])
        with self.assertRaises(self.fm.SourceError):
            self.fm.install_climate(block, tmp)
        self.assertEqual((self.out / "floodzones" / "index.json").read_bytes(), self.index_text.encode("utf-8"))
        self.assertEqual((self.out / "sources.json").read_bytes(), self.src_text.encode("utf-8"))
        self.assertFalse((self.out / "floodzones" / "climate").exists())
        self.assertFalse(tmp.exists())

    def test_install_only_adds_the_climate_keys_and_keeps_line_endings(self):
        self._answer(lambda layer: {"type": "FeatureCollection", "features": [_zone(layer, 11.05, 60.75)]})
        block, tmp = self.fm.climate_floodzones(self.feats, self.polys)
        self.fm.install_climate(block, tmp)
        index = (self.out / "floodzones" / "index.json").read_bytes()
        self.assertTrue(index.startswith(self.index_text.encode("utf-8")[:-3] + b","))
        self.assertTrue(index.endswith(b"\r\n}"))
        self.assertNotIn(b"\n", index.replace(b"\r\n", b""))
        self.assertEqual(json.loads(index)["climate"]["municipalities"]["3403"]["features"], 3)
        src = (self.out / "sources.json").read_bytes()
        self.assertTrue(src.startswith(self.src_text.encode("utf-8")[:self.src_text.index('\r\n },\r\n "basemap"')] + b","))
        self.assertEqual(json.loads(src)["flood_zones"]["climate"]["municipalities"], {"3403": 3})
        self.assertEqual(json.loads(src)["basemap"], {"source": "k"})
        self.assertTrue((self.out / "floodzones" / "climate" / "3403.geojson").exists())
        self.assertEqual((self.out / "floodzones" / "3403.geojson").read_bytes(), self.plain)
        self.assertFalse((self.out / "floodzones" / "climate.new").exists())

    def test_full_run_keeps_the_climate_files_and_index_entry(self):
        self._answer(lambda layer: {"type": "FeatureCollection", "features": [_zone(layer, 11.05, 60.75)]})
        block, tmp = self.fm.climate_floodzones(self.feats, self.polys)
        self.fm.install_climate(block, tmp)
        idx = self.fm.floodzones(self.feats, self.polys)
        self.assertEqual(idx["climate"], block)
        self.assertEqual(json.loads((self.out / "floodzones" / "index.json").read_text(encoding="utf-8"))["climate"], block)
        self.assertTrue((self.out / "floodzones" / "climate" / "3403.geojson").exists())
        plain = json.loads((self.out / "floodzones" / "3403.geojson").read_text(encoding="utf-8"))["features"]
        self.assertEqual({z["properties"]["layer"] for z in plain}, {14, 17, 19})
        self.assertTrue(all("climate" not in z["properties"] for z in plain))


@unittest.skipIf(shape is None, "shapely not installed (build-time dependency)")
class LandslideQueryBoxTests(unittest.TestCase):
    """The event query must cover every municipality outline; a fixed box once cut off Skjåk, Lom and Lesja."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("fetch_landslide_data", ROOT / "scripts" / "fetch_landslide_data.py")
        cls.fl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.fl)
        cls.feats = _load(DATA / "municipalities.geojson")["features"]
        cls.events = _load(DATA / "landslide" / "events.json")

    def test_query_box_covers_every_municipality_bbox(self):
        xmin, ymin, xmax, ymax = (float(v) for v in self.fl.query_box(f["geometry"] for f in self.feats).split(","))
        for f in self.feats:
            x0, y0, x1, y1 = f["properties"]["bbox"]
            self.assertTrue(xmin <= x0 and ymin <= y0 and x1 <= xmax and y1 <= ymax,
                            f"{f['properties']['name']}: bbox {f['properties']['bbox']} outside {xmin, ymin, xmax, ymax}")
            x0, y0, x1, y1 = shape(f["geometry"]).bounds
            self.assertTrue(xmin < x0 and ymin < y0 and x1 < xmax and y1 < ymax, f["properties"]["name"])

    def test_query_box_reaches_west_of_the_old_fixed_box(self):
        self.assertLess(float(self.fl.query_box(f["geometry"] for f in self.feats).split(",")[0]), 7.34)

    def test_query_box_follows_the_outlines_it_is_given(self):
        box = {"type": "Polygon", "coordinates": [[[5.0, 58.0], [6.0, 58.0], [6.0, 59.0], [5.0, 59.0], [5.0, 58.0]]]}
        xmin, ymin, xmax, ymax = (float(v) for v in self.fl.query_box([box]).split(","))
        self.assertEqual((round(xmin, 3), round(ymin, 3), round(xmax, 3), round(ymax, 3)),
                         (round(5.0 - self.fl.MARGIN, 3), round(58.0 - self.fl.MARGIN, 3),
                          round(6.0 + self.fl.MARGIN, 3), round(59.0 + self.fl.MARGIN, 3)))

    def test_fetch_all_sends_the_given_box_and_pages(self):
        pages = [{"features": [{"attributes": {"objectid": 1}}], "exceededTransferLimit": True},
                 {"features": [{"attributes": {"objectid": 2}}]}]
        urls = []

        def fake_get(url, *a, **k):
            urls.append(url)
            return pages[len(urls) - 1]

        self.fl.get = fake_get
        got = self.fl.fetch_all("7.2,59.7,13.0,62.8")
        self.assertEqual([f["attributes"]["objectid"] for f in got], [1, 2])
        self.assertTrue(all("geometry=7.2%2C59.7%2C13.0%2C62.8" in u for u in urls))
        self.assertEqual([int(u.split("resultOffset=")[1].split("&")[0]) for u in urls], [0, 1])

    def test_nve_error_envelope_raises(self):
        self.fl.get = lambda *a, **k: {"error": {"code": 500, "message": "busy"}}
        with self.assertRaises(self.fl.SourceError):
            self.fl.fetch_all("7.2,59.7,13.0,62.8")

    def test_bundled_events_are_consistent_and_include_the_west(self):
        ev, c = self.events["events"], self.events["counts"]
        self.assertEqual(len(ev), c["kept"])
        self.assertEqual(sum(c["per_municipality"].values()), c["kept"])
        bbox = {f["properties"]["id"]: f["properties"]["bbox"] for f in self.feats}
        for lon, lat, _kind, _year, _acc, mid in ev:
            x0, y0, x1, y1 = bbox[mid]
            self.assertTrue(x0 - 0.001 <= lon <= x1 + 0.001 and y0 - 0.001 <= lat <= y1 + 0.001, f"{mid}: {lon},{lat}")
        west = [e for e in ev if e[0] < 8.0]
        self.assertTrue(west, "no event west of 8.0 although Skjåk, Lom and Lesja reach there")
        self.assertIn("3433", {e[5] for e in west})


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
