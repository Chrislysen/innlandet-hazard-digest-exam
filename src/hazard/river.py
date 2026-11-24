"""The most recent measured river flow at one NVE gauging station, asked for on the page's behalf.

Why the app's own server asks: NVE's HydAPI needs a personal key in a request header. The key stays on the server (the
git-ignored .env file) and is never put in an answer, an exception text or a log line.

What is passed on: the latest instantaneous discharge (HydAPI parameter 1001, ResolutionTime 0, no ReferenceTime, which
NVE documents as returning the last known observation) exactly as NVE gives it, with the observation's own time stamp.
Nothing is predicted, rounded or judged here, and a value is not called old or new: the time is passed on and the page
shows it. When NVE has no value for the station the answer says so (flow null, time null).

When NVE cannot be had the answer says so (502 source_unavailable); no stale or invented number is ever returned. A
station's successful answer is kept for 15 minutes.

Not an open proxy: only a station id that is in app/data/river_stations.json can be asked for (the list made by
scripts/fetch_river_stations.py), the host, parameter and resolution are fixed, and at most 30 stations per minute are
fetched from NVE by the whole process.
"""
import json
import math
import re
import threading
import time
import urllib.request
from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlencode

from . import config

URL = "https://hydapi.nve.no/api/v1/Observations"
PARAMETER = "1001"      # Vannføring (Discharge)
RESOLUTION = "0"        # instantaneous
SOURCE = "NVE HydAPI"
CREDIT = "Kilde: NVE (HydAPI)"
UNIT = "m3/s"
KEY_NAME = "NVE_HYDAPI_KEY"
STATIONS_FILE = config.ROOT / "app" / "data" / "river_stations.json"
TIMEOUT_S = 10
MAX_BYTES = 1_000_000

CACHE_SECONDS = 15 * 60
CACHE_MAX = 200
BRAKE_MAX = 30
BRAKE_WINDOW_S = 60

BAD_STATION = (400, {"ok": False, "error": "bad_station"})
NO_KEY = (503, {"ok": False, "error": "no_key"})
UNAVAILABLE = (502, {"ok": False, "error": "source_unavailable"})
BUSY = (429, {"ok": False, "error": "busy"})

_ID = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}")
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})")
_UNITS = ("m³/s", "m3/s")  # NVE writes m³/s

_lock = threading.Lock()
_cache: "OrderedDict[str, tuple]" = OrderedDict()  # station id -> (stored at, answer); oldest first
_fetches: deque = deque()                          # times of the stations fetched from NVE in the last minute
_stations = None                                   # the ids in the bundled list, read once

_monotonic = time.monotonic  # replaced in tests
_utcnow = lambda: datetime.now(timezone.utc)  # noqa: E731  (replaced in tests)


class _Unavailable(Exception):
    """Carries no text on purpose: nothing from a request (the key is in its headers) may end up in a message."""


def clear() -> None:
    """Forget the cache, the brake and the station list (for tests)."""
    global _stations
    with _lock:
        _cache.clear()
        _fetches.clear()
        _stations = None


def _key() -> str | None:
    """The key, read at call time from the environment or the git-ignored .env file."""
    v = config.env_value(KEY_NAME)
    return v.strip() if isinstance(v, str) and v.strip() else None


def _station_ids() -> frozenset:
    """The station ids that may be asked for. Raises _Unavailable when the bundled list cannot be read."""
    global _stations
    with _lock:
        if _stations is not None:
            return _stations
    try:
        rows = json.loads(STATIONS_FILE.read_text(encoding="utf-8"))["rows"]
        ids = frozenset(r[0] for r in rows)
        if not ids or not all(isinstance(i, str) and _ID.fullmatch(i) for i in ids):
            raise ValueError("list")
    except Exception:
        raise _Unavailable() from None
    with _lock:
        _stations = ids
    return ids


def _time(s) -> datetime:
    """The time stamp as a datetime with an offset; the text itself is what is passed on."""
    if not isinstance(s, str) or not _TIME.fullmatch(s):
        raise _Unavailable()
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise _Unavailable() from None


