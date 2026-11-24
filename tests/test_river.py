"""River flow at one gauging station: hazard.river.lookup with a fake NVE. No network."""
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import config, river  # noqa: E402

STATION = "2.145.0"
KEY = "TEST-KEY-0123456789abcdef"
IDS = [r[0] for r in json.loads((ROOT / "app" / "data" / "river_stations.json").read_text("utf-8"))["rows"]]
_REAL_KEY = river._key  # setUp replaces river._key with a fake
UNAVAILABLE = (502, {"ok": False, "error": "source_unavailable"})
BAD = (400, {"ok": False, "error": "bad_station"})


_DEFAULT = object()


def hydapi(station=STATION, observations=_DEFAULT, **extra):
    if observations is _DEFAULT:
        observations = [{"time": "2026-11-24T17:00:00Z", "value": 45.2, "correction": 0, "quality": 1}]
    s = {"stationId": station, "stationName": "x", "parameter": 1001, "parameterName": "Vannføring",
         "parameterNameEng": "Discharge", "serieVersionNo": 2, "method": "Instantaneous", "unit": "m³/s",
         "observationCount": len(observations) if isinstance(observations, list) else 0, "observations": observations}
    s.update(extra)
    return {"currentLink": "x", "apiVersion": "1.0", "license": "https://data.norge.no/nlod/en",
            "createdAt": "2026-11-24T17:31:02Z", "queryTime": "00:00:00.004", "itemCount": 1, "data": [s]}


