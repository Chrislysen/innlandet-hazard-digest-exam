"""Today's warnings straight from NVE: hazard.live.lookup with the repository's stored inputs as the fake fetch. No network.

The live feed must carry exactly the facts app.export_run gives for the same input (checked on archived windows of real
warnings), no summary text, and must say "unable to determine" whenever the data cannot be trusted. It must write nothing,
touch no failure streak or KILL file, and never raise.
"""
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import app, config, fetch, live, pipeline  # noqa: E402

FIX = ROOT / "data" / "fixtures"
REAL = ROOT / "data" / "cases" / "real"
FIXTURE_TODAY = date(2026, 10, 28)  # the day the fixtures were made; they cover it and the two days after
REAL_OUT, REAL_FEED = ROOT / "out", ROOT / "app" / "feed"  # where a stray write would land

FACT_FIELDS = ("id", "municipality_id", "municipality", "hazard", "max_level", "days", "official", "attribution", "withheld")
SUMMARY_FIELDS = ("text_nb", "text_en", "unofficial_en")


def window_start(src: Path) -> date:
    """The first day of an archived window (the day the live request would have been made)."""
    return date.fromisoformat(json.loads((src / "source.json").read_text(encoding="utf-8"))["window"][0])


def fake(src: Path):
    """A fetcher that answers from a stored input, as the pipeline's replay does."""
    return lambda today: fetch.load_dir(src)


def listing(path: Path):
    """Names, sizes and modification times of everything under path, or None if it does not exist."""
    if not path.exists():
        return None
    if path.is_file():
        st = path.stat()
        return [(path.name, st.st_size, st.st_mtime_ns)]
    out = []
    for p in sorted(path.rglob("*")):
        st = p.stat()
        out.append((p.relative_to(path).as_posix(), None if p.is_dir() else st.st_size, st.st_mtime_ns))
    return out


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Counting:
    """A fetcher that counts its calls and delegates."""

    def __init__(self, inner):
        self.inner, self.calls, self.days = inner, 0, []
        self._lock = threading.Lock()

    def __call__(self, today):
        with self._lock:
            self.calls += 1
            self.days.append(today)
        return self.inner(today)


def failing(exc=None):
    def fetcher(today):
        raise exc or RuntimeError("no connection")
    return fetcher


class LiveCase(unittest.TestCase):
    def setUp(self):
        live.clear()
        self.addCleanup(live.clear)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        # every place the project writes is moved into the temp folder; a write there is seen by listing()
        for obj, name, value in ((config, "OUT_DIR", self.tmp / "out"), (config, "RAW_DIR", self.tmp / "raw"),
                                 (config, "FAILURE_STREAK_FILE", self.tmp / "out" / ".streak"),
                                 (config, "KILL_FILE", self.tmp / "KILL"), (app, "FEED_DIR", self.tmp / "feed")):
            p = mock.patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.clock = Clock()
        for name, value in (("_monotonic", self.clock),
                            ("_utcnow", lambda: datetime(2026, 11, 24, 12, 0, 0, tzinfo=timezone.utc))):
            p = mock.patch.object(live, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("no network in these tests"))
        p.start()
        self.addCleanup(p.stop)

    def exported(self, src: Path):
        """What export_run gives for a template-backend run of the same input, once approved."""
        d = pipeline.run("template", src)
        pipeline.approve(d, allow_flagged=True)
        return app.export_run(d)

    def look(self, src: Path, today: date):
        live.clear()  # a fresh question each time, not the answer kept for another input
        code, feed = live.lookup(today=today, fetcher=fake(src))
        self.assertEqual(code, 200)
        return feed

    def assert_unable(self, feed):
        self.assertEqual(feed["status"], "unable")
        self.assertEqual(feed["outcome"], "unable_to_determine")
        self.assertNotIn("warnings", feed)
        self.assertIn("NOT an all-clear", feed["text_en"])
        self.assertEqual((feed["text_nb"], feed["text_en"]), (pipeline.UNABLE_NB, pipeline.UNABLE_EN))
        self.assertTrue(feed["reason"])


