"""Snow depth for one 1 km square, from NVE's grid time series (seNorge), asked for on the page's behalf.

Why the app's own server asks: NVE's answer carries no Access-Control-Allow-Origin header, so a web page cannot read it.

What is passed on: NVE's numbers as they come (themes sd, snow depth in cm, and sdfsw, new snow in the last day in cm),
dated by the series' own time stamps. Nothing is predicted, smoothed or judged here. NVE's answer does not mark which
days are forecast (PrognoseStartDate is documented as unused and comes back null), so neither does this module.
What a daily value stands for (which 24 hours) is not stated in NVE's documentation; the series is stamped 06:00 and
the date used here is the date of that stamp.

When NVE cannot be had the answer says so (502 source_unavailable); no stale or invented number is ever returned. A
square's successful answer is kept for 60 minutes, and never across a change of date.

Not an open proxy: only whole numbers that are the centre of a 1 km square inside the box around Innlandet are accepted,
the host and themes are fixed, and at most 30 squares per minute are fetched from NVE by the whole process.
The page sends the centre of the square, so a person's exact position does not leave their device.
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

from . import config

URL = "https://gts.nve.no/api/GridTimeSeries/{x}/{y}/{start}/{end}/{theme}.json"
SOURCE = "NVE seNorge"
CREDIT = "Kilde: NVE (seNorge)"
LICENCE = "NLOD"
TIMEOUT_S = 10
DAYS_BACK = 1
DAYS_AHEAD = 9
MAX_BYTES = 1_000_000

CACHE_SECONDS = 60 * 60
CACHE_MAX = 300
BRAKE_MAX = 30
BRAKE_WINDOW_S = 60

# Box around Innlandet in UTM zone 33 (EPSG:25833), metres. Made from app/data/municipalities.geojson (the 46 outlines the
# app uses): every vertex converted to UTM 33 with the Kruger series on GRS80 (the check point, Oslo 59.9139 N 10.7522 E,
# comes out at about 262560 E 6649444 N), extent 100036..386147 E and 6637906..6961055 N, plus 10 km on every side,
# rounded outwards to whole kilometres. The limits apply to the centre of a square.
X_MIN, X_MAX = 90_000, 397_000
Y_MIN, Y_MAX = 6_627_000, 6_972_000

BAD_SQUARE = (400, {"ok": False, "error": "bad_square"})
UNAVAILABLE = (502, {"ok": False, "error": "source_unavailable"})
BUSY = (429, {"ok": False, "error": "busy"})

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


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def valid_square(x, y) -> bool:
    return (_is_int(x) and _is_int(y) and x % 1000 == 500 and y % 1000 == 500
            and X_MIN <= x <= X_MAX and Y_MIN <= y <= Y_MAX)


def _number(v, nodata):
    """A value as NVE gives it, or None when it is the no-data marker, missing, or not a number."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    if nodata is not None and v == nodata:
        return None
    return v


def _stamp(s) -> datetime:
    if not isinstance(s, str):
        raise _Unavailable("time stamp")
    try:
        return datetime.strptime(s, "%d.%m.%Y %H:%M:%S")
    except ValueError:
        raise _Unavailable("time stamp") from None


def _series(raw: bytes, theme: str) -> tuple[dict, object]:
    """One NVE answer -> ({"YYYY-MM-DD": value or None}, altitude). Raises _Unavailable for anything unexpected.

    Dates: the answer has StartDate ("dd.mm.yyyy 06:00:00") and a list; entry i is StartDate + i * TimeResolution minutes.
    Checked against the live service on 2026-11-24: a request for 23 Nov to 3 Dec gave StartDate 23.11.2026 06:00:00,
    EndDate 03.12.2026 06:00:00 and 11 values, so the last entry lands on EndDate over the month end. The same check is
    made on every answer: if the computed last stamp is not EndDate the answer is refused.
    """
    try:
        d = json.loads(raw.decode("utf-8-sig"))
    except ValueError:  # includes UnicodeDecodeError
        raise _Unavailable("not json") from None
    if not isinstance(d, dict) or d.get("Theme") != theme or d.get("Unit") != "cm":
        raise _Unavailable("shape")
    data, res = d.get("Data"), d.get("TimeResolution")
    if not isinstance(data, list) or not data or isinstance(res, bool) or res != 1440:
        raise _Unavailable("shape")
    start = _stamp(d.get("StartDate"))
    nodata = d.get("NoDataValue")
    nodata = nodata if isinstance(nodata, (int, float)) and not isinstance(nodata, bool) else None
    stamps = [start + timedelta(minutes=1440 * i) for i in range(len(data))]
    if "EndDate" in d and _stamp(d["EndDate"]) != stamps[-1]:
        raise _Unavailable("end date")
    out = {s.date().isoformat(): _number(v, nodata) for s, v in zip(stamps, data)}
    alt = d.get("Altitude")
    alt = alt if isinstance(alt, (int, float)) and not isinstance(alt, bool) and math.isfinite(alt) else None
    return out, alt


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
    url = URL.format(x=x, y=y, start=(today - timedelta(days=DAYS_BACK)).isoformat(),
                     end=(today + timedelta(days=DAYS_AHEAD)).isoformat(), theme="{theme}")
    depth, masl = _series(_get(url.format(theme="sd"), opener), "sd")
    try:
        new, _ = _series(_get(url.format(theme="sdfsw"), opener), "sdfsw")
    except _Unavailable:
        new = {}  # new_cm is null on every day; the answer is not kept (see lookup)
    return {"ok": True, "retrieved": _utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "source": SOURCE, "credit": CREDIT,
            "licence": LICENCE, "cell": {"x": x, "y": y, "masl": masl}, "today": today.isoformat(),
            "days": [{"date": d, "depth_cm": v, "new_cm": new.get(d)} for d, v in depth.items()]}, bool(new)


def lookup(x, y, *, today: date | None = None, opener=None):
    """(HTTP status, JSON-ready dict) for the square whose centre is (x, y). Never raises."""
    try:
        if not valid_square(x, y):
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
            answer, complete = _fetch(x, y, today, opener)
        except _Unavailable:
            return UNAVAILABLE[0], dict(UNAVAILABLE[1])
        if complete:  # an answer without new snow because sdfsw failed is not kept, so it is asked again next time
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
