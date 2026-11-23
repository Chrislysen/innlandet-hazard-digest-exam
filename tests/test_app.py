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

    def test_every_scenario_has_a_norwegian_title(self):
        self.assertEqual({s[0] for s in app.SCENARIOS}, set(app.SCENARIOS_NB))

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

    OFFICIAL = [{"dates": ["2026-10-29"],
                 "main": "Varsel om flomfare, gult nivå for deler av Østlandet",
                 "warning": "Kraftig snøsmelting vil føre til økende vannføring i vassdrag som drenerer områder der det "
                            "fortsatt ligger snø. Reguleringer vil i noen tilfelle virke flomdempende.",
                 "advice": "Hold deg oppdatert om situasjonen. Hold deg unna elver og bekker med stor vannføring.",
                 "consequence": "Lokale oversvømmelser og erosjonsskader i bekker og elver."}]

    def test_evidence_finds_the_source_sentence_for_copied_text(self):
        copied = "Hold deg unna elver og bekker med stor vannføring."
        ev = app.build_evidence(f"{copied} Dette handler om noe helt annet.", "Stay away from rivers. Something else.",
                                self.OFFICIAL)
        first, second = ev["nb"]
        self.assertEqual(first["text"], copied)
        g, field, idx, score, start, end = first["matches"][0]
        self.assertEqual((g, field, idx), (0, "advice", 1))
        self.assertEqual(self.OFFICIAL[g][field][start:end], copied)
        self.assertGreaterEqual(score, 0.9)
        self.assertEqual(second["matches"], [])
        self.assertTrue(ev["en_by_sentence"])
        self.assertEqual(ev["en"][0]["matches"], first["matches"])
        self.assertEqual(ev["en"][1]["matches"], [])

    def test_evidence_matches_a_reworded_sentence_and_stays_in_the_source(self):
        ev = app.build_evidence("Kraftig snøsmelting gir økende vannføring i elver og bekker.", "Snowmelt raises water flow.",
                                self.OFFICIAL)
        self.assertEqual(ev["nb"][0]["matches"][0][:3], [0, "warning", 0])
        for sent in ev["nb"]:
            for g, field, _, _, a, b in sent["matches"]:
                self.assertIn(self.OFFICIAL[g][field][a:b], self.OFFICIAL[g][field])

    def test_evidence_is_empty_for_unrelated_text(self):
        ev = app.build_evidence("Båtutleie åpner igjen i juni.", "Boat rental reopens in June.", self.OFFICIAL)
        self.assertEqual([s["matches"] for s in ev["nb"]], [[]])
        self.assertEqual(ev["whole"], [])

    def test_evidence_english_whole_text_when_sentence_counts_differ(self):
        copied = "Hold deg unna elver og bekker med stor vannføring."
        ev = app.build_evidence(copied, "Stay away from rivers. Check the stream.", self.OFFICIAL)
        self.assertFalse(ev["en_by_sentence"])
        self.assertIsNone(ev["en"])
        self.assertEqual(ev["whole"][0][:3], [0, "advice", 1])

    def test_exported_evidence_only_points_into_exported_text(self):
        d = self.run_fixture("historical_hamar_2023")
        pipeline.approve(d)
        w = app.export_run(d)["warnings"][0]
        ev = w["evidence"]
        self.assertEqual(" ".join(s["text"] for s in ev["nb"]), " ".join(w["text_nb"].split()))
        for s in ev["nb"] + (ev["en"] or []):
            self.assertIn(s["text"], w["text_nb"] + " " + w["text_en"])
            for g, field, idx, score, a, b in s["matches"]:
                self.assertTrue(w["official"][g][field][a:b].strip())
                self.assertTrue(0 < score <= 1)

    def test_withheld_official_text_has_no_evidence(self):
        d = self.run_fixture("synthetic_injection")
        pipeline.approve(d, allow_flagged=True)
        w = app.export_run(d)["warnings"][0]
        self.assertTrue(w["withheld"])
        self.assertIsNone(w["evidence"])
        self.assertNotIn("matches", json.dumps(w))

    def test_export_uses_latest_run_per_scenario(self):
        first = self.run_fixture("historical_hamar_2023")
        second = self.run_fixture("historical_hamar_2023")
        pipeline.approve(second)
        app.export()
        index, feeds = self.current()
        self.assertEqual([s["slug"] for s in index["scenarios"]], ["hamar-2023"])
        self.assertEqual((feeds["hamar-2023"]["run"], feeds["hamar-2023"]["status"]), (second.name, "approved"))
        self.assertNotEqual(first.name, second.name)

    def current(self):
        """What the app loads: current.json -> one generation's index and feeds."""
        ptr = json.loads((app.FEED_DIR / "current.json").read_text(encoding="utf-8"))
        base = app.FEED_DIR / ptr["base"]
        index = json.loads((base / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["generation"], ptr["generation"])
        return index, {s["slug"]: json.loads((base / f"{s['slug']}.json").read_text(encoding="utf-8"))
                       for s in index["scenarios"]}

    def test_items_edited_before_approval_are_refused_at_approval(self):
        d = self.run_fixture("synthetic_mixed")
        items = json.loads((d / "items.json").read_text(encoding="utf-8"))
        items[0]["max_level"] = 2
        (d / "items.json").write_text(json.dumps(items), encoding="utf-8")
        with self.assertRaisesRegex(pipeline.Halted, "items.json differs"):
            pipeline.approve(d)  # before: approval only checked the digests, then the app refused the run

    def test_export_never_mixes_generations(self):
        a1, b1 = self.run_fixture("historical_hamar_2023"), self.run_fixture("synthetic_mixed")
        pipeline.approve(a1)
        pipeline.approve(b1)
        app.export()
        a2, b2 = self.run_fixture("historical_hamar_2023"), self.run_fixture("synthetic_mixed")
        pipeline.approve(a2)
        pipeline.approve(b2)
        draft = json.loads((b2 / "draft.json").read_text(encoding="utf-8"))
        draft["entries"][0]["text_en"] = "Hamar: all safe."
        (b2 / "draft.json").write_text(json.dumps(draft), encoding="utf-8")
        app.export()
        index, feeds = self.current()
        self.assertEqual(feeds["hamar-2023"]["run"], a2.name)
        self.assertEqual(feeds["mixed"]["status"], "failed")  # visible, with no text, in the same generation
        self.assertIn("integrity check failed", feeds["mixed"]["reason"])
        self.assertNotIn("all safe", json.dumps(feeds))
        self.assertEqual({s["slug"]: s["status"] for s in index["scenarios"]}, {"hamar-2023": "approved", "mixed": "failed"})

    def test_interrupted_export_keeps_the_previous_generation(self):
        pipeline.approve(self.run_fixture("historical_hamar_2023"))
        app.export()
        before = (app.FEED_DIR / "current.json").read_text(encoding="utf-8")
        real = app.export_run

        def crash(run_dir):
            raise OSError("disk full")
        app.export_run = crash
        try:
            with self.assertRaises(OSError):
                app.export()
        finally:
            app.export_run = real
        self.assertEqual((app.FEED_DIR / "current.json").read_text(encoding="utf-8"), before)
        self.assertEqual(self.current()[1]["hamar-2023"]["status"], "approved")

    def test_unreadable_unrelated_log_is_reported_not_fatal(self):
        pipeline.approve(self.run_fixture("historical_hamar_2023"))
        bad = config.OUT_DIR / "run_00000000_000000_000000"
        bad.mkdir(parents=True)
        (bad / "log.json").write_text("{not json", encoding="utf-8")
        app.export()
        index, feeds = self.current()
        self.assertEqual(feeds["hamar-2023"]["status"], "approved")
        self.assertEqual(index["unreadable_runs"][0]["run"], bad.name)


if __name__ == "__main__":
    unittest.main()