class FactsMatchExportTests(LiveCase):
    SOURCES = [(REAL / "2023-08-07", None), (REAL / "2023-08-10", None), (REAL / "2025-10-03", None),
               (FIX / "synthetic_orange", FIXTURE_TODAY), (FIX / "synthetic_mixed", FIXTURE_TODAY),
               (FIX / "historical_hamar_2023", FIXTURE_TODAY)]

    def test_warnings_equal_those_of_an_exported_run_on_every_fact_field(self):
        for src, today in self.SOURCES:
            with self.subTest(src=src.name):
                feed, exp = self.look(src, today or window_start(src)), self.exported(src)
                self.assertTrue(exp["warnings"], "the input must hold warnings for this check to mean something")
                self.assertEqual(len(feed["warnings"]), len(exp["warnings"]))
                for w, e in zip(feed["warnings"], exp["warnings"]):
                    for k in FACT_FIELDS:
                        self.assertEqual(w[k], e[k], f"{e['id']} {k}")
                    self.assertEqual(list(w), list(e))  # same keys in the same order
                self.assertEqual(feed["covered_days"], exp["covered_days"])
                self.assertEqual((feed["official_labels"], feed["source_url"], feed["withheld_text"]),
                                 (exp["official_labels"], exp["source_url"], exp["withheld_text"]))
                self.assertEqual(feed["outcome"], exp["outcome"])

    def test_real_windows_have_levels_per_day_and_nves_own_text(self):
        for name in ("2023-08-07", "2025-10-03"):
            feed = self.look(REAL / name, window_start(REAL / name))
            self.assertGreater(len(feed["warnings"]), 0)
            for w in feed["warnings"]:
                self.assertTrue(w["days"])
                self.assertTrue(all(d["level"] in (2, 3, 4) and d["nb"] and d["en"] for d in w["days"]))
                self.assertEqual(w["max_level"], max(d["level"] for d in w["days"]))
                self.assertTrue(w["official"] and w["official"][0]["dates"])

    def test_no_summary_text_of_ours(self):
        for src, today in self.SOURCES:
            with self.subTest(src=src.name):
                for w in self.look(src, today or window_start(src))["warnings"]:
                    self.assertEqual([w[k] for k in SUMMARY_FIELDS], ["", "", ""])
                    self.assertIsNone(w["evidence"])

    def test_envelope_is_that_of_an_approved_export_without_approval(self):
        src = FIX / "synthetic_mixed"
        feed, exp = self.look(src, FIXTURE_TODAY), self.exported(src)
        self.assertEqual(list(feed), [k for k in exp if k != "approved_at"] + ["fetched"])
        self.assertEqual(feed["status"], "live")
        self.assertNotIn("approved_at", feed)
        self.assertIsNone(feed["backend"])
        self.assertIsNone(feed["label"])
        self.assertIs(feed["replay"], False)
        self.assertEqual(feed["mode"], "live")
        self.assertEqual(feed["fetched"], "2026-11-24T12:00:00Z")
        self.assertEqual(feed["covered_days"], ["2026-10-28", "2026-10-29", "2026-10-30"])
        json.dumps(feed, ensure_ascii=False)

    def test_flagged_official_text_is_withheld_as_in_an_export(self):
        src = FIX / "synthetic_injection"
        feed, exp = self.look(src, FIXTURE_TODAY), self.exported(src)
        w = feed["warnings"][0]
        self.assertTrue(w["withheld"])
        self.assertEqual(w["official"], [])
        self.assertEqual(w, {**exp["warnings"][0], **{k: "" for k in SUMMARY_FIELDS}, "evidence": None})

    def test_all_clear_is_live_with_no_warnings(self):
        feed = self.look(FIX / "real_green", FIXTURE_TODAY)
        self.assertEqual((feed["status"], feed["outcome"], feed["warnings"]), ("live", "all_clear", []))
        self.assertEqual(feed["covered_days"], ["2026-10-28", "2026-10-29", "2026-10-30"])
        exp = self.exported(FIX / "real_green")
        self.assertEqual(list(feed), [k for k in exp if k != "approved_at"] + ["fetched"])


