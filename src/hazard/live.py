"""Today's warnings for Innlandet straight from NVE, as facts only, asked for on the page's behalf.

What the app gets: a feed of the same shape as an exported run, with status "live". Every warning carries the levels per day,
the municipality, the hazard and NVE's own text (read by code, not summarised). There is no summary text of ours in it
(text_nb, text_en and unofficial_en are empty, evidence is null), so nothing written by the summariser reaches the app
without a person's approval, because no summary is involved. Nothing is approved here either.

The same stages as the pipeline's first half, on the same window of days: fetch (fetch.fetch_hazard for each hazard, as
fetch_all does, but without saving the raw files), normalize.normalize, and pipeline.check_data_quality for today and the
next config.DAYS_AHEAD days. The warnings are built by app.build_warnings, the code export_run uses for the same fields.
If the guard objects, the fetch fails or anything is malformed, the answer is the "unable to determine" feed, shaped as the
app already gets it for an unable run, never an empty list of warnings.

What this module does not do: run the pipeline, write any file (out/, app/feed/, the raw folder, the failure streak, the KILL
file), read the KILL file, call a model, or approve anything. Official text that the pipeline's text check flags (a link or
instruction-like text) is withheld exactly as in an exported run.

Cache: a live answer is reused for 10 minutes, an unable answer for 1 minute, never across a change of date. At most 6
fetches from NVE per minute are made by the whole process; beyond that the last answer for the same date is served if there
is one, else 429 busy. Only one fetch runs at a time, so a burst of requests makes one fetch. Never raises.
"""
import json
import threading
import time
from collections import deque
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone

from . import config, fetch, normalize, pipeline, validate

CACHE_LIVE_S = 10 * 60
CACHE_UNABLE_S = 60
BRAKE_MAX = 6
BRAKE_WINDOW_S = 60

BAD_REQUEST = (400, {"ok": False, "error": "bad_request"})
BUSY = (429, {"ok": False, "error": "busy"})

LIVE_NOTE = ("No summary is written for this view: it shows NVE's own warnings as data, read by code, "
             "and no person has approved it.")

_lock = threading.Lock()    # the cache and the brake
_flight = threading.Lock()  # one fetch from NVE at a time
_last = None                # (today, stored at, kind, feed) of the latest answer
_fetches: deque = deque()   # times of the fetches from NVE in the last minute

_monotonic = time.monotonic  # replaced in tests
_utcnow = lambda: datetime.now(timezone.utc)  # noqa: E731  (replaced in tests)


def clear() -> None:
    """Forget the cache and the brake (for tests)."""
    global _last
    with _lock:
        _last = None
        _fetches.clear()


def _stamp() -> str:
    return _utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def _fetch_nve(today: date) -> dict:
    """The pipeline's own first stage for a live run (fetch.fetch_all): the same function per hazard and the same window of
    days, minus the saving of the raw files."""
    end = today + timedelta(days=config.DAYS_AHEAD)
    return {h: fetch.fetch_hazard(h, today, end) for h in config.HAZARDS}


def _unable_feed(reason: str, fetched: str) -> dict:
    """The keys and texts of an exported unable run (app.export_run)."""
    return {"run": "live", "started": fetched, "source": "live", "label": None, "mode": "live",
            "outcome": "unable_to_determine", "status": "unable", "reason": reason,
            "text_nb": pipeline.UNABLE_NB, "text_en": pipeline.UNABLE_EN}


def _build(today: date, fetcher) -> tuple[str, dict]:
    """("live" | "unable", feed). Never raises."""
    fetched = _stamp()
    try:
        raw = fetcher(today)
        if not isinstance(raw, dict) or set(raw) != set(config.HAZARDS):
            raise ValueError("the fetch did not return one payload for each hazard")
        items, stats = normalize.normalize(raw)
        days = pipeline.check_data_quality(stats, today)
        flags = {i.id: f for i in items if (f := validate.official_flags(i))}
        from . import app  # here, not at the top: app imports api, which imports this module
        warnings = app.build_warnings([i.to_dict() for i in items], flags)
        feed = {"run": "live", "started": fetched, "source": "live", "label": None, "mode": "live",
                "outcome": "digest" if items else "all_clear", "status": "live", "backend": None, "replay": False,
                "covered_days": days, "warnings": warnings,
                "official_labels": {k: lbl for lbl, k in pipeline.OFFICIAL_LABELS}, "source_url": config.SOURCE_URL,
                "review_note": LIVE_NOTE, "withheld_text": pipeline.WITHHELD, "fetched": fetched}
        json.dumps(feed, ensure_ascii=False)  # whatever came from NVE must be plain JSON, or it is not served
        return "live", feed
    except Exception as e:
        known = isinstance(e, (pipeline.DataQualityError, fetch.FetchError))
        text = str(e) if known else f"{type(e).__name__}: {e}"
        return "unable", _unable_feed(text[:500], fetched)


def _fresh(today: date, now: float):
    """The kept answer if it is for this date and still within its time, else None. Caller holds _lock."""
    if _last and _last[0] == today:
        ttl = CACHE_LIVE_S if _last[2] == "live" else CACHE_UNABLE_S
        if 0 <= now - _last[1] < ttl:
            return _last[3]
    return None


def lookup(*, today: date | None = None, fetcher=None):
    """(HTTP status, JSON-ready dict): the live feed, or the unable feed. Never raises.
    fetcher(today) returns {hazard: raw payload}; the default asks NVE."""
    global _last
    try:
        today = today or date.today()
        fetcher = fetcher or _fetch_nve
        with _lock:
            hit = _fresh(today, _monotonic())
            if hit is not None:
                return 200, deepcopy(hit)
        with _flight:
            with _lock:
                now = _monotonic()
                hit = _fresh(today, now)  # another request may have fetched while this one waited
                if hit is not None:
                    return 200, deepcopy(hit)
                while _fetches and now - _fetches[0] >= BRAKE_WINDOW_S:
                    _fetches.popleft()
                if len(_fetches) >= BRAKE_MAX:
                    if _last and _last[0] == today:
                        return 200, deepcopy(_last[3])
                    return BUSY[0], dict(BUSY[1])
                _fetches.append(now)
            kind, feed = _build(today, fetcher)
            with _lock:
                _last = (today, _monotonic(), kind, deepcopy(feed))
            return 200, feed
    except Exception:  # last line of defence: the callers are web handlers
        try:
            return 200, _unable_feed("internal error", _stamp())
        except Exception:
            return 200, {"status": "unable", "text_nb": pipeline.UNABLE_NB, "text_en": pipeline.UNABLE_EN}


def lookup_query(query: str) -> tuple[int, dict]:
    """lookup() for the query string of a request: it takes none."""
    if query != "":
        return BAD_REQUEST[0], dict(BAD_REQUEST[1])
    return lookup()
