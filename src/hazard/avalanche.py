"""NVE's avalanche warning (Varsom snøskredvarsel) for the 1 km square a place lies in, asked for on the page's behalf.

Why the app's own server asks: the page sends only the centre of a 1 km square (UTM zone 33), never a person's exact
position. The server turns that centre into latitude and longitude and asks NVE which warning region it lies in and what
the warning is for today and the two days after.

What is passed on: NVE's region (id, name, type A or B), and for each day NVE's danger level as a number (1 to 5, and 0
when NVE has not assessed the region that day), NVE's own name for the level, and NVE's own main text, trimmed only.
Nothing is predicted, judged or filled in here. Level 0 is passed on as 0: it means "not assessed", never "no danger".

When NVE cannot be had, or its answer is not what the documentation says, the answer says so (502 source_unavailable);
no stale or invented warning is ever returned. A point that lies in no warning region (NVE answers with an empty
answer) gives "region": null and no days. A square's successful answer is kept for 30 minutes, and never across a
change of date.

Not an open proxy: only whole numbers that are the centre of a 1 km square inside the box around Innlandet are accepted
(the same box as hazard.snow), the host, path and language are fixed, and at most 30 squares per minute are fetched from
NVE by the whole process.
"""
import json
import math
import re
import threading
import time
import urllib.request
from collections import OrderedDict, deque
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs

from . import config, snow

# Version 6.3.2 is the one NVE's documentation lists as current (created 2026-06-03). Version 6.3.0, which the
# documentation also lists, answered 404 when tried on 2026-11-24. In this call x is the latitude and y the longitude.
URL = ("https://api01.nve.no/hydrology/forecast/avalanche/v6.3.2/api/Warning/Coordinate/"
       "{lat}/{lon}/1/{start}/{end}")  # 1 = Norwegian
SOURCE = "NVE Varsom snøskredvarsel"
CREDIT = "Varsler fra Snøskredvarslingen i Norge og www.varsom.no"
TIMEOUT_S = 10
DAYS_AHEAD = 2
MAX_BYTES = 1_000_000
MAX_TEXT = 5000  # a longer text is not a main text; the answer is refused

CACHE_SECONDS = 30 * 60
CACHE_MAX = 300
BRAKE_MAX = 30
BRAKE_WINDOW_S = 60

BAD_SQUARE = (400, {"ok": False, "error": "bad_square"})
UNAVAILABLE = (502, {"ok": False, "error": "source_unavailable"})
BUSY = (429, {"ok": False, "error": "busy"})

REGION_TYPES = {10: "A", 20: "B"}  # NVE: 10 = A regions (warned daily in the season), 20 = B regions

_lock = threading.Lock()
_cache: "OrderedDict[tuple, tuple]" = OrderedDict()  # (x, y) -> (today, stored at, answer); oldest first
_fetches: deque = deque()                            # times of the squares fetched from NVE in the last minute

_monotonic = time.monotonic  # replaced in tests
_utcnow = lambda: datetime.now(timezone.utc)  # noqa: E731  (replaced in tests)


class _Unavailable(Exception):
    pass


def clear() -> None:
    """Forget the cache and the brake (for tests)."""
    with _lock:
        _cache.clear()
        _fetches.clear()


# ---------- from UTM zone 33 to latitude and longitude ----------

_A = 6378137.0
_F = 1 / 298.257222101  # GRS80
_K0 = 0.9996
_E0 = 500000.0
_LON0 = 15.0
_N = _F / (2 - _F)
_AK = _A / (1 + _N) * (1 + _N ** 2 / 4 + _N ** 4 / 64)
_BETA = (
    _N / 2 - 2 * _N ** 2 / 3 + 37 * _N ** 3 / 96 - _N ** 4 / 360,
    _N ** 2 / 48 + _N ** 3 / 15 - 437 * _N ** 4 / 1440,
    17 * _N ** 3 / 480 - 37 * _N ** 4 / 840,
    4397 * _N ** 4 / 161280,
)
_DELTA = (
    2 * _N - 2 * _N ** 2 / 3 - 2 * _N ** 3 + 116 * _N ** 4 / 45,
    7 * _N ** 2 / 3 - 8 * _N ** 3 / 5 - 227 * _N ** 4 / 45,
    56 * _N ** 3 / 15 - 136 * _N ** 4 / 35,
    4279 * _N ** 4 / 630,
)


def utm33_to_latlon(x: float, y: float) -> tuple[float, float]:
    """(latitude, longitude) in degrees for UTM zone 33 north, metres east and north (GRS80, Kruger series).

    The inverse of the conversion in app/js/snow.js. Accurate to well under a metre at the distances used here.
    """
    xi = y / (_K0 * _AK)
    eta = (x - _E0) / (_K0 * _AK)
    xi2, eta2 = xi, eta
    for j in range(1, 5):
        xi2 -= _BETA[j - 1] * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        eta2 -= _BETA[j - 1] * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    chi = math.asin(math.sin(xi2) / math.cosh(eta2))
    phi = chi + sum(_DELTA[j - 1] * math.sin(2 * j * chi) for j in range(1, 5))
    lam = math.radians(_LON0) + math.atan2(math.sinh(eta2), math.cos(xi2))
    return math.degrees(phi), math.degrees(lam)


# ---------- reading NVE's answer ----------

def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _text(v):
    """NVE's text, trimmed only; None when it is missing or empty. Anything but text is not an answer."""
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > MAX_TEXT:
        raise _Unavailable("text")
    v = v.strip()
    return v or None