class UnableTests(LiveCase):
    def broken_copy(self, hazard="flood", keep=0.5):
        src = self.tmp / "broken"
        shutil.copytree(FIX / "synthetic_orange", src)
        raw = (src / f"{hazard}.json").read_bytes()
        (src / f"{hazard}.json").write_bytes(raw[: int(len(raw) * keep)])
        return src

    def test_truncated_input_gives_the_unable_feed_shaped_as_an_exported_unable_run(self):
        src = self.broken_copy()
        with self.assertRaises(Exception):
            pipeline.run("template", src)
        exp = app.export_run(sorted(config.OUT_DIR.glob("run_*"))[-1])
        self.assertEqual(exp["status"], "unable")
        feed = self.look(src, FIXTURE_TODAY)
        self.assert_unable(feed)
        self.assertEqual(list(feed), list(exp))
        self.assertEqual((feed["text_nb"], feed["text_en"]), (exp["text_nb"], exp["text_en"]))
        self.assertEqual((feed["status"], feed["outcome"], feed["mode"], feed["source"]),
                         (exp["status"], exp["outcome"], "live", "live"))
        self.assertIsNone(feed["label"])

    def test_the_stored_truncated_fixture_gives_the_unable_feed(self):
        self.assert_unable(self.look(FIX / "synthetic_truncated", FIXTURE_TODAY))

    def test_incomplete_input_is_not_an_all_clear(self):
        src = self.tmp / "incomplete"
        shutil.copytree(FIX / "real_green", src)
        for h in config.HAZARDS:
            p = src / f"{h}.json"
            d = json.loads(p.read_text(encoding="utf-8"))
            for c in d["CountyList"]:
                if c["Id"] == config.COUNTY_ID:
                    c["MunicipalityList"] = c["MunicipalityList"][:-3]  # three municipalities missing
            p.write_text(json.dumps(d), encoding="utf-8")
        feed = self.look(src, FIXTURE_TODAY)
        self.assert_unable(feed)
        self.assertIn("missing", feed["reason"])

    def test_data_that_does_not_cover_today_is_unable(self):
        feed = self.look(REAL / "2023-08-07", FIXTURE_TODAY)  # an archived window asked for as if it were now
        self.assert_unable(feed)
        self.assertIn("not 'all clear'", feed["reason"])

    def test_missing_forecast_day_is_unable(self):
        feed = self.look(FIX / "synthetic_orange", date(2026, 10, 29))  # the data ends on the 30th, three days are needed
        self.assert_unable(feed)

    def test_a_fetch_that_raises_gives_the_unable_feed(self):
        for exc in (RuntimeError("no connection"), fetch.FetchError("flood: failed after 3 attempts: timed out"),
                    OSError("down"), ValueError("x"), KeyError("CountyList"), AssertionError("x")):
            with self.subTest(exc=type(exc).__name__):
                live.clear()
                code, feed = live.lookup(today=FIXTURE_TODAY, fetcher=failing(exc))
                self.assertEqual(code, 200)
                self.assert_unable(feed)
        live.clear()
        _, feed = live.lookup(today=FIXTURE_TODAY, fetcher=failing(fetch.FetchError("flood: failed after 3 attempts")))
        self.assertEqual(feed["reason"], "flood: failed after 3 attempts")

    def test_unable_feed_has_the_keys_of_an_exported_unable_run(self):
        self.assertEqual(list(live._unable_feed("r", "t")),
                         ["run", "started", "source", "label", "mode", "outcome", "status", "reason", "text_nb", "text_en"])

    def test_garbage_from_the_fetcher_never_raises(self):
        one = {"CountyList": [{"Id": "34", "MunicipalityList": [{"Id": 1, "Name": "x", "WarningList": [
            {"ActivityLevel": "3", "ValidFrom": None}]}]}]}
        garbage = [None, 0, "text", b"bytes", [], [1, 2], {}, {"flood": {}}, {"flood": 1, "landslide": 2},
                   {"flood": {}, "landslide": {}}, {"flood": None, "landslide": None},
                   {"flood": {"CountyList": None}, "landslide": {"CountyList": None}},
                   {"flood": {"CountyList": "x"}, "landslide": {"CountyList": [1]}},
                   {"flood": {"CountyList": [{"Id": "34"}]}, "landslide": {"CountyList": [{"Id": "34",
                                                                                             "MunicipalityList": "x"}]}},
                   {"flood": one, "landslide": one}, {"flood": one, "landslide": one, "extra": one},
                   {"flood": {"CountyList": []}, "landslide": {"CountyList": []}},
                   {"flood": {"CountyList": [{"Id": "34", "MunicipalityList": [None]}]}, "landslide": one}]
        for g in garbage:
            with self.subTest(garbage=repr(g)[:60]):
                live.clear()
                code, feed = live.lookup(today=FIXTURE_TODAY, fetcher=lambda today, g=g: g)
                self.assertEqual(code, 200)
                self.assert_unable(feed)
                json.dumps(feed)

    def test_never_raises_whatever_the_clock_or_cache_does(self):
        with mock.patch.object(live, "_build", side_effect=RuntimeError("boom")):
            code, feed = live.lookup(today=FIXTURE_TODAY, fetcher=fake(FIX / "synthetic_mixed"))
        self.assertEqual(code, 200)
        self.assert_unable(feed)
        live.clear()
        with mock.patch.object(live, "_monotonic", side_effect=RuntimeError("boom")):
            code, feed = live.lookup(today=FIXTURE_TODAY, fetcher=fake(FIX / "synthetic_mixed"))
        self.assertEqual(code, 200)
        self.assertEqual(feed["status"], "unable")


