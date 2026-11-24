"""The scripted map check (scripts/check_map.py) as a test. It starts a headless browser, so it runs only when asked for:

  HAZARD_MAP_CHECK=1 python -m unittest tests.test_map_check

The parts of the script that need no browser are always tested.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_map  # noqa: E402


class FeedAndPageTests(unittest.TestCase):
    def test_the_test_feed_is_marked_synthetic_and_names_real_municipalities(self):
        with tempfile.TemporaryDirectory() as td:
            check_map.test_feed(Path(td) / "feed")
            index = json.loads((Path(td) / "feed" / "index.json").read_text(encoding="utf-8"))
            feed = json.loads((Path(td) / "feed" / "check.json").read_text(encoding="utf-8"))
        self.assertEqual([s["slug"] for s in index["scenarios"]], ["check"])
        self.assertIn("SYNTHETIC", feed["label"])
        munis = {f["properties"]["id"]: f["properties"]["name"]
                 for f in json.loads((ROOT / "app" / "data" / "municipalities.geojson").read_text(encoding="utf-8"))["features"]}
        for w in feed["warnings"]:
            self.assertEqual(munis[w["municipality_id"]], w["municipality"])
            self.assertEqual([d["date"] for d in w["days"]], feed["covered_days"])
            self.assertTrue(all(d["level"] in (2, 3, 4) for d in w["days"]))

    def test_the_page_loads_the_check_only_when_asked(self):
        main = (ROOT / "app" / "js" / "main.js").read_text(encoding="utf-8")
        self.assertIn('q.get("selftest") === "1"', main)
        self.assertIn('import("./selftest.js")', main)          # a dynamic import: not fetched on an ordinary visit
        self.assertNotIn('from "./selftest.js"', main)
        selftest = (ROOT / "app" / "js" / "selftest.js").read_text(encoding="utf-8")
        self.assertNotIn("fetch(", selftest)                     # the check asks nothing of any server

    def test_the_browser_is_cut_off_from_everything_but_this_computer(self):
        src = (ROOT / "scripts" / "check_map.py").read_text(encoding="utf-8")
        self.assertIn("--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", src)


@unittest.skipUnless(os.environ.get("HAZARD_MAP_CHECK") == "1", "set HAZARD_MAP_CHECK=1 to run the browser check")
class BrowserTests(unittest.TestCase):
    def test_every_check_passes_at_desktop_and_phone_size(self):
        if not check_map.find_chrome():
            self.skipTest("no Chrome or Chromium found")
        self.assertEqual(check_map.main(["--keep"]), 0)


if __name__ == "__main__":
    unittest.main()
