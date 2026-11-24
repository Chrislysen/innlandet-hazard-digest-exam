"""Avalanche warning for a 1 km square: hazard.avalanche.lookup with a fake NVE. No network."""
import io
import json
import math
import sys
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import avalanche, snow  # noqa: E402

X, Y = 168500, 6819500          # the square of Bygdin
TODAY = date(2026, 11, 24)

FIXTURE = json.loads((ROOT / "tests" / "js" / "fixtures" / "utm33_points.json").read_text("utf-8"))


def warning(day, level="0", name=None, main="Ikke vurdert", region=(3028, "Jotunheimen", 10, "A"), **extra):
    """One entry as NVE's Warning/Coordinate gives it (the fields this module reads, and some it does not)."""
    rid, rname, tid, tname = region
    w = {"CountyList": [{"Id": "34", "Name": "Innlandet"}], "MunicipalityList": [{"Id": "3434", "Name": "Lom"}],
         "PreviousWarningRegId": None, "DangerLevelName": name, "UtmZone": 0, "UtmEast": 0, "UtmNorth": 0,
         "Author": None, "AvalancheProblems": None, "AvalancheAdvices": None, "IsTendency": False, "RegId": 0,
         "RegionId": rid, "RegionName": rname, "RegionTypeId": tid, "RegionTypeName": tname, "DangerLevel": level,
         "ValidFrom": f"{day}T00:00:00", "ValidTo": f"{day}T23:59:59", "NextWarningTime": f"{day}T17:00:00",
         "PublishTime": f"{day}T00:00:00", "DangerIncreaseTime": None, "DangerDecreaseTime": None,
         "MainText": main, "LangKey": 1}
    w.update(extra)
    return w


NOT_ASSESSED = [warning("2026-11-24"), warning("2026-11-25"), warning("2026-11-26")]   # as seen on 2026-11-24
MIXED = [warning("2026-11-24", "3", "3 Betydelig", "Krevende forhold. Ferdsel i bratt terreng krever erfaring og kunnskap."),
         warning("2026-11-25", "2", "2 Moderat", "  Heller gunstige forhold.\n"),
         warning("2026-11-26")]


class FakeNve:
    """Stands in for urlopen. answer: a list/dict/None (sent as JSON), bytes (sent as is) or an exception to raise."""

    def __init__(self, answer=None):
        self.answer = NOT_ASSESSED if answer is None else answer
        self.calls = []
        self.timeouts = []
        self.agents = []
        self.accepts = []
        self._lock = threading.Lock()

    def __call__(self, req, timeout=None):
        with self._lock:
            self.calls.append(req.full_url)
            self.timeouts.append(timeout)
            self.agents.append(req.get_header("User-agent"))
            self.accepts.append(req.get_header("Accept"))
        a = self.answer
        if isinstance(a, BaseException):
            raise a
        return io.BytesIO(a if isinstance(a, bytes) else json.dumps(a).encode("utf-8"))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        avalanche.clear()
        self.clock = Clock()
        p = mock.patch.object(avalanche, "_monotonic", self.clock)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(avalanche.clear)
        self.nve = FakeNve()

    def look(self, x=X, y=Y, today=TODAY, opener=None):
        return avalanche.lookup(x, y, today=today, opener=opener or self.nve)