class NothingChangesTests(LiveCase):
    def watched(self):
        return {"tmp": listing(self.tmp), "out": listing(REAL_OUT), "feed": listing(REAL_FEED),
                "streak": listing(config.ROOT / "out" / ".failure_streak"), "kill": listing(config.ROOT / "KILL"),
                "raw": listing(config.ROOT / "data" / "raw")}

    def test_writes_nothing_anywhere(self):
        (self.tmp / "out").mkdir()
        (self.tmp / "out" / ".streak").write_text("2")
        (self.tmp / "KILL").write_text("engaged")  # a KILL file stops the pipeline's runs; this lookup does not read it
        before = self.watched()
        results = [live.lookup(today=FIXTURE_TODAY, fetcher=fake(FIX / "synthetic_mixed")),
                   live.lookup(today=FIXTURE_TODAY, fetcher=fake(FIX / "synthetic_mixed")),  # and from the cache
                   live.lookup(today=date(2026, 10, 29), fetcher=fake(FIX / "synthetic_mixed")),  # unable
                   live.lookup(today=FIXTURE_TODAY, fetcher=failing()),
                   live.lookup(today=date(2026, 10, 30), fetcher=fake(FIX / "synthetic_truncated"))]
        self.assertEqual([r[0] for r in results], [200] * 5)
        self.assertEqual(self.watched(), before)
        self.assertEqual((self.tmp / "out" / ".streak").read_text(), "2")
        self.assertEqual((self.tmp / "KILL").read_text(), "engaged")

    def test_the_default_fetch_asks_nve_like_fetch_all_but_saves_nothing(self):
        asked = []

        def hazard(h, start, end):
            asked.append((h, start, end))
            return fetch.load_dir(FIX / "synthetic_mixed")[h]
        before = self.watched()
        with mock.patch.object(fetch, "fetch_hazard", hazard), \
                mock.patch.object(fetch, "fetch_all", side_effect=AssertionError("would save the raw files")):
            code, feed = live.lookup(today=FIXTURE_TODAY)
        self.assertEqual((code, feed["status"]), (200, "live"))
        self.assertEqual(asked, [(h, FIXTURE_TODAY, date(2026, 10, 30)) for h in config.HAZARDS])
        self.assertEqual(self.watched(), before)
        self.assertFalse((config.RAW_DIR).exists())

    def test_no_run_no_streak_no_kill_check_no_backend(self):
        with mock.patch.object(pipeline, "run", side_effect=AssertionError("run")), \
                mock.patch.object(pipeline, "approve", side_effect=AssertionError("approve")), \
                mock.patch.object(pipeline, "_set_streak", side_effect=AssertionError("streak")), \
                mock.patch.object(pipeline, "_streak", side_effect=AssertionError("streak")), \
                mock.patch.object(pipeline, "check_kill_switch", side_effect=AssertionError("kill")), \
                mock.patch.dict("hazard.draft.BACKENDS", {k: mock.Mock(side_effect=AssertionError("backend"))
                                                          for k in ("template", "claude")}, clear=False):
            for src, ok in ((FIX / "synthetic_mixed", "live"), (FIX / "synthetic_truncated", "unable")):
                live.clear()
                self.assertEqual(self.look(src, FIXTURE_TODAY)["status"], ok)

    def test_the_guard_is_the_pipelines_own(self):
        with mock.patch.object(pipeline, "check_data_quality", side_effect=pipeline.DataQualityError("stop")) as g:
            feed = self.look(FIX / "synthetic_mixed", FIXTURE_TODAY)
        self.assert_unable(feed)
        self.assertEqual(feed["reason"], "stop")
        self.assertEqual(g.call_args.args[1], FIXTURE_TODAY)  # live mode: today and the days after, not a replay's baseline


