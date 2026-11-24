"""The read-only lookups the app's page may ask its own server for.

Both servers (`python -m hazard app serve` and scripts/kiosk.py) hand every GET under api/ to `handle`. A lookup is a function
that takes the request's query string and returns (HTTP status, dict). Each one checks its own input, asks one fixed source,
and never raises; `handle` answers "source_unavailable" if one does anyway. Nothing here writes anything, approves anything
or calls a model.
"""
from __future__ import annotations

from . import avalanche, live, river, snow

# name -> lookup. The functions are looked up at call time, so a test can replace one in its module.
ROUTES = {
    "avalanche": lambda q: avalanche.lookup_query(q),  # NVE's avalanche warning for the region a 1 km square lies in
    "live": lambda q: live.lookup_query(q),            # NVE's flood and landslide warnings today: facts and NVE's text, no summary
    "river": lambda q: river.lookup_query(q),          # the latest measured flow at one of the bundled gauging stations
    "snow": lambda q: snow.lookup_query(q),            # NVE's modelled snow depth for a 1 km square
}


def handle(name: str, query: str) -> tuple[int, dict] | None:
    """The answer for api/<name>?<query>, or None when there is no such lookup (the caller then answers 404)."""
    if name == "ping":  # which lookups this server has; asks no source
        return 200, {"ok": True, "lookups": sorted(ROUTES)}
    fn = ROUTES.get(name)
    if fn is None:
        return None
    try:
        return fn(query)
    except Exception:  # a lookup must not take the server down
        return 502, {"ok": False, "error": "source_unavailable"}
