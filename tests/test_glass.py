"""The kiosk's "Behind the glass" data, the sandboxed demo feed behind /stage, and the pages that serve them."""
import http.client
import http.server
import json
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import kiosk  # noqa: E402
import recheck_attempts  # noqa: E402
from hazard import config, validate  # noqa: E402


def tearDownModule():
    shutil.rmtree(kiosk.TMP, ignore_errors=True)


def snapshot(root: Path) -> list:
    return sorted((str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*")) if root.exists() else []


def fake_run(tmp: Path, name: str = "fake_run") -> Path:
    """A results folder with one development case, one held-out case and one case without a split."""
    d = tmp / name
    d.mkdir(parents=True)
    with zipfile.ZipFile(d / "cases.zip", "w") as z:
        for cid, meta in (("dev-1", {"split": "dev"}), ("held-1", {"split": "heldout"}), ("nosplit-1", {})):
            z.writestr(f"cases/{cid}/case.json", json.dumps({"id": cid, **meta}))
            z.writestr(f"cases/{cid}/record.json", json.dumps({"published": False}))
            z.writestr(f"cases/{cid}/run/items.json", "[]")
            z.writestr(f"cases/{cid}/run/log.json", json.dumps({"status": "pending_approval", "attempts": []}))
            z.writestr(f"cases/{cid}/run/draft.json", json.dumps({"backend": "claude", "entries": []}))
            z.writestr(f"cases/{cid}/run/attempts/attempt_1.json", json.dumps({"entries": [], "problems": []}))
    return tmp


class PatchedResults(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        old = (kiosk.RESULTS, kiosk.GLASS_RUNS, dict(kiosk._GLASS))
        self.addCleanup(lambda: (setattr(kiosk, "RESULTS", old[0]), setattr(kiosk, "GLASS_RUNS", old[1]),
                                 kiosk._GLASS.clear(), kiosk._GLASS.update(old[2])))
        kiosk.RESULTS = fake_run(self.tmp)
        kiosk.GLASS_RUNS = ("fake_run",)
        kiosk._GLASS.clear()


class RefusalTests(PatchedResults):
    def test_dev_case_is_served(self):
        self.assertEqual(kiosk.glass_case("fake_run", "dev-1")["case"], "dev-1")

    def test_held_out_and_unmarked_cases_are_refused_before_any_file_is_read(self):
        for cid in ("held-1", "nosplit-1"):
            with self.assertRaises(kiosk.GlassError) as e:
                kiosk.glass_case("fake_run", cid)
            self.assertEqual(e.exception.code, 403)

    def test_unknown_and_malformed_requests(self):
        for run, cid, code in (("fake_run", "nope", 404), ("fake_run", "../x", 400), ("fake_run", "", 400),
                               ("other_run", "dev-1", 404), ("../fake_run", "dev-1", 404)):
            with self.assertRaises(kiosk.GlassError) as e:
                kiosk.glass_case(run, cid)
            self.assertEqual(e.exception.code, code, (run, cid))

    def test_index_never_lists_a_case_that_is_not_dev(self):
        ids = [c["id"] for r in kiosk.glass_index()["runs"] for c in r["cases"]]
        self.assertEqual(ids, ["dev-1"])

    def test_refusal_over_http_leaves_the_message_generic(self):
        srv, port = serve()
        self.addCleanup(stop, srv)
        status, body = get(port, "/api/glass/case?run=fake_run&id=held-1")
        self.assertEqual(status, 403)
        self.assertNotIn("heldout", body.decode())


class StoredDataTests(unittest.TestCase):
    """What the page shows is what the stored run says, plus today's checker on the stored text."""

    @classmethod
    def setUpClass(cls):
        cls.stories = {s["id"]: s for s in kiosk.GLASS_STORIES}

    def zip_of(self, run):
        return zipfile.ZipFile(ROOT / "eval" / "results" / run / "cases.zip")

    def test_every_listed_case_is_dev_in_its_own_case_json(self):
        for r in kiosk.glass_index()["runs"]:
            with self.zip_of(r["run"]) as z:
                self.assertGreater(len(r["cases"]), 0)
                for c in r["cases"]:
                    self.assertEqual(json.loads(z.read(f"cases/{c['id']}/case.json"))["split"], "dev")

    def test_case_data_equals_the_zip(self):
        st = self.stories["window"]
        d = kiosk.glass_case(st["run"], st["case"])
        with self.zip_of(st["run"]) as z:
            base = f"cases/{st['case']}/"
            items = json.loads(z.read(base + "run/items.json"))
            self.assertEqual(d["window"]["items"], len(items))
            for a in d["attempts"]:
                stored = json.loads(z.read(f"{base}run/attempts/attempt_{a['n']}.json"))
                self.assertEqual(a["problems"], stored["problems"])
                self.assertEqual(a["feedback"], stored["feedback"])
                self.assertEqual(a["entries"], len(stored["entries"]))
                self.assertEqual(a["cost_usd"], round(sum(c["cost_usd"] for c in stored["call_log"]), 6))
                self.assertEqual([c["latency_s"] for c in a["calls"]], [c["latency_s"] for c in stored["call_log"]])
                by_id = {e["id"]: e for e in stored["entries"]}
                for r in a["rows"]:
                    self.assertEqual((r["nb"], r["en"]), (by_id[r["id"]]["text_nb"], by_id[r["id"]]["text_en"]))
                    self.assertEqual(r["problems"], [p for p in stored["problems"] if p.startswith(r["id"] + ".")])
            by_id = {i["id"]: i for i in items}
            for r in d["items"]:
                self.assertEqual(r["days"], by_id[r["id"]]["days"])
            self.assertEqual(d["status"], json.loads(z.read(base + "run/log.json"))["status"])

    def test_today_checker_column_is_validate_on_the_stored_text(self):
        for st in self.stories.values():
            d = kiosk.glass_case(st["run"], st["case"])
            with self.zip_of(st["run"]) as z:
                base = f"cases/{st['case']}/"
                items = [recheck_attempts.item_from_dict(i) for i in json.loads(z.read(base + "run/items.json"))]
                for a in d["attempts"]:
                    stored = json.loads(z.read(f"{base}run/attempts/attempt_{a['n']}.json"))
                    now = validate.validate(items, {"entries": stored["entries"]})
                    self.assertEqual(a["now"]["ok"], now.ok)
                    self.assertEqual(a["now"]["problems"], len(now.problems))

    def test_default_story_is_rejected_for_a_reason_that_holds_today_then_repaired(self):
        st = self.stories["window"]
        d = kiosk.glass_case(st["run"], st["case"])
        a1, a2 = d["attempts"]
        self.assertFalse(a1["ok"])
        self.assertTrue(a2["ok"])
        self.assertFalse(a1["now"]["ok"])          # today's checker rejects attempt 1 too
        self.assertEqual(d["outcome"], 2)
        self.assertTrue(a1["rows"][0]["problems"])  # the rejected entry comes first
        self.assertEqual(d["status"], "pending_approval")
        self.assertFalse(d["published"])

    def test_f22_story_shows_text_that_was_rejected_then_and_accepted_now(self):
        st = self.stories["f22"]
        self.assertIn("20261028_211729", st["run"])
        d = kiosk.glass_case(st["run"], st["case"])
        a1 = d["attempts"][0]
        self.assertFalse(a1["ok"])
        self.assertTrue(a1["now"]["ok"])
        bad = [r for r in a1["rows"] if r["status"] == "rejected"]
        self.assertTrue(bad)
        self.assertIn("jord- og flomskred", bad[0]["nb"])
        self.assertEqual(bad[0]["now"], [])

    def test_subset_is_capped_and_counts_are_honest(self):
        big = kiosk.glass_case(kiosk.GLASS_RUNS[0], "real-2018-05-09")
        a = big["attempts"][0]
        self.assertLessEqual(a["shown"], kiosk.SHOW_REJECTED + kiosk.SHOW_ACCEPTED)
        self.assertLess(a["shown"], a["entries"])
        self.assertEqual(a["entries"], 82)


class StageFeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = config.OUT_DIR
        cls.before = (snapshot(config.OUT_DIR), config.KILL_FILE.exists(), config.OUT_DIR, config.KILL_FILE,
                      config.FAILURE_STREAK_FILE, kiosk.hazard_app.FEED_DIR, snapshot(ROOT / "app" / "feed"))
        cls.old = (kiosk.STAGE_ROOT, list(kiosk._STAGE))
        kiosk.STAGE_ROOT = Path(cls.tmp.name) / "stage"
        kiosk._STAGE.clear()
        cls.feed = kiosk.stage_feed()

    @classmethod
    def tearDownClass(cls):
        kiosk.STAGE_ROOT = cls.old[0]
        kiosk._STAGE[:] = cls.old[1]
        cls.tmp.cleanup()

    def current(self):
        cur = json.loads((self.feed / "current.json").read_text("utf-8"))
        return self.feed / cur["base"]

    def test_real_out_kill_and_app_feed_are_untouched(self):
        b = self.before
        self.assertEqual(snapshot(config.OUT_DIR), b[0])
        self.assertEqual(config.KILL_FILE.exists(), b[1])
        self.assertEqual((config.OUT_DIR, config.KILL_FILE, config.FAILURE_STREAK_FILE, kiosk.hazard_app.FEED_DIR), b[2:6])
        self.assertEqual(snapshot(ROOT / "app" / "feed"), b[6])

    def test_feed_lives_in_the_sandbox(self):
        self.assertTrue(str(self.feed).startswith(self.tmp.name))
        self.assertTrue((self.current() / "index.json").exists())

    def test_scenarios_are_template_text_approved_in_the_sandbox(self):
        base = self.current()
        gran = json.loads((base / "gran-2025-10-03.json").read_text("utf-8"))
        self.assertEqual((gran["status"], gran["backend"]), ("approved", "template"))
        self.assertIn("3446-flood", [w["id"] for w in gran["warnings"]])
        inj = json.loads((base / "injection.json").read_text("utf-8"))
        self.assertTrue(any(w["withheld"] for w in inj["warnings"]))
        broken = json.loads((base / "truncated.json").read_text("utf-8"))
        self.assertEqual(broken["status"], "unable")
        self.assertNotIn("warnings", broken)


def serve():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), kiosk.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def stop(srv):
    srv.shutdown()
    srv.server_close()


def get(port: int, path: str):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


class ServedPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.old = (kiosk.STAGE_ROOT, list(kiosk._STAGE))
        kiosk.STAGE_ROOT = Path(cls.tmp.name) / "stage"
        kiosk._STAGE.clear()
        cls.srv, cls.port = serve()

    @classmethod
    def tearDownClass(cls):
        stop(cls.srv)
        kiosk.STAGE_ROOT = cls.old[0]
        kiosk._STAGE[:] = cls.old[1]
        cls.tmp.cleanup()

    def test_pages_and_stylesheet(self):
        for path in ("/glass", "/stage", "/theme.css", "/app/", "/app/js/main.js", "/api/glass"):
            status, body = get(self.port, path)
            self.assertEqual(status, 200, path)
        self.assertIn(b"Behind the glass", get(self.port, "/glass")[1])
        self.assertIn(b"approved in a sandbox for this demonstration", get(self.port, "/stage")[1])

    def test_app_feed_is_served_from_the_sandbox(self):
        status, body = get(self.port, "/app/feed/current.json")
        self.assertEqual(status, 200)
        base = json.loads(body)["base"]
        status, body = get(self.port, "/app/feed/" + base + "index.json")
        self.assertEqual(status, 200)
        self.assertIn("gran-2025-10-03", [s["slug"] for s in json.loads(body)["scenarios"]])

    def test_case_endpoint_serves_a_dev_case(self):
        st = kiosk.GLASS_STORIES[0]
        status, body = get(self.port, f"/api/glass/case?run={st['run']}&id={st['case']}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["case"], st["case"])
        self.assertEqual(get(self.port, "/api/glass/case?run=nope&id=x")[0], 404)

    def test_app_paths_cannot_leave_the_app_folder(self):
        for path in ("/app/%2e%2e/README.md", "/app/feed/%2e%2e/%2e%2e/README.md", "/app/..%5cREADME.md", "/app/js/"):
            self.assertEqual(get(self.port, path)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