class RequestTests(LiveCase):
    def test_only_an_empty_query_is_accepted(self):
        with mock.patch.object(live, "_fetch_nve", side_effect=AssertionError("must not fetch")):
            for q in ("x=1", "a", " ", "?", "&", "today=2026-10-28", "%20", "x", None, 0):
                with self.subTest(q=q):
                    self.assertEqual(live.lookup_query(q), (400, {"ok": False, "error": "bad_request"}))

    def test_an_empty_query_answers_from_the_fetch(self):
        with mock.patch.object(live, "_fetch_nve", fake(FIX / "synthetic_mixed")):
            code, feed = live.lookup_query("")
        self.assertEqual(code, 200)
        self.assertIn(feed["status"], ("live", "unable"))  # which one depends on today's date, not on this code
        self.assertEqual(feed["mode"], "live")

    def test_the_answer_is_a_copy(self):
        f = Counting(fake(FIX / "synthetic_mixed"))
        a = live.lookup(today=FIXTURE_TODAY, fetcher=f)[1]
        a["warnings"].clear()
        a["status"] = "approved"
        b = live.lookup(today=FIXTURE_TODAY, fetcher=f)[1]
        self.assertEqual(f.calls, 1)  # the second answer came from the cache
        self.assertEqual((b["status"], len(b["warnings"])), ("live", 1))


