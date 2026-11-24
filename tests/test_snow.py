"""Snow depth for a 1 km square: hazard.snow.lookup with a fake NVE, and the endpoint on both servers. No network."""
import functools
import http.client
import http.server
import io
import json
import sys
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from hazard import app, snow  # noqa: E402

X, Y = 269500, 6786500          # a square near Folldal, as in NVE's own example answer
TODAY = date(2026, 11, 24)


def nve_answer(theme, data, start="23.11.2026 06:00:00", end="03.12.2026 06:00:00", alt=810, **extra):
    d = {"Theme": theme, "FullName": "x", "NoDataValue": 65535, "X": X, "Y": Y, "StartDate": start, "EndDate": end,
         "PrognoseStartDate": None, "Unit": "cm", "TimeResolution": 1440, "Altitude": alt, "Data": data}
    d.update(extra)
    return d


SD = [5.8, 5.7, 5.6, 5.5, 5.4, 5.3, 5.5, 12.1, 12.3, 14.2, 14.3]
NEW = [0, 0, 0, 0, 0, 0, 0.3, 7.3, 0.9, 2.9, 0.8]


class FakeNve:
    """Stands in for urlopen. answers: theme -> dict (sent as JSON), bytes (sent as is) or an exception to raise."""

    def __init__(self, sd=None, sdfsw=None):
        self.answers = {"sd": nve_answer("sd", SD) if sd is None else sd,
                        "sdfsw": nve_answer("sdfsw", NEW) if sdfsw is None else sdfsw}
        self.calls = []
        self.timeouts = []
        self.agents = []
        self._lock = threading.Lock()

    def __call__(self, req, timeout=None):
        with self._lock:
            self.calls.append(req.full_url)
            self.timeouts.append(timeout)
            self.agents.append(req.get_header("User-agent"))
        theme = req.full_url.rsplit("/", 1)[1][:-len(".json")]
        a = self.answers[theme]
        if isinstance(a, BaseException):
            raise a
        return io.BytesIO(a if isinstance(a, bytes) else json.dumps(a).encode("utf-8"))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class SnowCase(unittest.TestCase):
    def setUp(self):
        snow.clear()
        self.clock = Clock()
        p = mock.patch.object(snow, "_monotonic", self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(snow.clear)
        self.nve = FakeNve()

    def look(self, x=X, y=Y, today=TODAY, opener=None):
        return snow.lookup(x, y, today=today, opener=opener or self.nve)


class ShapeTests(SnowCase):
    def test_success_shape(self):
        code, d = self.look()
        self.assertEqual(code, 200)
        self.assertEqual(set(d), {"ok", "retrieved", "source", "credit", "licence", "cell", "today", "days"})
        self.assertIs(d["ok"], True)
        self.assertEqual((d["source"], d["credit"], d["licence"]), ("NVE seNorge", "Kilde: NVE (seNorge)", "NLOD"))
        self.assertEqual(d["cell"], {"x": X, "y": Y, "masl": 810})
        self.assertEqual(d["today"], "2026-11-24")
        self.assertRegex(d["retrieved"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(len(d["days"]), 11)
        self.assertEqual(d["days"][0], {"date": "2026-11-23", "depth_cm": 5.8, "new_cm": 0})
        self.assertEqual(d["days"][7], {"date": "2026-11-30", "depth_cm": 12.1, "new_cm": 7.3})
        self.assertEqual(d["days"][-1], {"date": "2026-12-03", "depth_cm": 14.3, "new_cm": 0.8})
        json.dumps(d)

    def test_two_requests_with_the_dates_timeout_and_agent(self):
        self.look()
        self.assertEqual(self.nve.calls, [
            f"https://gts.nve.no/api/GridTimeSeries/{X}/{Y}/2026-11-23/2026-12-03/sd.json",
            f"https://gts.nve.no/api/GridTimeSeries/{X}/{Y}/2026-11-23/2026-12-03/sdfsw.json"])
        self.assertEqual(self.nve.timeouts, [10, 10])
        self.assertTrue(all(a and a.startswith("KIUA2003") for a in self.nve.agents))

    def test_no_data_missing_and_not_numbers_become_null(self):
        sd = nve_answer("sd", [65535, 5.8, None, "x", True, 5.4, float("inf"), 5.5, 12.1, 0, 14.3])
        sdfsw = nve_answer("sdfsw", [0, 65535, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        code, d = self.look(opener=FakeNve(sd=sd, sdfsw=sdfsw))
        self.assertEqual(code, 200)
        self.assertEqual([r["depth_cm"] for r in d["days"]],
                         [None, 5.8, None, None, None, 5.4, None, 5.5, 12.1, 0, 14.3])
        self.assertEqual([r["new_cm"] for r in d["days"]][:3], [0, None, 0])

    def test_short_data_gives_missing_days_as_null(self):
        sd = nve_answer("sd", SD[:3], end="25.11.2026 06:00:00")
        sdfsw = nve_answer("sdfsw", NEW[:2], end="24.11.2026 06:00:00")
        code, d = self.look(opener=FakeNve(sd=sd, sdfsw=sdfsw))
        self.assertEqual(code, 200)
        self.assertEqual([r["new_cm"] for r in d["days"]], [0, 0, None])

    def test_byte_order_mark(self):
        raw = b"\xef\xbb\xbf" + json.dumps(nve_answer("sd", SD)).encode("utf-8")
        raw2 = b"\xef\xbb\xbf" + json.dumps(nve_answer("sdfsw", NEW)).encode("utf-8")
        code, d = self.look(opener=FakeNve(sd=raw, sdfsw=raw2))
        self.assertEqual(code, 200)
        self.assertEqual(d["days"][0]["depth_cm"], 5.8)

    def test_dates_over_a_month_and_a_year_end(self):
        sd = nve_answer("sd", [1, 2, 3, 4, 5], start="29.12.2026 06:00:00", end="02.01.2027 06:00:00")
        sdfsw = nve_answer("sdfsw", [0, 0, 0, 1, 0], start="29.12.2026 06:00:00", end="02.01.2027 06:00:00")
        code, d = self.look(today=date(2026, 12, 30), opener=FakeNve(sd=sd, sdfsw=sdfsw))
        self.assertEqual([r["date"] for r in d["days"]],
                         ["2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02"])
        sd = nve_answer("sd", [1, 2, 3, 4], start="27.02.2028 06:00:00", end="01.03.2028 06:00:00")
        code, d = self.look(today=date(2028, 2, 28), opener=FakeNve(sd=sd, sdfsw=nve_answer(
            "sdfsw", [0, 0, 0, 0], start="27.02.2028 06:00:00", end="01.03.2028 06:00:00")))
        self.assertEqual([r["date"] for r in d["days"]], ["2028-02-27", "2028-02-28", "2028-02-29", "2028-03-01"])

    def test_the_request_window_follows_today_over_a_month_end(self):
        self.look(today=date(2026, 11, 30))
        self.assertIn("/2026-11-29/2026-12-09/sd.json", self.nve.calls[0])

    def test_themes_with_different_dates_are_joined_by_date(self):
        sdfsw = nve_answer("sdfsw", [9, 8, 7], start="25.11.2026 06:00:00", end="27.11.2026 06:00:00")
        code, d = self.look(opener=FakeNve(sdfsw=sdfsw))
        by = {r["date"]: r for r in d["days"]}
        self.assertEqual(len(d["days"]), 11)
        self.assertIsNone(by["2026-11-24"]["new_cm"])
        self.assertEqual([by[k]["new_cm"] for k in ("2026-11-25", "2026-11-26", "2026-11-27")], [9, 8, 7])
        self.assertIsNone(by["2026-11-28"]["new_cm"])
        self.assertEqual(by["2026-11-25"]["depth_cm"], 5.6)

    def test_altitude_missing_is_null(self):
        sd = nve_answer("sd", SD)
        del sd["Altitude"]
        code, d = self.look(opener=FakeNve(sd=sd))
        self.assertEqual(code, 200)
        self.assertIsNone(d["cell"]["masl"])


class FailureTests(SnowCase):
    UNAVAILABLE = (502, {"ok": False, "error": "source_unavailable"})

    def test_sdfsw_failing_alone_leaves_new_cm_null(self):
        for bad in (OSError("down"), b"<html>no</html>", {"Error": "x"}, nve_answer("sdfsw", NEW, TimeResolution=60)):
            snow.clear()
            code, d = self.look(opener=FakeNve(sdfsw=bad))
            self.assertEqual(code, 200)
            self.assertEqual(len(d["days"]), 11)
            self.assertTrue(all(r["new_cm"] is None for r in d["days"]))
            self.assertEqual(d["days"][0]["depth_cm"], 5.8)

    def test_sd_failing_fails_the_lookup(self):
        for bad in (OSError("down"), TimeoutError("slow"), b"<html>no</html>", b"", b"\xff\xfe", b"[]", b"null",
                    {"Error": "Tema sd does not exist."},
                    nve_answer("sd", "nope"), nve_answer("sd", []), nve_answer("sd", SD, StartDate="2026-11-23"),
                    nve_answer("sd", SD, StartDate=None), nve_answer("sd", SD, TimeResolution=60),
                    nve_answer("sd", SD, Unit="mm"), nve_answer("sd", SD, end="04.12.2026 06:00:00"),
                    nve_answer("sdfsw", SD)):
            snow.clear()
            self.assertEqual(self.look(opener=FakeNve(sd=bad)), self.UNAVAILABLE, bad)

    def test_nothing_is_raised_whatever_the_opener_does(self):
        def boom(req, timeout=None):
            raise RuntimeError("x")
        self.assertEqual(self.look(opener=boom), self.UNAVAILABLE)

        class Weird:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=None):
                return 12345
        self.assertEqual(self.look(opener=lambda req, timeout=None: Weird()), self.UNAVAILABLE)

    def test_failures_are_not_cached(self):
        bad = FakeNve(sd=OSError("down"))
        self.assertEqual(self.look(opener=bad)[0], 502)
        self.assertEqual(self.look(opener=bad)[0], 502)
        self.assertEqual(len(bad.calls), 2)
        self.assertEqual(self.look()[0], 200)

    def test_an_answer_without_new_snow_because_sdfsw_failed_is_not_kept(self):
        half = FakeNve(sdfsw=OSError("down"))
        self.look(opener=half)
        code, d = self.look()
        self.assertEqual(d["days"][7]["new_cm"], 7.3)


class RefusalTests(SnowCase):
    def test_every_refusal_is_400_without_a_call_to_nve(self):
        bad = [(X + 1, Y), (X, Y + 1), (1000, Y), (X, 1000), (270000, Y), (X, 6787000), ("269500", Y), (X, "6786500"),
               (269500.0, Y), (X, 6786500.0), (None, Y), (X, None), (True, Y), (-500, Y), (X, -500), (-1500, 6786500),
               (snow.X_MIN - 500, Y), (snow.X_MAX + 500, Y), (X, snow.Y_MIN - 500), (X, snow.Y_MAX + 500),
               (0, 0), (500, 500), (10 ** 12 + 500, Y), (X, 10 ** 12 + 500), ([X], Y), ({"x": 1}, Y)]
        for x, y in bad:
            self.assertEqual(self.look(x, y), (400, {"ok": False, "error": "bad_square"}), (x, y))
        self.assertEqual(self.nve.calls, [])

    def test_the_box_edges(self):
        self.assertTrue(snow.valid_square(snow.X_MIN + 500, snow.Y_MIN + 500))
        self.assertTrue(snow.valid_square(snow.X_MAX - 500, snow.Y_MAX - 500))
        self.assertFalse(snow.valid_square(snow.X_MIN - 500, snow.Y_MIN + 500))
        self.assertFalse(snow.valid_square(snow.X_MAX + 500, snow.Y_MAX - 500))

    def test_box_contains_innlandet_with_a_margin(self):
        feats = json.loads((ROOT / "app" / "data" / "municipalities.geojson").read_text("utf-8"))["features"]
        lon = [c[0] for f in feats for poly in f["geometry"]["coordinates"] for ring in poly for c in ring]
        lat = [c[1] for f in feats for poly in f["geometry"]["coordinates"] for ring in poly for c in ring]
        # the box was made from these extremes: west 7.34 E, east 12.87 E, south 59.84 N, north 62.70 N
        self.assertAlmostEqual(min(lon), 7.34, 1)
        self.assertAlmostEqual(max(lat), 62.70, 1)
        self.assertTrue(snow.valid_square(262500, 6649500))  # near Oslo, outside Innlandet but inside the box
        self.assertTrue(snow.valid_square(X, Y))

    def test_query_strings(self):
        for q in ("", "x=269500", "y=6786500", "x=a&y=b", "x=269500&y=", "x=269500.0&y=6786500", "x=-269500&y=6786500",
                  "x=269500&x=269500&y=6786500", "x=%EF%BC%92%EF%BC%96&y=6786500", "x=269500&y=6786500%20",
                  "x=1e5&y=6786500", "x=2695000000000&y=6786500", "x=269501&y=6786500"):
            self.assertEqual(snow.lookup_query(q), (400, {"ok": False, "error": "bad_square"}), q)
        self.assertEqual(self.nve.calls, [])
        with mock.patch.object(snow, "lookup", return_value=(200, {"ok": True})) as m:
            self.assertEqual(snow.lookup_query("y=6786500&x=269500&z=1"), (200, {"ok": True}))
            m.assert_called_once_with(269500, 6786500)


class CacheTests(SnowCase):
    def test_second_call_makes_no_upstream_call(self):
        first = self.look()
        n = len(self.nve.calls)
        self.clock.t += 30
        second = self.look()
        self.assertEqual(len(self.nve.calls), n)
        self.assertEqual(first, second)

    def test_a_returned_answer_cannot_change_the_cached_one(self):
        code, d = self.look()
        d["days"].clear()
        d["cell"]["x"] = 0
        self.assertEqual(len(self.look()[1]["days"]), 11)
        self.assertEqual(self.look()[1]["cell"]["x"], X)

    def test_expires_after_sixty_minutes(self):
        self.look()
        self.clock.t += 59 * 60 + 59
        self.look()
        self.assertEqual(len(self.nve.calls), 2)
        self.clock.t += 1
        self.look()
        self.assertEqual(len(self.nve.calls), 4)

    def test_not_served_across_a_change_of_today(self):
        self.look(today=date(2026, 11, 24))
        code, d = self.look(today=date(2026, 11, 25))
        self.assertEqual(len(self.nve.calls), 4)
        self.assertEqual(d["today"], "2026-11-25")
        self.assertIn("/2026-11-24/2026-12-04/sd.json", self.nve.calls[2])

    def test_other_squares_do_not_share_an_entry(self):
        self.look()
        self.look(X + 1000, Y)
        self.assertEqual(len(self.nve.calls), 4)

    def test_size_limit_drops_the_oldest(self):
        # 300 squares fit; the brake allows 30 a minute, so move the clock on between batches
        squares = [(snow.X_MIN + 500 + 1000 * (i % 100), snow.Y_MIN + 500 + 1000 * (i // 100)) for i in range(snow.CACHE_MAX + 1)]
        for i, (x, y) in enumerate(squares):
            if i % 30 == 0:
                self.clock.t += 61
            self.assertEqual(self.look(x, y)[0], 200)
        self.assertEqual(len(snow._cache), snow.CACHE_MAX)
        self.assertNotIn(squares[0], snow._cache)
        self.assertIn(squares[1], snow._cache)
        self.assertIn(squares[-1], snow._cache)
        before = len(self.nve.calls)
        self.look(*squares[-1])
        self.assertEqual(len(self.nve.calls), before)
        self.clock.t += 61
        self.look(*squares[0])
        self.assertEqual(len(self.nve.calls), before + 2)


class BrakeTests(SnowCase):
    def squares(self, n):
        return [(snow.X_MIN + 500 + 1000 * i, Y) for i in range(n)]

    def test_the_31st_new_square_in_a_minute_gets_429_and_a_cached_one_still_answers(self):
        sq = self.squares(32)
        for x, y in sq[:30]:
            self.assertEqual(self.look(x, y)[0], 200)
            self.clock.t += 1
        n = len(self.nve.calls)
        self.assertEqual(n, 60)
        self.assertEqual(self.look(*sq[30]), (429, {"ok": False, "error": "busy"}))
        self.assertEqual(self.look(*sq[0])[0], 200)       # cached: not counted, not refused
        self.assertEqual(len(self.nve.calls), n)
        self.assertEqual(self.look(*sq[31])[0], 429)
        self.assertEqual(len(self.nve.calls), n)

    def test_it_lets_go_when_the_minute_has_passed(self):
        sq = self.squares(32)
        for x, y in sq[:30]:
            self.look(x, y)
        self.assertEqual(self.look(*sq[30])[0], 429)
        self.clock.t += 60
        self.assertEqual(self.look(*sq[30])[0], 200)

    def test_a_refused_square_is_not_counted(self):
        for i in range(100):
            self.look(X + 1, Y)
        self.assertEqual(self.nve.calls, [])
        for x, y in self.squares(30):
            self.assertEqual(self.look(x, y)[0], 200)

    def test_failed_fetches_count_because_they_reached_nve(self):
        bad = FakeNve(sd=OSError("down"))
        for x, y in self.squares(30):
            self.assertEqual(self.look(x, y, opener=bad)[0], 502)
        self.assertEqual(self.look(X, Y, opener=bad)[0], 429)


class ThreadTests(SnowCase):
    def test_many_threads_over_few_squares(self):
        results, errors = [], []
        squares = [(snow.X_MIN + 500 + 1000 * i, Y) for i in range(5)]

        def work(i):
            try:
                results.append(self.look(*squares[i % 5]))
            except Exception as e:  # pragma: no cover
                errors.append(e)
        threads = [threading.Thread(target=work, args=(i,)) for i in range(60)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 60)
        self.assertTrue(all(c == 200 and len(d["days"]) == 11 for c, d in results))
        self.assertLessEqual(len(snow._cache), 5)
        self.assertLessEqual(len(snow._fetches), snow.BRAKE_MAX)


# ---------- the two servers ----------

FAKE = {"ok": True, "retrieved": "2026-11-24T12:00:00Z", "source": "NVE seNorge", "credit": "Kilde: NVE (seNorge)",
        "licence": "NLOD", "cell": {"x": X, "y": Y, "masl": 810}, "today": "2026-11-24",
        "days": [{"date": "2026-11-23", "depth_cm": 5.8, "new_cm": 0}]}


def start(handler):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def stop(srv):
    srv.shutdown()
    srv.server_close()


def get(port, path, method="GET"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        c.request(method, path)
        r = c.getresponse()
        return r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read()
    finally:
        c.close()


class EndpointMixin:
    PREFIX = ""
    STATIC = ""
    server = None

    def endpoint_checks(self):
        port = self.port
        calls = []

        def fake(x, y):
            calls.append((x, y))
            return 200, FAKE
        with mock.patch.object(snow, "lookup", fake):
            status, headers, body = get(port, f"{self.PREFIX}/api/snow?x={X}&y={Y}")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), FAKE)
            self.assertEqual(headers["content-type"], "application/json; charset=utf-8")
            self.assertEqual(headers["cache-control"], "no-store")
            self.assertEqual(int(headers["content-length"]), len(body))
            self.assertEqual(calls, [(X, Y)])
            for q in ("", "?x=269500", "?y=6786500", "?x=a&y=b", "?x=269500&y=", "?x=1.5&y=6786500", "?x=269500&x=1&y=6786500"):
                status, headers, body = get(port, f"{self.PREFIX}/api/snow{q}")
                self.assertEqual(status, 400, q)
                self.assertEqual(json.loads(body), {"ok": False, "error": "bad_square"})
                self.assertEqual(headers["cache-control"], "no-store")
            self.assertEqual(calls, [(X, Y)])
        for code, obj in ((502, {"ok": False, "error": "source_unavailable"}), (429, {"ok": False, "error": "busy"})):
            with mock.patch.object(snow, "lookup", lambda x, y: (code, obj)):
                status, headers, body = get(port, f"{self.PREFIX}/api/snow?x={X}&y={Y}")
                self.assertEqual((status, json.loads(body)), (code, obj))

    def test_nothing_reaches_nve_from_a_bad_request(self):
        nve = FakeNve()
        snow.clear()
        with mock.patch("urllib.request.urlopen", nve):
            for q in ("?x=269501&y=6786500", "?x=1&y=2", ""):
                self.assertEqual(get(self.port, f"{self.PREFIX}/api/snow{q}")[0], 400)
        self.assertEqual(nve.calls, [])

    def test_the_real_lookup_through_the_server_with_a_fake_nve(self):
        nve = FakeNve()
        snow.clear()
        self.addCleanup(snow.clear)
        with mock.patch("urllib.request.urlopen", nve):
            status, headers, body = get(self.port, f"{self.PREFIX}/api/snow?x={X}&y={Y}")
        self.assertEqual(status, 200)
        d = json.loads(body)
        self.assertEqual(d["cell"], {"x": X, "y": Y, "masl": 810})
        self.assertEqual(len(d["days"]), 11)


class QuietAppHandler(app.AppHandler):
    def log_message(self, fmt, *args):
        pass


class AppServerTests(EndpointMixin, unittest.TestCase):
    PREFIX = ""

    @classmethod
    def setUpClass(cls):
        cls.srv, cls.port = start(functools.partial(QuietAppHandler, directory=str(app.APP_DIR)))

    @classmethod
    def tearDownClass(cls):
        stop(cls.srv)

    def test_endpoint(self):
        self.endpoint_checks()

    def test_static_files_are_still_served(self):
        status, headers, body = get(self.port, "/")
        self.assertEqual(status, 200)
        self.assertEqual(body, (app.APP_DIR / "index.html").read_bytes())
        self.assertEqual(get(self.port, "/style.css")[2], (app.APP_DIR / "style.css").read_bytes())
        self.assertEqual(get(self.port, "/data/sources.json")[0], 200)
        self.assertEqual(get(self.port, "/nothing-here.html")[0], 404)
        self.assertEqual(get(self.port, "/api/snowy")[0], 404)
        self.assertEqual(get(self.port, "/api/snow/x")[0], 404)

    def test_serve_uses_the_handler(self):
        seen = {}

        class FakeServer:
            def __init__(self, addr, handler):
                seen["addr"], seen["handler"] = addr, handler

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def serve_forever(self):
                pass
        with mock.patch.object(app.http.server, "ThreadingHTTPServer", FakeServer), mock.patch("builtins.print"):
            app.serve(port=1234)
        self.assertEqual(seen["addr"], ("127.0.0.1", 1234))
        self.assertIs(seen["handler"].func, app.AppHandler)
        self.assertEqual(seen["handler"].keywords, {"directory": str(app.APP_DIR)})


class KioskServerTests(EndpointMixin, unittest.TestCase):
    PREFIX = "/app"

    @classmethod
    def setUpClass(cls):
        import kiosk
        cls.kiosk = kiosk
        cls.srv, cls.port = start(kiosk.Handler)

    @classmethod
    def tearDownClass(cls):
        stop(cls.srv)

    def test_endpoint(self):
        self.endpoint_checks()

    def test_the_old_address_is_not_an_endpoint_here(self):
        self.assertEqual(get(self.port, f"/api/snow?x={X}&y={Y}")[0], 404)

    def test_other_routes_are_unchanged(self):
        status, headers, body = get(self.port, "/app/")
        self.assertEqual(status, 200)
        self.assertEqual(body, (app.APP_DIR / "index.html").read_bytes())
        self.assertEqual(get(self.port, "/app/js/main.js")[0], 200)
        self.assertEqual(get(self.port, "/app/data/sources.json")[0], 200)
        self.assertEqual(get(self.port, "/app/nothing-here.html")[0], 404)
        for path in ("/app/%2e%2e/README.md", "/app/api/%2e%2e/%2e%2e/README.md", "/app/..%5cREADME.md",
                     "/app/api/snow/../../README.md"):
            self.assertEqual(get(self.port, path)[0], 404, path)

    def test_post_is_still_not_an_endpoint_and_still_local_only(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request("POST", "/app/api/snow", body=b"{}", headers={"Content-Length": "2"})
            r = c.getresponse()
            self.assertEqual(r.status, 404)
        finally:
            c.close()
        src = (ROOT / "scripts" / "kiosk.py").read_text("utf-8")
        self.assertIn('if self.client_address[0] not in ("127.0.0.1", "::1"):', src)


if __name__ == "__main__":
    unittest.main()