class FakeNve:
    """Stands in for urlopen. answer: a dict (sent as JSON), bytes (sent as is), an exception to raise, or a function of
    the station id returning one of those."""

    def __init__(self, answer=None):
        self.answer = answer
        self.reqs = []
        self.timeouts = []
        self._lock = threading.Lock()

    @property
    def calls(self):
        return [r.full_url for r in self.reqs]

    def __call__(self, req, timeout=None):
        with self._lock:
            self.reqs.append(req)
            self.timeouts.append(timeout)
        station = parse_qs(urlsplit(req.full_url).query)["StationId"][0]
        a = self.answer(station) if callable(self.answer) else self.answer
        if a is None:
            a = hydapi(station)
        if isinstance(a, BaseException):
            raise a
        return io.BytesIO(a if isinstance(a, bytes) else json.dumps(a).encode("utf-8"))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class RiverCase(unittest.TestCase):
    def setUp(self):
        river.clear()
        self.clock = Clock()
        for name, value in (("_monotonic", self.clock),
                            ("_utcnow", lambda: datetime(2026, 11, 24, 17, 31, 40, tzinfo=timezone.utc)),
                            ("_key", lambda: KEY)):
            p = mock.patch.object(river, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(river.clear)
        self.nve = FakeNve()

    def http_error(self, code, msg, headers=None):
        e = urllib.error.HTTPError("https://hydapi.nve.no/x", code, msg, headers or {}, io.BytesIO(b""))
        self.addCleanup(e.close)
        return e

    def look(self, station=STATION, opener=None):
        return river.lookup(station, opener=opener or self.nve)


class ShapeTests(RiverCase):
    def test_success_shape(self):
        code, d = self.look()
        self.assertEqual(code, 200)
        self.assertEqual(d, {"ok": True, "retrieved": "2026-11-24T17:31:40Z", "source": "NVE HydAPI",
                             "credit": "Kilde: NVE (HydAPI)", "station": STATION, "time": "2026-11-24T17:00:00Z",
                             "flow": 45.2, "unit": "m3/s"})
        json.dumps(d)

    def test_one_request_with_the_fixed_parameters_key_and_timeout(self):
        self.look()
        self.assertEqual(len(self.nve.reqs), 1)
        req = self.nve.reqs[0]
        parts = urlsplit(req.full_url)
        self.assertEqual(f"{parts.scheme}://{parts.netloc}{parts.path}", "https://hydapi.nve.no/api/v1/Observations")
        self.assertEqual(parse_qs(parts.query), {"StationId": [STATION], "Parameter": ["1001"], "ResolutionTime": ["0"]})
        self.assertEqual(req.get_header("X-api-key"), KEY)
        self.assertNotIn(KEY, req.full_url)
        self.assertEqual(self.nve.timeouts, [10])

    def test_the_value_and_time_are_passed_on_as_nve_gives_them(self):
        obs = [{"time": "2026-11-24T18:00:00+01:00", "value": 1.794119, "correction": 0, "quality": 1}]
        code, d = self.look(opener=FakeNve(hydapi(observations=obs)))
        self.assertEqual((d["flow"], d["time"]), (1.794119, "2026-11-24T18:00:00+01:00"))
        river.clear()
        obs = [{"time": "2026-11-24T17:00:00Z", "value": 0, "correction": 0, "quality": 1}]
        self.assertEqual(self.look(opener=FakeNve(hydapi(observations=obs)))[1]["flow"], 0)

    def test_an_old_observation_is_passed_on_without_a_judgement(self):
        obs = [{"time": "2023-06-22T22:00:00Z", "value": 3.0, "correction": 0, "quality": 2}]
        code, d = self.look(opener=FakeNve(hydapi(observations=obs)))
        self.assertEqual((code, d["time"], d["flow"]), (200, "2023-06-22T22:00:00Z", 3.0))
        self.assertEqual(set(d), {"ok", "retrieved", "source", "credit", "station", "time", "flow", "unit"})

    def test_the_latest_of_several_observations_is_used(self):
        obs = [{"time": "2026-11-24T16:00:00Z", "value": 1.0}, {"time": "2026-11-24T17:00:00Z", "value": 2.0},
               {"time": "2026-11-24T15:00:00Z", "value": 3.0}]
        self.assertEqual(self.look(opener=FakeNve(hydapi(observations=obs)))[1]["flow"], 2.0)

    def test_no_value_gives_null_flow_and_null_time(self):
        for ans in (hydapi(observations=[]),
                    hydapi(observations=[{"time": "2026-11-24T17:00:00Z", "value": None, "correction": 0, "quality": 0}]),
                    {"apiVersion": "1.0", "itemCount": 0, "data": []}):
            river.clear()
            code, d = self.look(opener=FakeNve(ans))
            self.assertEqual(code, 200, ans)
            self.assertEqual((d["ok"], d["flow"], d["time"], d["station"], d["unit"]), (True, None, None, STATION, "m3/s"))

    def test_unit_written_without_the_superscript_is_accepted(self):
        self.assertEqual(self.look(opener=FakeNve(hydapi(unit="m3/s")))[0], 200)


class RefusalTests(RiverCase):
    def test_every_refusal_is_400_without_a_call_to_nve(self):
        bad = ["", "2.145", "2.145.0.0", "2..0", ".2.0", "a.b.c", "2.145.0 ", " 2.145.0", "2.145.0\n", "2,145,0",
               "2.145.0,2.11.0", "2.145.0/../x", "2.145.0&Parameter=1000", "2.145.0;x", "%32.145.0",
               "２.145.0", "٢.145.0", "1.1.1", "999.999.999", "2.101.0", "0.0.0", "-2.145.0", "2.145.-0",
               "2.145.0" * 10, "9" * 40, None, 2.145, 214500, True, ["2.145.0"], {"id": "2.145.0"}, b"2.145.0"]
        for s in bad:
            self.assertEqual(self.look(s), BAD, s)
        self.assertEqual(self.nve.calls, [])

    def test_only_stations_in_the_bundled_list_can_be_asked_for(self):
        self.assertGreater(len(IDS), 50)
        self.assertIn(STATION, IDS)
        self.assertEqual(self.look("2.101.0"), BAD)  # Mjosa at Hamar: a real station, not in the list
        self.assertEqual(self.nve.calls, [])
        for sid in IDS[:5]:
            self.assertEqual(self.look(sid)[0], 200, sid)

    def test_the_list_is_read_once(self):
        river.clear()
        with mock.patch.object(Path, "read_text", autospec=True, side_effect=Path.read_text) as rd:
            for sid in IDS[:4]:
                self.look(sid)
            self.look("9.9.9")
        self.assertEqual([c.args[0].name for c in rd.call_args_list].count("river_stations.json"), 1)

    def test_a_missing_or_broken_list_gives_502_and_no_call(self):
        with tempfile.TemporaryDirectory() as t:
            for content in (None, "not json", "{}", '{"rows": []}', '{"rows": [["x"]]}'):
                river.clear()
                f = Path(t) / "river_stations.json"
                f.unlink(missing_ok=True)
                if content is not None:
                    f.write_text(content, encoding="utf-8")
                with mock.patch.object(river, "STATIONS_FILE", f):
                    self.assertEqual(self.look(), UNAVAILABLE, content)
        self.assertEqual(self.nve.calls, [])

    def test_query_strings(self):
        for q in ("", "id", "id=", "ID=2.145.0", "station=2.145.0", "id=2.145.0&id=2.11.0", "id=2.145.0&id=2.145.0",
                  "id=2.145.0&x=1", "x=1&id=2.145.0", "id=2.145.0;x=1", "id=%32.145.0%0a", "id=2.145.0%20",
                  "id=2.145.0%00", "id=%EF%BC%92.145.0", "&&", "=", "id=2.145", "id=2.101.0", "id[]=2.145.0", "id=%ff"):
            self.assertEqual(river.lookup_query(q), BAD, q)
        self.assertEqual(self.nve.calls, [])

    def test_a_good_query_is_asked_for(self):
        for q in ("id=2.145.0", "id=%32.145.0", "id=2.145.0&"):
            with mock.patch.object(river, "lookup", return_value=(200, {"ok": True})) as m:
                self.assertEqual(river.lookup_query(q), (200, {"ok": True}), q)
                m.assert_called_once_with("2.145.0")


class NoKeyTests(RiverCase):
    def test_no_key_gives_503_and_no_call(self):
        for none in (None, ""):
            with mock.patch.object(river, "_key", return_value=none):
                self.assertEqual(self.look(), (503, {"ok": False, "error": "no_key"}))
        self.assertEqual(self.nve.calls, [])

    def test_the_key_is_read_from_env_at_call_time(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(config, "ROOT", Path(t)), \
                mock.patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(_REAL_KEY())
            (Path(t) / ".env").write_text("OTHER=1\nNVE_HYDAPI_KEY=abc123\n", encoding="utf-8")
            self.assertEqual(_REAL_KEY(), "abc123")
            (Path(t) / ".env").write_text("NVE_HYDAPI_KEY=   \n", encoding="utf-8")
            self.assertIsNone(_REAL_KEY())


class FailureTests(RiverCase):
    def test_failure_kinds(self):
        bad = [OSError("down"), TimeoutError("slow"), ConnectionResetError("reset"), urllib.error.URLError("no route"),
               self.http_error(401, "Unauthorized"), self.http_error(429, "Too many"), self.http_error(500, "Error"), RuntimeError("x"),
               b"", b"<html>no</html>", b"\xff\xfe", b"null", b"[]", b"12", b'"x"', b"NaN", b"{",
               {"Error": "x"}, {"data": None}, {"data": "x"}, {"data": {}},
               {"data": [hydapi()["data"][0], hydapi()["data"][0]]}, {"data": [None]}, {"data": ["x"]},
               hydapi(station="2.11.0"), hydapi(stationId=None), hydapi(parameter=1000), hydapi(parameter="1001"),
               hydapi(unit="m"), hydapi(unit=None), hydapi(observations=None), hydapi(observations={}),
               hydapi(observations=["x"]), hydapi(observations=[None]),
               hydapi(observations=[{"value": 1.0}]),
               hydapi(observations=[{"time": None, "value": 1.0}]),
               hydapi(observations=[{"time": 1700000000, "value": 1.0}]),
               hydapi(observations=[{"time": "2026-11-24", "value": 1.0}]),
               hydapi(observations=[{"time": "2026-11-24T17:00:00", "value": 1.0}]),
               hydapi(observations=[{"time": "2026-13-45T17:00:00Z", "value": 1.0}]),
               hydapi(observations=[{"time": "yesterday", "value": 1.0}]),
               hydapi(observations=[{"time": "2026-11-24T17:00:00Z", "value": "45.2"}]),
               hydapi(observations=[{"time": "2026-11-24T17:00:00Z", "value": True}]),
               hydapi(observations=[{"time": "2026-11-24T17:00:00Z", "value": [1]}]),
               hydapi(observations=[{"time": "2026-11-24T17:00:00Z", "value": float("nan")}]),
               hydapi(observations=[{"time": "2026-11-24T17:00:00Z", "value": float("inf")}]),
               b'{"data": [{"stationId": "2.145.0", "parameter": 1001, "unit": "m\\u00b3/s", "observations": '
               b'[{"time": "2026-11-24T17:00:00Z", "value": 1e999}]}]}']
        for b in bad:
            river.clear()
            self.assertEqual(self.look(opener=FakeNve(b)), UNAVAILABLE, b)

    def test_too_large_an_answer(self):
        big = b" " * (river.MAX_BYTES + 1) + json.dumps(hydapi()).encode("utf-8")
        self.assertEqual(self.look(opener=FakeNve(big)), UNAVAILABLE)

    def test_a_byte_order_mark_is_accepted(self):
        raw = b"\xef\xbb\xbf" + json.dumps(hydapi()).encode("utf-8")
        self.assertEqual(self.look(opener=FakeNve(raw))[1]["flow"], 45.2)

    def test_nothing_is_raised_whatever_the_opener_does(self):
        class Weird:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=None):
                return 12345

        class Broken:
            def __enter__(self):
                raise ValueError("enter")

            def __exit__(self, *a):
                return False

        for op in (lambda req, timeout=None: Weird(), lambda req, timeout=None: Broken(), lambda req, timeout=None: None,
                   lambda req, timeout=None: 5, lambda: None):
            river.clear()
            self.assertEqual(self.look(opener=op), UNAVAILABLE)

    def test_failures_are_not_cached(self):
        bad = FakeNve(OSError("down"))
        self.assertEqual(self.look(opener=bad)[0], 502)
        self.assertEqual(self.look(opener=bad)[0], 502)
        self.assertEqual(len(bad.calls), 2)
        self.assertEqual(self.look()[0], 200)

    def test_a_failure_does_not_replace_a_kept_answer(self):
        self.look()
        self.clock.t += 60
        self.assertEqual(self.look(opener=FakeNve(OSError("down")))[0], 200)

    def test_a_failure_after_the_cache_expired_is_a_failure_not_the_old_number(self):
        self.look()
        self.clock.t += 15 * 60
        self.assertEqual(self.look(opener=FakeNve(OSError("down"))), UNAVAILABLE)


class CacheTests(RiverCase):
    def test_second_call_makes_no_upstream_call(self):
        first = self.look()
        self.clock.t += 60
        second = self.look()
        self.assertEqual(len(self.nve.calls), 1)
        self.assertEqual(first, second)

    def test_the_cached_answer_keeps_its_own_retrieval_time(self):
        first = self.look()
        with mock.patch.object(river, "_utcnow", lambda: datetime(2026, 11, 24, 17, 40, 0, tzinfo=timezone.utc)):
            self.clock.t += 500
            self.assertEqual(self.look()[1]["retrieved"], first[1]["retrieved"])

    def test_expires_after_fifteen_minutes(self):
        self.look()
        self.clock.t += 14 * 60 + 59
        self.look()
        self.assertEqual(len(self.nve.calls), 1)
        self.clock.t += 1
        self.look()
        self.assertEqual(len(self.nve.calls), 2)

    def test_a_cached_no_value_answer_is_kept_too(self):
        n = FakeNve(hydapi(observations=[]))
        self.look(opener=n)
        self.assertEqual(self.look(opener=n)[1]["flow"], None)
        self.assertEqual(len(n.calls), 1)

    def test_a_returned_answer_cannot_change_the_cached_one(self):
        code, d = self.look()
        d["flow"] = -1
        d.clear()
        self.assertEqual(self.look()[1]["flow"], 45.2)
        self.assertEqual(self.look()[1]["station"], STATION)

    def test_each_station_has_its_own_entry(self):
        self.look(IDS[0])
        self.look(IDS[1])
        self.look(IDS[0])
        self.assertEqual(len(self.nve.calls), 2)
        self.assertEqual({d for d in (self.look(IDS[0])[1]["station"], self.look(IDS[1])[1]["station"])}, {IDS[0], IDS[1]})

    def test_at_most_200_stations_are_kept_oldest_first(self):
        self.assertEqual(river.CACHE_MAX, 200)
        with mock.patch.object(river, "CACHE_MAX", 3), mock.patch.object(river, "BRAKE_MAX", 1000):
            for sid in IDS[:5]:
                self.look(sid)
            self.assertEqual(list(river._cache), IDS[2:5])
            n = len(self.nve.calls)
            self.look(IDS[4])
            self.assertEqual(len(self.nve.calls), n)
            self.look(IDS[0])
            self.assertEqual(len(self.nve.calls), n + 1)

    def test_a_cached_answer_is_given_even_when_the_key_is_gone(self):
        self.look()
        with mock.patch.object(river, "_key", return_value=None):
            self.assertEqual(self.look()[0], 200)


class BrakeTests(RiverCase):
    def test_the_31st_fetch_in_a_minute_is_busy_without_a_call(self):
        self.assertGreaterEqual(len(IDS), 32)
        for sid in IDS[:30]:
            self.assertEqual(self.look(sid)[0], 200, sid)
            self.clock.t += 1
        self.assertEqual(len(self.nve.calls), 30)
        self.assertEqual(self.look(IDS[30]), (429, {"ok": False, "error": "busy"}))
        self.assertEqual(len(self.nve.calls), 30)

    def test_cached_answers_do_not_count(self):
        for sid in IDS[:30]:
            self.look(sid)
        for _ in range(100):
            self.assertEqual(self.look(IDS[0])[0], 200)
        self.assertEqual(len(self.nve.calls), 30)

    def test_the_brake_lets_go_after_a_minute(self):
        for sid in IDS[:30]:
            self.look(sid)
        self.assertEqual(self.look(IDS[30])[0], 429)
        self.clock.t += 60
        self.assertEqual(self.look(IDS[30])[0], 200)

    def test_failed_fetches_count_too(self):
        bad = FakeNve(OSError("down"))
        for sid in IDS[:30]:
            self.assertEqual(self.look(sid, opener=bad)[0], 502)
        self.assertEqual(self.look(IDS[30])[0], 429)
        self.assertEqual(len(self.nve.calls), 0)

    def test_refusals_and_no_key_do_not_count(self):
        with mock.patch.object(river, "_key", return_value=None):
            for _ in range(60):
                self.assertEqual(self.look()[0], 503)
        for _ in range(60):
            self.assertEqual(self.look("9.9.9")[0], 400)
        self.assertEqual(self.look()[0], 200)

    def test_busy_answers_are_not_cached(self):
        for sid in IDS[:30]:
            self.look(sid)
        self.assertEqual(self.look(IDS[30])[0], 429)
        self.clock.t += 60
        self.assertEqual(self.look(IDS[30])[0], 200)


class ThreadTests(RiverCase):
    def test_many_threads_at_once(self):
        results, errors = [], []

        def work(i):
            try:
                results.append(self.look(IDS[i % 20]))
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=work, args=(i,)) for i in range(120)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 120)
        self.assertTrue(all(code in (200, 429) for code, _ in results))
        self.assertLessEqual(len(river._fetches), river.BRAKE_MAX)
        self.assertLessEqual(len(self.nve.calls), river.BRAKE_MAX)
        self.assertLessEqual(len(river._cache), river.CACHE_MAX)


