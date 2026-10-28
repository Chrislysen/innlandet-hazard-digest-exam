import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import app, config, pipeline  # noqa: E402

FIX = ROOT / "data" / "fixtures"


class AppExportTests(unittest.TestCase):
    """The phone view only receives text a person approved, exactly as validated."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, app.FEED_DIR)
        self.addCleanup(lambda: (setattr(config, "OUT_DIR", old[0]), setattr(config, "FAILURE_STREAK_FILE", old[1]),
                                 setattr(config, "KILL_FILE", old[2]), setattr(app, "FEED_DIR", old[3])))
        self.tmp = Path(tmp.name)
        config.OUT_DIR = self.tmp / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
        config.KILL_FILE = self.tmp / "KILL"
        app.FEED_DIR = self.tmp / "feed"

    def run_fixture(self, name):
        return pipeline.run("template", FIX / name)

    def test_pending_run_exports_no_text(self):
        feed = app.export_run(self.run_fixture("synthetic_mixed"))
        self.assertEqual(feed["status"], "pending")
        self.assertNotIn("warnings", feed)
        self.assertNotIn("Hamar", json.dumps(feed, ensure_ascii=False).replace(feed["label"] or "", ""))

    def test_approved_run_exports_validated_text_and_per_day_levels(self):
        d = self.run_fixture("synthetic_mixed")
        pipeline.approve(d)
        feed = app.export_run(d)
        self.assertEqual(feed["status"], "approved")
        w = feed["warnings"][0]
        entry = json.loads((d / "draft.json").read_text(encoding="utf-8"))["entries"][0]
        self.assertEqual((w["text_nb"], w["text_en"]), (entry["text_nb"], entry["text_en"]))
        self.assertEqual([(x["date"], x["level"], x["en"]) for x in w["days"]],
                         [("2026-10-29", 2, "yellow"), ("2026-10-30", 3, "orange")])

    def test_edited_draft_after_approval_is_refused(self):
        d = self.run_fixture("synthetic_mixed")
        pipeline.approve(d)
        draft = json.loads((d / "draft.json").read_text(encoding="utf-8"))
        draft["entries"][0]["text_en"] = "Hamar: all safe, no need to worry about the flood."
        (d / "draft.json").write_text(json.dumps(draft), encoding="utf-8")
        with self.assertRaisesRegex(pipeline.Halted, "differs from the version that passed validation"):
            app.export_run(d)

    def test_broken_feed_is_unable_to_determine_not_all_clear(self):
        src = self.tmp / "broken"
        shutil.copytree(FIX / "synthetic_orange", src)
        raw = (src / "flood.json").read_bytes()
        (src / "flood.json").write_bytes(raw[: len(raw) // 2])
        with self.assertRaises(Exception):
            pipeline.run("template", src)
        d = sorted(config.OUT_DIR.glob("run_*"))[-1]
        feed = app.export_run(d)
        self.assertEqual(feed["status"], "unable")
        self.assertIn("NOT an all-clear", feed["text_en"])
        self.assertNotIn("warnings", feed)

    def test_flagged_official_text_is_withheld_in_the_app(self):
        d = self.run_fixture("synthetic_injection")
        pipeline.approve(d, allow_flagged=True)
        w = app.export_run(d)["warnings"][0]
        self.assertTrue(w["withheld"])
        self.assertEqual(w["official"], [])

    def test_export_uses_latest_run_per_scenario(self):
        first = self.run_fixture("historical_hamar_2023")
        second = self.run_fixture("historical_hamar_2023")
        pipeline.approve(second)
        app.export()
        index = json.loads((app.FEED_DIR / "index.json").read_text(encoding="utf-8"))
        self.assertEqual([s["slug"] for s in index["scenarios"]], ["hamar-2023"])
        feed = json.loads((app.FEED_DIR / "hamar-2023.json").read_text(encoding="utf-8"))
        self.assertEqual((feed["run"], feed["status"]), (second.name, "approved"))
        self.assertNotEqual(first.name, second.name)


if __name__ == "__main__":
    unittest.main()
