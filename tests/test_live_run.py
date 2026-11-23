"""scripts/live_run.py: the unattended run used by .github/workflows/live.yml. No network, no real out/ or KILL."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from hazard import config, fetch, pipeline  # noqa: E402
import live_run  # noqa: E402

FIX = ROOT / "data" / "fixtures" / "real_green"  # saved NVE window 2026-10-28 .. 2026-10-30
TODAY = date(2026, 10, 28)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class LiveRunTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        for name, value in (("OUT_DIR", self.tmp / "out"), ("FAILURE_STREAK_FILE", self.tmp / "out" / ".failure_streak"),
                            ("KILL_FILE", self.tmp / "KILL"), ("RAW_DIR", self.tmp / "raw")):
            patcher = mock.patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        sleeper = mock.patch.object(fetch.time, "sleep", lambda s: None)  # no real back-off waits
        sleeper.start()
        self.addCleanup(sleeper.stop)
        self.urls = []

    def nve_answers(self):
        """Replace the network: the saved real window answers for each hazard in the URL."""
        def urlopen(req, timeout=None):
            self.urls.append(req.full_url)
            hazard = "flood" if "/flood/" in req.full_url else "landslide"
            return FakeResponse((FIX / f"{hazard}.json").read_bytes())
        return mock.patch.object(fetch.urllib.request, "urlopen", urlopen)

    def nve_down(self):
        def urlopen(req, timeout=None):
            self.urls.append(req.full_url)
            raise urllib.error.URLError("connection refused")
        return mock.patch.object(fetch.urllib.request, "urlopen", urlopen)

    def run_once(self, **kw):
        with self.nve_answers():
            return live_run.execute(today=TODAY, **kw)

    def outage_once(self, **kw):
        with self.nve_down():
            return live_run.execute(simulate_outage=True, today=TODAY, **kw)

    def test_live_run_writes_a_correct_record(self):
        r = self.run_once()
        self.assertEqual(r["outcome"], "all_clear")
        self.assertEqual(r["run_status"], "pending_approval")
        self.assertFalse(r["approved"])
        self.assertEqual(r["items"], 0)
        self.assertEqual(r["covered_days"], ["2026-10-28", "2026-10-29", "2026-10-30"])
        self.assertEqual((r["failure_streak_before"], r["failure_streak_after"]), (0, 0))
        self.assertFalse(r["kill_file_exists"])
        self.assertEqual(r["backend"], "template")
        self.assertRegex(r["time_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertTrue(r["git_commit"])
        self.assertEqual(sorted(r["input_sha256"]), ["flood.json", "landslide.json"])
        raw = config.RAW_DIR / TODAY.isoformat()
        self.assertEqual(r["input_sha256"]["flood.json"], live_run.sha256(raw / "flood.json"))
        log = json.loads((config.OUT_DIR / r["run_folder"] / "log.json").read_text(encoding="utf-8"))
        self.assertEqual((log["outcome"], log["status"]), (r["outcome"], r["run_status"]))
        self.assertEqual(len(self.urls), 2)  # one request round: flood and landslide
        self.assertFalse((config.OUT_DIR / "published").exists())  # nothing approved or published

    def test_main_writes_the_record_and_the_step_summary(self):
        record, summary = self.tmp / "sub" / "live_record.json", self.tmp / "summary.md"
        real = live_run.execute
        with self.nve_answers(), mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}),                 mock.patch.object(live_run, "execute", lambda sim, rst: real(sim, rst, today=TODAY)),                 mock.patch("sys.stdout", io.StringIO()):
            code = live_run.main(["--record", str(record)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(record.read_text(encoding="utf-8"))["outcome"], "all_clear")
        text = summary.read_text(encoding="utf-8")
        self.assertIn("### Live run", text)
        self.assertIn("all_clear", text)
        self.assertIn("nothing is approved or published", text)

    def test_simulated_outage_increments_the_streak(self):
        r = self.outage_once()
        self.assertEqual(r["outcome"], "unable_to_determine")
        self.assertEqual(r["run_status"], "failed")
        self.assertIsNone(r["items"])
        self.assertEqual((r["failure_streak_before"], r["failure_streak_after"]), (0, 1))
        self.assertFalse(r["kill_file_exists"])
        self.assertTrue(r["simulate_outage"])
        self.assertEqual(r["input_sha256"], {})
        self.assertTrue(self.urls and all(u.startswith(live_run.UNREACHABLE_API.split("{")[0]) for u in self.urls))
        self.assertEqual(len(self.urls), config.FETCH_RETRIES)  # the fetch's own retries, no more
        self.assertEqual(config.API_BASE, "https://api01.nve.no/hydrology/forecast/{hazard}/v1.0.10/api/CountySummary/1/{start}/{end}")

    def test_third_consecutive_failure_creates_kill(self):
        for expected in (1, 2):
            r = self.outage_once()
            self.assertEqual(r["failure_streak_after"], expected)
            self.assertFalse(r["kill_file_exists"])
        r = self.outage_once()
        self.assertEqual(r["failure_streak_after"], config.MAX_CONSECUTIVE_FAILURES)
        self.assertTrue(r["kill_file_exists"])
        self.assertFalse(r["kill_file_exists_before"])
        self.assertTrue(config.KILL_FILE.exists())

    def test_a_successful_run_resets_the_streak(self):
        self.outage_once()
        self.outage_once()
        r = self.run_once()
        self.assertEqual((r["failure_streak_before"], r["failure_streak_after"]), (2, 0))

    def test_run_with_kill_present_is_halted_and_reports_it(self):
        for _ in range(config.MAX_CONSECUTIVE_FAILURES):
            self.outage_once()
        self.urls.clear()
        r = self.run_once()  # the network would answer, but the kill switch must stop the run first
        self.assertEqual(r["outcome"], "halted")
        self.assertEqual(r["run_status"], "halted")
        self.assertIn("kill switch engaged", r["error"])
        self.assertTrue(r["kill_file_exists_before"] and r["kill_file_exists"])
        self.assertEqual(self.urls, [])  # no fetch
        self.assertIsNone(r["run_folder"])
        self.assertEqual(r["failure_streak_after"], config.MAX_CONSECUTIVE_FAILURES)

    def test_reset_clears_both_and_the_next_run_works(self):
        for _ in range(config.MAX_CONSECUTIVE_FAILURES):
            self.outage_once()
        r = self.run_once(reset_kill=True)
        self.assertTrue(r["reset_kill"])
        self.assertTrue(r["kill_file_exists_before"])
        self.assertEqual(r["failure_streak_before"], config.MAX_CONSECUTIVE_FAILURES)
        self.assertFalse(r["kill_file_exists"])
        self.assertEqual(r["failure_streak_after"], 0)
        self.assertEqual(r["outcome"], "all_clear")
        self.assertFalse(config.KILL_FILE.exists())

    def test_reset_helper_removes_exactly_the_two_files(self):
        config.OUT_DIR.mkdir(parents=True)
        config.KILL_FILE.write_text("x", encoding="utf-8")
        config.FAILURE_STREAK_FILE.write_text("3", encoding="utf-8")
        other = config.OUT_DIR / "keep.txt"
        other.write_text("keep", encoding="utf-8")
        live_run.reset_kill_switch()
        self.assertFalse(config.KILL_FILE.exists() or config.FAILURE_STREAK_FILE.exists())
        self.assertTrue(other.exists())

    def test_state_file_always_exists_after_a_run(self):
        # the workflow cache stores out/.failure_streak; a missing file would let an older cache entry come back
        config.OUT_DIR.mkdir(parents=True)
        config.KILL_FILE.write_text("set by hand", encoding="utf-8")
        r = self.run_once()
        self.assertEqual(r["outcome"], "halted")
        self.assertTrue(config.FAILURE_STREAK_FILE.exists())

    def test_harness_crash_is_the_only_nonzero_exit(self):
        with mock.patch.object(live_run, "execute", side_effect=OSError("disk full")), \
                mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(live_run.main(["--record", str(self.tmp / "r.json")]), 3)


if __name__ == "__main__":
    unittest.main()
