"""Capture real archived NVE warnings for the evaluation set.

    python scripts/capture_archive.py 2023-08-07 [2025-10-03 ...]

For each start date, fetches flood and landslide CountySummary for three days (start .. start+2) and writes
data/cases/real/<start>/ with:
  flood.json, landslide.json   only the Innlandet county record (other counties removed to keep the repo small)
  label.txt                    provenance shown in every digest
  source.json                  URLs, retrieval time, SHA-256 and size of the COMPLETE original responses
"""
import hashlib
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hazard import config  # noqa: E402

OUT = ROOT / "data" / "cases" / "real"


def fetch_raw(hazard: str, start: date, end: date) -> tuple[str, bytes]:
    url = config.API_BASE.format(hazard=hazard, start=start.isoformat(), end=end.isoformat())
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=config.FETCH_TIMEOUT_S) as r:
        return url, r.read()


def capture(start: date) -> Path:
    end = start + timedelta(days=config.DAYS_AHEAD)
    d = OUT / start.isoformat()
    d.mkdir(parents=True, exist_ok=True)
    meta = {"retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "window": [start.isoformat(),
            end.isoformat()], "trimmed_to_county": config.COUNTY_ID, "responses": {}}
    for h in config.HAZARDS:
        url, body = fetch_raw(h, start, end)
        payload = json.loads(body.decode("utf-8"))
        payload["CountyList"] = [c for c in payload["CountyList"] if c["Id"] == config.COUNTY_ID]
        (d / f"{h}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        meta["responses"][h] = {"url": url, "bytes": len(body), "sha256_full_response": hashlib.sha256(body).hexdigest()}
    (d / "source.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    (d / "label.txt").write_text(
        f"REAL ARCHIVED NVE DATA for {start.isoformat()} to {end.isoformat()}, retrieved {meta['retrieved_at'][:10]}. "
        "Historical replay, not a current warning.\n", encoding="utf-8")
    return d


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print("captured", capture(date.fromisoformat(arg)))