def _level(v) -> int:
    """The danger level as a whole number 0..5. NVE gives it as text ("3"); a whole number is taken too."""
    if isinstance(v, str) and re.fullmatch(r"[0-5]", v.strip()):
        return int(v.strip())
    if _is_int(v) and 0 <= v <= 5:
        return v
    raise _Unavailable("level")


def _day(v) -> str:
    """The date of a ValidFrom stamp such as "2026-11-24T00:00:00"."""
    if not isinstance(v, str):
        raise _Unavailable("date")
    m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:T|$)", v)
    if not m:
        raise _Unavailable("date")
    try:
        return date.fromisoformat(m.group(1)).isoformat()
    except ValueError:
        raise _Unavailable("date") from None


def _parse(raw: bytes) -> tuple[dict | None, list]:
    """One NVE answer -> (region or None, days). Raises _Unavailable for anything unexpected.

    Seen live on 2026-11-24: a point in a region gives a list with one entry per day; a point in no region gives the
    JSON value null. An entry has RegionId, RegionName, RegionTypeId (10 or 20), RegionTypeName ("A" or "B"),
    DangerLevel (text "0".."5"), DangerLevelName (null when not assessed, else e.g. "3 Betydelig"), ValidFrom, ValidTo
    and MainText ("Ikke vurdert" when not assessed).
    """
    try:
        d = json.loads(raw.decode("utf-8-sig"))
    except ValueError:  # includes UnicodeDecodeError
        raise _Unavailable("not json") from None
    if d is None or d == []:
        return None, []
    if not isinstance(d, list) or not all(isinstance(w, dict) for w in d):
        raise _Unavailable("shape")
    region, days, seen = None, [], set()
    for w in d:
        rid, name = w.get("RegionId"), w.get("RegionName")
        if not _is_int(rid) or not isinstance(name, str) or not name.strip():
            raise _Unavailable("region")
        tname, tid = w.get("RegionTypeName"), w.get("RegionTypeId")
        rtype = tname if tname in ("A", "B") else REGION_TYPES.get(tid) if _is_int(tid) else None
        this = {"id": rid, "name": name.strip(), "type": rtype}
        if region is None:
            region = this
        elif region["id"] != rid:
            raise _Unavailable("two regions")  # a point lies in one region
        day = _day(w.get("ValidFrom"))
        level = _level(w.get("DangerLevel"))
        row = {"date": day, "level": level, "name": _text(w.get("DangerLevelName")), "main": _text(w.get("MainText"))}
        if day not in seen:  # a date given twice keeps its first row
            seen.add(day)
            days.append(row)
    days.sort(key=lambda r: r["date"])
    return region, days


def _get(url: str, opener) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"})
    try:
        with opener(req, timeout=TIMEOUT_S) as r:
            raw = r.read(MAX_BYTES + 1)
    except Exception as e:  # network, timeout, HTTP status, anything the opener raises
        raise _Unavailable(str(e)) from None
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise _Unavailable("size")
    return raw


def _fetch(x: int, y: int, today: date, opener) -> dict:
    lat, lon = utm33_to_latlon(x, y)
    url = URL.format(lat=f"{lat:.5f}", lon=f"{lon:.5f}", start=today.isoformat(),
                     end=(today + timedelta(days=DAYS_AHEAD)).isoformat())
    region, days = _parse(_get(url, opener))
    return {"ok": True, "retrieved": _utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "source": SOURCE, "credit": CREDIT,
            "today": today.isoformat(), "region": region, "days": days}


def lookup(x, y, *, today: date | None = None, opener=None):
    """(HTTP status, JSON-ready dict) for the square whose centre is (x, y). Never raises."""
    try:
        if not snow.valid_square(x, y):
            return BAD_SQUARE[0], dict(BAD_SQUARE[1])
        today = today or date.today()
        opener = opener or urllib.request.urlopen
        key, now = (x, y), _monotonic()
        with _lock:
            hit = _cache.get(key)
            if hit and hit[0] == today and 0 <= now - hit[1] < CACHE_SECONDS:
                return 200, deepcopy(hit[2])
            if hit:
                del _cache[key]
            while _fetches and now - _fetches[0] >= BRAKE_WINDOW_S:
                _fetches.popleft()
            if len(_fetches) >= BRAKE_MAX:
                return BUSY[0], dict(BUSY[1])
            _fetches.append(now)
        try:
            answer = _fetch(x, y, today, opener)
        except _Unavailable:
            return UNAVAILABLE[0], dict(UNAVAILABLE[1])
        with _lock:
            _cache.pop(key, None)
            _cache[key] = (today, now, deepcopy(answer))
            while len(_cache) > CACHE_MAX:
                _cache.popitem(last=False)
        return 200, answer
    except Exception:  # last line of defence: the callers are web handlers
        return UNAVAILABLE[0], dict(UNAVAILABLE[1])


def lookup_query(query: str) -> tuple[int, dict]:
    """lookup() for the query string of a request: x and y, each given once, as plain decimal digits."""
    q = parse_qs(query, keep_blank_values=True)
    vals = []
    for name in ("x", "y"):
        v = q.get(name, [])
        if len(v) != 1 or not re.fullmatch(r"[0-9]{1,9}", v[0]):
            return BAD_SQUARE[0], dict(BAD_SQUARE[1])
        vals.append(int(v[0]))
    return lookup(vals[0], vals[1])