class ConversionTests(unittest.TestCase):
    def test_the_60_station_positions(self):
        self.assertEqual(FIXTURE["columns"], ["id", "lat", "lon", "x", "y"])
        self.assertEqual(len(FIXTURE["rows"]), 60)
        worst, worst_id = 0.0, ""
        for sid, lat, lon, x, y in FIXTURE["rows"]:
            la, lo = avalanche.utm33_to_latlon(x, y)
            # metres from degrees: 1 degree of latitude is about 111.2 km here, of longitude 111.3 km times cos(latitude)
            dn = abs(la - lat) * 111_200
            de = abs(lo - lon) * 111_320 * math.cos(math.radians(lat))
            d = max(dn, de)
            if d > worst:
                worst, worst_id = d, sid
            # the source gives degrees to five decimals (about 1 m) and metres as whole numbers: 3 m is the honest limit
            self.assertLessEqual(d, 3, f"{sid}: off by {dn:.2f} m north, {de:.2f} m east")
        print(f"largest conversion difference to NVE's station positions: {worst:.2f} m ({worst_id})")

    def test_known_points(self):
        # the central meridian is 15 E, at x = 500000
        la, lo = avalanche.utm33_to_latlon(500000, 6654072.82 * 0.9996)
        self.assertAlmostEqual(lo, 15.0, 9)
        self.assertAlmostEqual(la, 60.0, 5)
        la, lo = avalanche.utm33_to_latlon(500000, 0)
        self.assertAlmostEqual(la, 0.0, 9)
        self.assertAlmostEqual(lo, 15.0, 9)
        # Oslo, as in snow.py: 59.9139 N 10.7522 E is about 262560 E 6649444 N
        la, lo = avalanche.utm33_to_latlon(262560, 6649444)
        self.assertAlmostEqual(la, 59.9139, 3)
        self.assertAlmostEqual(lo, 10.7522, 3)

    def test_the_square_of_bygdin(self):
        la, lo = avalanche.utm33_to_latlon(168500, 6819500)
        self.assertAlmostEqual(la, 61.37, 1)
        self.assertAlmostEqual(lo, 8.80, 1)


