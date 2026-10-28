import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import config, draft, fetch, pipeline  # noqa: E402


class DependencyFailureTests(unittest.TestCase):
    """ST2: failures outside our data files (logs/stress/ST2_dependency_failure.md)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, config.RAW_DIR)
        self.addCleanup(lambda: (setattr(config, "OUT_DIR", old[0]), setattr(config, "FAILURE_STREAK_FILE", old[1]),
                                 setattr(config, "KILL_FILE", old[2]), setattr(config, "RAW_DIR", old[3])))
        config.OUT_DIR = Path(tmp.name) / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
        config.KILL_FILE = Path(tmp.name) / "KILL"
        config.RAW_DIR = Path(tmp.name) / "raw"
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(fetch.time, "sleep", lambda s: None).start()  # no real back-off waits in tests

    def live_run_with(self, error):
        calls = []

        def urlopen(req, timeout=None):
            calls.append(req.full_url)
            raise error

        with mock.patch.object(fetch.urllib.request, "urlopen", urlopen):
            with self.assertRaises(Exception):
                pipeline.run("template")
        run_dir = sorted(config.OUT_DIR.glob("run_*"))[-1]
        return json.loads((run_dir / "log.json").read_text(encoding="utf-8")), \
            (run_dir / "digest.md").read_text(encoding="utf-8"), calls

    def test_api_timeout_is_unable_to_determine(self):
        log, digest, calls = self.live_run_with(TimeoutError("timed out"))
        self.assertEqual(log["outcome"], "unable_to_determine")
        self.assertIn(pipeline.UNABLE_EN, digest)
        self.assertNotIn("No flood or landslide warnings", digest)
        self.assertEqual(len(calls), config.FETCH_RETRIES)  # retried, then gave up

    def test_api_server_error_is_unable_to_determine(self):
        err = urllib.error.HTTPError("https://api01.nve.no/", 503, "Service Unavailable", {}, None)
        log, digest, _ = self.live_run_with(err)
        self.assertEqual(log["outcome"], "unable_to_determine")
        self.assertIn("503", log["error"])

    def test_three_failed_runs_engage_the_kill_switch(self):
        for _ in range(config.MAX_CONSECUTIVE_FAILURES):
            self.live_run_with(TimeoutError("timed out"))
        self.assertTrue(config.KILL_FILE.exists())
        with self.assertRaises(pipeline.Halted):
            pipeline.run("template")

    def test_agent_cli_missing_falls_back_to_template(self):
        def no_cli(*a, **k):
            raise FileNotFoundError("claude")

        with mock.patch.object(draft.subprocess, "run", no_cli):
            run_dir = pipeline.run("claude", ROOT / "data" / "fixtures" / "synthetic_orange")
        log = json.loads((run_dir / "log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["outcome"], "digest")
        self.assertTrue(log["degraded"])
        self.assertEqual(log["cost_assumed_usd"], config.MAX_BUDGET_USD)  # no cost report: granted budget counted
        self.assertIn("template", (run_dir / "digest.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