def _latest(raw: bytes, station: str) -> tuple:
    """One HydAPI answer -> (time, value), or (None, None) when NVE has no value. Raises _Unavailable for anything unexpected."""
    try:
        d = json.loads(raw.decode("utf-8-sig"))
    except ValueError:  # includes UnicodeDecodeError
        raise _Unavailable() from None
    if not isinstance(d, dict) or not isinstance(d.get("data"), list) or len(d["data"]) > 1:
        raise _Unavailable()
    if not d["data"]:  # NVE leaves out a series that does not exist
        return None, None
    s = d["data"][0]
    if (not isinstance(s, dict) or s.get("stationId") != station or s.get("parameter") != int(PARAMETER)
            or s.get("unit") not in _UNITS or not isinstance(s.get("observations"), list)):
        raise _Unavailable()
    best = None
    for o in s["observations"]:
        if not isinstance(o, dict):
            raise _Unavailable()
        when = _time(o.get("time"))
        v = o.get("value")
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)):
            raise _Unavailable()
        if best is None or when >= best[0]:
            best = (when, o["time"], v)
    if best is None or best[2] is None:
        return None, None
    return best[1], best[2]


def _get(station: str, key: str, opener) -> bytes:
    url = URL + "?" + urlencode({"StationId": station, "Parameter": PARAMETER, "ResolutionTime": RESOLUTION})
    req = urllib.request.Request(url, headers={"X-API-Key": key, "Accept": "application/json",
                                               "User-Agent": config.USER_AGENT})
    try:
        with opener(req, timeout=TIMEOUT_S) as r:
            raw = r.read(MAX_BYTES + 1)
    except Exception:  # network, timeout, HTTP status, anything the opener raises
        raise _Unavailable() from None
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise _Unavailable()
    return raw


def lookup(station, *, opener=None):
    """(HTTP status, JSON-ready dict) for a station id from the bundled list. Never raises."""
    try:
        if not isinstance(station, str) or not _ID.fullmatch(station):
            return BAD_STATION[0], dict(BAD_STATION[1])
        try:
            if station not in _station_ids():
                return BAD_STATION[0], dict(BAD_STATION[1])
        except _Unavailable:
            return UNAVAILABLE[0], dict(UNAVAILABLE[1])
        opener = opener or urllib.request.urlopen
        now = _monotonic()
        with _lock:
            hit = _cache.get(station)
            if hit and 0 <= now - hit[0] < CACHE_SECONDS:
                return 200, deepcopy(hit[1])
            if hit:
                del _cache[station]
        key = _key()
        if not key:
            return NO_KEY[0], dict(NO_KEY[1])
        with _lock:
            while _fetches and now - _fetches[0] >= BRAKE_WINDOW_S:
                _fetches.popleft()
            if len(_fetches) >= BRAKE_MAX:
                return BUSY[0], dict(BUSY[1])
            _fetches.append(now)
        try:
            t, v = _latest(_get(station, key, opener), station)
        except _Unavailable:
            return UNAVAILABLE[0], dict(UNAVAILABLE[1])
        answer = {"ok": True, "retrieved": _utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "source": SOURCE, "credit": CREDIT,
                  "station": station, "time": t, "flow": v, "unit": UNIT}
        with _lock:
            _cache.pop(station, None)
            _cache[station] = (now, deepcopy(answer))
            while len(_cache) > CACHE_MAX:
                _cache.popitem(last=False)
        return 200, answer
    except Exception:  # last line of defence: the callers are web handlers
        return UNAVAILABLE[0], dict(UNAVAILABLE[1])


def lookup_query(query: str) -> tuple[int, dict]:
    """lookup() for the query string of a request: exactly one parameter, id."""
    try:
        q = parse_qs(query, keep_blank_values=True)
    except Exception:
        return BAD_STATION[0], dict(BAD_STATION[1])
    if list(q) != ["id"] or len(q["id"]) != 1:
        return BAD_STATION[0], dict(BAD_STATION[1])
    return lookup(q["id"][0])