class ShapeTests(Base):
    def test_success_shape_with_a_level(self):
        code, d = self.look(opener=FakeNve(MIXED))
        self.assertEqual(code, 200)
        self.assertEqual(set(d), {"ok", "retrieved", "source", "credit", "today", "region", "days"})
        self.assertIs(d["ok"], True)
        self.assertEqual(d["source"], "NVE Varsom snøskredvarsel")
        self.assertEqual(d["credit"], "Varsler fra Snøskredvarslingen i Norge og www.varsom.no")
        self.assertEqual(d["today"], "2026-11-24")
        self.assertRegex(d["retrieved"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(d["region"], {"id": 3028, "name": "Jotunheimen", "type": "A"})
        self.assertEqual(d["days"], [
            {"date": "2026-11-24", "level": 3, "name": "3 Betydelig",
             "main": "Krevende forhold. Ferdsel i bratt terreng krever erfaring og kunnskap."},
            {"date": "2026-11-25", "level": 2, "name": "2 Moderat", "main": "Heller gunstige forhold."},   # trimmed only
            {"date": "2026-11-26", "level": 0, "name": None, "main": "Ikke vurdert"}])
        json.dumps(d)

    def test_not_assessed_is_level_0_as_nve_gives_it(self):
        code, d = self.look()
        self.assertEqual(code, 200)
        self.assertEqual(d["region"], {"id": 3028, "name": "Jotunheimen", "type": "A"})
        self.assertEqual(d["days"], [{"date": f"2026-11-{n}", "level": 0, "name": None, "main": "Ikke vurdert"}
                                     for n in (24, 25, 26)])

    def test_a_b_region(self):
        hedmark = (3043, "Hedmark", 20, "B")
        code, d = self.look(opener=FakeNve([warning(f"2026-11-{n}", region=hedmark) for n in (24, 25, 26)]))
        self.assertEqual(d["region"], {"id": 3043, "name": "Hedmark", "type": "B"})

    def test_region_type_from_the_id_when_the_name_is_missing_or_odd(self):
        for tname in (None, "", "C", 5):
            avalanche.clear()
            code, d = self.look(opener=FakeNve([warning("2026-11-24", region=(3028, "Jotunheimen", 10, tname))]))
            self.assertEqual(d["region"]["type"], "A", tname)
        avalanche.clear()
        code, d = self.look(opener=FakeNve([warning("2026-11-24", region=(3043, "Hedmark", 20, None))]))
        self.assertEqual(d["region"]["type"], "B")
        avalanche.clear()
        code, d = self.look(opener=FakeNve([warning("2026-11-24", region=(3043, "Hedmark", 99, None))]))
        self.assertEqual(code, 200)
        self.assertIsNone(d["region"]["type"])

    def test_a_point_in_no_region(self):
        for answer in (b"null", b"[]", b"\xef\xbb\xbfnull"):
            avalanche.clear()
            code, d = self.look(opener=FakeNve(answer))
            self.assertEqual(code, 200, answer)
            self.assertIsNone(d["region"])
            self.assertEqual(d["days"], [])
            self.assertIs(d["ok"], True)
            self.assertEqual(d["today"], "2026-11-24")

    def test_levels_as_numbers_and_all_six(self):
        rows = [warning("2026-11-24", lv) for lv in ("0", "1", "2", "3", "4", "5")]
        for i, w in enumerate(rows):
            w["ValidFrom"] = f"2026-11-{24 + i}T00:00:00"
        rows.append(warning("2026-11-30", 4))   # a whole number is taken too
        code, d = self.look(opener=FakeNve(rows))
        self.assertEqual([r["level"] for r in d["days"]], [0, 1, 2, 3, 4, 5, 4])

    def test_days_are_sorted_and_a_date_given_twice_keeps_its_first_row(self):
        rows = [warning("2026-11-26", "2"), warning("2026-11-24", "3"), warning("2026-11-24", "5"), warning("2026-11-25", "1")]
        code, d = self.look(opener=FakeNve(rows))
        self.assertEqual([(r["date"], r["level"]) for r in d["days"]],
                         [("2026-11-24", 3), ("2026-11-25", 1), ("2026-11-26", 2)])

    def test_missing_or_empty_texts_are_null(self):
        w = warning("2026-11-24", "2", None, None)
        code, d = self.look(opener=FakeNve([w]))
        self.assertEqual(d["days"][0], {"date": "2026-11-24", "level": 2, "name": None, "main": None})
        code, d = self.look(opener=FakeNve([warning("2026-11-24", "2", "  ", "\n")]))
        self.assertEqual(d["days"][0], {"date": "2026-11-24", "level": 2, "name": None, "main": None})

    def test_the_request(self):
        self.look()
        la, lo = avalanche.utm33_to_latlon(X, Y)
        self.assertEqual(self.nve.calls, [
            f"https://api01.nve.no/hydrology/forecast/avalanche/v6.3.2/api/Warning/Coordinate/"
            f"{la:.5f}/{lo:.5f}/1/2026-11-24/2026-11-26"])
        self.assertEqual(self.nve.timeouts, [10])
        self.assertEqual(self.nve.accepts, ["application/json"])
        self.assertTrue(self.nve.agents[0] and self.nve.agents[0].startswith("KIUA2003"))
        # latitude first (NVE calls it x), then longitude
        self.assertTrue(61 < la < 62 and 8 < lo < 9)

    def test_the_window_follows_today_over_month_and_year_ends(self):
        self.look(today=date(2026, 11, 30))
        self.assertTrue(self.nve.calls[0].endswith("/1/2026-11-30/2026-12-02"))
        self.look(x=X + 1000, today=date(2026, 12, 31))
        self.assertTrue(self.nve.calls[1].endswith("/1/2026-12-31/2027-01-02"))
        self.look(x=X + 2000, today=date(2028, 2, 28))
        self.assertTrue(self.nve.calls[2].endswith("/1/2028-02-28/2028-03-01"))

    def test_byte_order_mark(self):
        raw = b"\xef\xbb\xbf" + json.dumps(MIXED).encode("utf-8")
        code, d = self.look(opener=FakeNve(raw))
        self.assertEqual(d["days"][0]["level"], 3)


class FailureTests(Base):
    UNAVAILABLE = (502, {"ok": False, "error": "source_unavailable"})

    def test_every_failure_kind_is_502(self):
        good = warning("2026-11-24", "2", "2 Moderat", "x")
        bad = [OSError("down"), TimeoutError("slow"), b"<html>404</html>", b"", b"\xff\xfe", b"[", b"{}", b"3", b'"x"', b"true",
               {"Error": "x"}, [1], ["x"], [None], [[]], [good, 5],
               [warning("2026-11-24", "6")], [warning("2026-11-24", "-1")], [warning("2026-11-24", "x")],
               [warning("2026-11-24", "")], [warning("2026-11-24", None)], [warning("2026-11-24", True)],
               [warning("2026-11-24", 6)], [warning("2026-11-24", 2.0)], [warning("2026-11-24", "2.5")], [warning("2026-11-24", "٣")],
               [warning("2026-11-24", ["2"])],
               [warning("2026-11-24", ValidFrom=None)], [warning("2026-11-24", ValidFrom="24.11.2026")],
               [warning("2026-11-24", ValidFrom="2026-02-30T00:00:00")], [warning("2026-11-24", ValidFrom=20261124)],
               [warning("2026-11-24", ValidFrom="")],
               [warning("2026-11-24", region=(None, "J", 10, "A"))], [warning("2026-11-24", region=("3028", "J", 10, "A"))],
               [warning("2026-11-24", region=(True, "J", 10, "A"))], [warning("2026-11-24", region=(3028, None, 10, "A"))],
               [warning("2026-11-24", region=(3028, "  ", 10, "A"))], [warning("2026-11-24", region=(3028, 5, 10, "A"))],
               [good, warning("2026-11-25", region=(3043, "Hedmark", 20, "B"))],
               [warning("2026-11-24", MainText=5)], [warning("2026-11-24", MainText=["x"])],
               [warning("2026-11-24", DangerLevelName=3)], [warning("2026-11-24", MainText="x" * 6000)]]
        for b in bad:
            avalanche.clear()
            self.assertEqual(self.look(opener=FakeNve(b)), self.UNAVAILABLE, b if not isinstance(b, bytes) else b[:40])

    def test_too_large_an_answer(self):
        big = b"[" + b" " * (avalanche.MAX_BYTES + 10) + b"]"
        self.assertEqual(self.look(opener=FakeNve(big)), self.UNAVAILABLE)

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
        self.assertEqual(self.look(opener=lambda req, timeout=None: None), self.UNAVAILABLE)

    def test_failures_are_not_cached(self):
        bad = FakeNve(OSError("down"))
        self.assertEqual(self.look(opener=bad)[0], 502)
        self.assertEqual(self.look(opener=bad)[0], 502)
        self.assertEqual(len(bad.calls), 2)
        self.assertEqual(self.look()[0], 200)


class RefusalTests(Base):
    def test_every_refusal_is_400_without_a_call_to_nve(self):
        bad = [(X + 1, Y), (X, Y + 1), (1000, Y), (X, 1000), (270000, Y), (X, 6787000), ("168500", Y), (X, "6819500"),
               (168500.0, Y), (X, 6819500.0), (None, Y), (X, None), (True, Y), (-500, Y), (X, -500),
               (snow.X_MIN - 500, Y), (snow.X_MAX + 500, Y), (X, snow.Y_MIN - 500), (X, snow.Y_MAX + 500),
               (0, 0), (500, 500), (10 ** 12 + 500, Y), (X, 10 ** 12 + 500), ([X], Y), ({"x": 1}, Y)]
        for x, y in bad:
            self.assertEqual(self.look(x, y), (400, {"ok": False, "error": "bad_square"}), (x, y))
        self.assertEqual(self.nve.calls, [])

    def test_it_uses_the_same_box_as_snow(self):
        for x, y in ((snow.X_MIN + 500, snow.Y_MIN + 500), (snow.X_MAX - 500, snow.Y_MAX - 500), (X, Y)):
            self.assertEqual(self.look(x, y)[0], 200)
        self.assertEqual(self.look(snow.X_MAX + 500, Y)[0], 400)

    def test_query_strings(self):
        for q in ("", "x=168500", "y=6819500", "x=a&y=b", "x=168500&y=", "x=168500.0&y=6819500", "x=-168500&y=6819500",
                  "x=168500&x=168500&y=6819500", "x=%EF%BC%92%EF%BC%96&y=6819500", "x=168500&y=6819500%20",
                  "x=1e5&y=6819500", "x=1685000000000&y=6819500", "x=168501&y=6819500"):
            self.assertEqual(avalanche.lookup_query(q), (400, {"ok": False, "error": "bad_square"}), q)
        self.assertEqual(self.nve.calls, [])
        with mock.patch.object(avalanche, "lookup", return_value=(200, {"ok": True})) as m:
            self.assertEqual(avalanche.lookup_query("y=6819500&x=168500&z=1"), (200, {"ok": True}))
            m.assert_called_once_with(168500, 6819500)


class CacheTests(Base):
    def test_second_call_makes_no_upstream_call(self):
        first = self.look()
        self.clock.t += 30
        second = self.look()
        self.assertEqual(len(self.nve.calls), 1)
        self.assertEqual(first, second)

    def test_a_returned_answer_cannot_change_the_cached_one(self):
        code, d = self.look()
        d["days"].clear()
        d["region"]["name"] = "x"
        self.assertEqual(len(self.look()[1]["days"]), 3)
        self.assertEqual(self.look()[1]["region"]["name"], "Jotunheimen")

    def test_expires_after_thirty_minutes(self):
        self.look()
        self.clock.t += 29 * 60 + 59
        self.look()
        self.assertEqual(len(self.nve.calls), 1)
        self.clock.t += 1
        self.look()
        self.assertEqual(len(self.nve.calls), 2)

    def test_not_served_across_a_change_of_today(self):
        self.look(today=date(2026, 11, 24))
        code, d = self.look(today=date(2026, 11, 25))
        self.assertEqual(len(self.nve.calls), 2)
        self.assertEqual(d["today"], "2026-11-25")
        self.assertTrue(self.nve.calls[1].endswith("/2026-11-25/2026-11-27"))

    def test_a_square_with_no_region_is_cached_too(self):
        nve = FakeNve(b"null")
        self.look(opener=nve)
        self.look(opener=nve)
        self.assertEqual(len(nve.calls), 1)

    def test_other_squares_do_not_share_an_entry(self):
        self.look()
        self.look(X + 1000, Y)
        self.assertEqual(len(self.nve.calls), 2)

    def test_size_limit_drops_the_oldest(self):
        squares = [(snow.X_MIN + 500 + 1000 * (i % 100), snow.Y_MIN + 500 + 1000 * (i // 100)) for i in range(avalanche.CACHE_MAX + 1)]
        for i, (x, y) in enumerate(squares):
            if i % 30 == 0:
                self.clock.t += 61
            self.assertEqual(self.look(x, y)[0], 200)
        self.assertEqual(len(avalanche._cache), avalanche.CACHE_MAX)
        self.assertNotIn(squares[0], avalanche._cache)
        self.assertIn(squares[1], avalanche._cache)
        self.assertIn(squares[-1], avalanche._cache)
        before = len(self.nve.calls)
        self.look(*squares[-1])
        self.assertEqual(len(self.nve.calls), before)
        self.clock.t += 61
        self.look(*squares[0])
        self.assertEqual(len(self.nve.calls), before + 1)


class BrakeTests(Base):
    def squares(self, n):
        return [(snow.X_MIN + 500 + 1000 * i, Y) for i in range(n)]

    def test_the_31st_new_square_in_a_minute_gets_429_and_a_cached_one_still_answers(self):
        sq = self.squares(32)
        for x, y in sq[:30]:
            self.assertEqual(self.look(x, y)[0], 200)
            self.clock.t += 1
        self.assertEqual(len(self.nve.calls), 30)
        self.assertEqual(self.look(*sq[30]), (429, {"ok": False, "error": "busy"}))
        self.assertEqual(self.look(*sq[0])[0], 200)       # cached: not counted, not refused
        self.assertEqual(len(self.nve.calls), 30)
        self.assertEqual(self.look(*sq[31])[0], 429)
        self.assertEqual(len(self.nve.calls), 30)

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
        bad = FakeNve(OSError("down"))
        for x, y in self.squares(30):
            self.assertEqual(self.look(x, y, opener=bad)[0], 502)
        self.assertEqual(self.look(X, Y, opener=bad)[0], 429)

    def test_the_brake_is_this_module_s_own(self):
        snow.clear()
        self.addCleanup(snow.clear)
        for x, y in self.squares(30):
            self.look(x, y)
        self.assertEqual(self.look(X, Y)[0], 429)
        self.assertEqual(len(avalanche._fetches), avalanche.BRAKE_MAX)
        self.assertEqual(len(snow._fetches), 0)


class ThreadTests(Base):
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
        self.assertTrue(all(c == 200 and len(d["days"]) == 3 for c, d in results))
        self.assertLessEqual(len(avalanche._cache), 5)
        self.assertLessEqual(len(avalanche._fetches), avalanche.BRAKE_MAX)


if __name__ == "__main__":
    unittest.main()