class KeyNeverShownTests(RiverCase):
    def test_the_key_is_in_no_answer_whatever_goes_wrong(self):
        leaky = [OSError(f"failed with {KEY}"), self.http_error(401, KEY, {"X-API-Key": KEY}),
                 RuntimeError(KEY), ValueError(KEY),
                 f'{{"Error": "{KEY}"}}'.encode("utf-8"), KEY.encode("utf-8"),
                 hydapi(stationName=KEY), hydapi(unit=KEY)]
        for bad in leaky:
            river.clear()
            with _NoLog() as log:
                code, d = self.look(opener=FakeNve(bad))
            self.assertNotIn(KEY, json.dumps(d), bad)
            self.assertNotIn(KEY, repr((code, d)))
            self.assertEqual(log.text, "")

    def test_the_key_is_in_no_success_answer_and_no_exception_text(self):
        river.clear()
        code, d = self.look(opener=FakeNve(hydapi(stationName=KEY)))
        self.assertEqual(code, 200)
        self.assertNotIn(KEY, json.dumps(d))

        # an exception inside the module never carries text from the request
        try:
            river._get(STATION, KEY, FakeNve(OSError(KEY)))
        except river._Unavailable as e:
            self.assertEqual(str(e), "")
            self.assertNotIn(KEY, repr(e))
            self.assertIsNone(e.__cause__)
        else:
            self.fail("expected _Unavailable")

    def test_the_key_is_not_in_the_module_state(self):
        self.look()
        self.assertNotIn(KEY, repr(list(river._cache.items())))
        self.assertNotIn(KEY, repr(list(river._fetches)))


class _NoLog:
    """Collects everything logged and printed while the block runs."""

    def __enter__(self):
        import logging
        self.buf = io.StringIO()
        self.handler = logging.StreamHandler(self.buf)
        self.handler.setLevel(logging.DEBUG)
        self.root = logging.getLogger()
        self.old = self.root.level
        self.root.addHandler(self.handler)
        self.root.setLevel(logging.DEBUG)
        self.out, self.err = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = self.printed = io.StringIO()
        return self

    def __exit__(self, *a):
        sys.stdout, sys.stderr = self.out, self.err
        self.root.removeHandler(self.handler)
        self.root.setLevel(self.old)
        return False

    @property
    def text(self):
        return self.buf.getvalue() + self.printed.getvalue()


if __name__ == "__main__":
    unittest.main()