class CacheAndBrakeTests(LiveCase):
    def test_the_limits(self):
        self.assertEqual((live.CACHE_LIVE_S, live.CACHE_UNABLE_S, live.BRAKE_MAX, live.BRAKE_WINDOW_S), (600, 60, 6, 60))

    def test_a_live_answer_is_reused_for_ten_minutes(self):
        f = Counting(fake(FIX / "synthetic_mixed"))
        first = live.lookup(today=FIXTURE_TODAY, fetcher=f)
        self.clock.t += 599
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=f), first)
        self.assertEqual(f.calls, 1)
        self.clock.t += 1
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=f)[1]["status"], "live")
        self.assertEqual(f.calls, 2)

    def test_an_unable_answer_is_reused_for_one_minute(self):
        f = Counting(failing())
        first = live.lookup(today=FIXTURE_TODAY, fetcher=f)
        self.clock.t += 59
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=f), first)
        self.assertEqual(f.calls, 1)
        self.clock.t += 1
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=f)[1]["status"], "unable")
        self.assertEqual(f.calls, 2)

    def test_an_unable_answer_gives_way_to_a_live_one_when_nve_is_back(self):
        state = {"up": False}

        def fetcher(today):
            if not state["up"]:
                raise RuntimeError("down")
            return fetch.load_dir(FIX / "synthetic_mixed")
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=fetcher)[1]["status"], "unable")
        state["up"] = True
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=fetcher)[1]["status"], "unable")  # still within the minute
        self.clock.t += 60
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=fetcher)[1]["status"], "live")

    def test_a_change_of_date_is_never_served_from_the_cache(self):
        f = Counting(fake(FIX / "synthetic_mixed"))
        self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=f)[1]["status"], "live")
        self.assertEqual(live.lookup(today=date(2026, 10, 29), fetcher=f)[1]["status"], "unable")
        self.assertEqual(f.days, [FIXTURE_TODAY, date(2026, 10, 29)])

    def test_the_brake_serves_the_last_answer_then_busy(self):
        with mock.patch.object(live, "CACHE_UNABLE_S", 0):  # every call wants a fetch, so only the brake limits them
            f = Counting(failing())
            answers = []
            for _ in range(live.BRAKE_MAX):
                answers.append(live.lookup(today=FIXTURE_TODAY, fetcher=f))
                self.clock.t += 1
            self.assertEqual(f.calls, 6)
            self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=f), answers[-1])  # the last answer, no new fetch
            self.assertEqual(f.calls, 6)
            self.assertEqual(live.lookup(today=date(2026, 10, 29), fetcher=f),          # nothing to serve for another date
                             (429, {"ok": False, "error": "busy"}))
            self.assertEqual(f.calls, 6)
            self.clock.t += 60  # the minute has passed
            self.assertEqual(live.lookup(today=FIXTURE_TODAY, fetcher=f)[0], 200)
            self.assertEqual(f.calls, 7)

    def test_busy_with_nothing_kept(self):
        f = Counting(failing())
        for k in range(live.BRAKE_MAX):
            self.assertEqual(live.lookup(today=date(2026, 10, 1 + k), fetcher=f)[0], 200)
        self.assertEqual(live.lookup(today=date(2026, 10, 20), fetcher=f), (429, {"ok": False, "error": "busy"}))
        self.assertEqual(f.calls, 6)


class ThreadTests(LiveCase):
    def test_a_burst_of_requests_makes_one_fetch_and_all_get_the_same_feed(self):
        inner = fake(FIX / "synthetic_mixed")

        def slow(today):
            time.sleep(0.05)
            return inner(today)
        f = Counting(slow)
        n, results, errors = 16, [], []
        barrier = threading.Barrier(n)

        def work():
            try:
                barrier.wait(5)
                results.append(live.lookup(today=FIXTURE_TODAY, fetcher=f))
            except BaseException as e:  # noqa: BLE001
                errors.append(e)
        threads = [threading.Thread(target=work) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), n)
        self.assertEqual(f.calls, 1)
        self.assertTrue(all(r == results[0] and r[0] == 200 and r[1]["status"] == "live" for r in results))

    def test_threads_with_different_days_and_failures_do_not_raise_or_mix_up(self):
        good, bad = fake(FIX / "synthetic_mixed"), failing()
        out, errors = {}, []

        def work(k):
            try:
                today = date(2026, 10, 28) if k % 2 == 0 else date(2026, 10, 27)
                out[k] = live.lookup(today=today, fetcher=good if k % 3 else bad)
            except BaseException as e:  # noqa: BLE001
                errors.append(e)
        threads = [threading.Thread(target=work, args=(k,)) for k in range(24)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        self.assertEqual(len(out), 24)
        for code, feed in out.values():
            self.assertIn((code, feed.get("status"), feed.get("error")), {(200, "live", None), (200, "unable", None),
                                                                           (429, None, "busy")})
            if feed.get("status") == "live":
                self.assertEqual(feed["covered_days"], ["2026-10-28", "2026-10-29", "2026-10-30"])


if __name__ == "__main__":
    unittest.main()
