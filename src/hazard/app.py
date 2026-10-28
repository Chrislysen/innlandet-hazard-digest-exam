"""Phone and map view: exports pipeline runs as JSON for app/ and serves app/ on this machine.

What reaches the app for a run:
  approved digest / all-clear  the texts exactly as validated (files hash-checked against log.json)
  pending                      only the fact that a digest is waiting at the human gate, never its text
  unable to determine          the fixed notice and the reason
  failed                       only that no digest was produced
"""
import functools
import http.server
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from . import config, pipeline

APP_DIR = config.ROOT / "app"
FEED_DIR = APP_DIR / "feed"
FIX = "data/fixtures"
REAL = "data/cases/real"

SCENARIOS = [  # (slug, source dir relative to ROOT, title, note)
    ("hans-2023-08-07", f"{REAL}/2023-08-07", "Storm Hans, 7–9 Aug 2023",
     "Real archived NVE warnings. Many municipalities, flood and landslide."),
    ("hans-2023-08-10", f"{REAL}/2023-08-10", "After Storm Hans, 10–12 Aug 2023",
     "Real archived NVE warnings while Mjøsa was rising towards its peak on 13 Aug."),
    ("gran-2025-10-03", f"{REAL}/2025-10-03", "Gran, 3–5 Oct 2025", "Real archived warning whose level changes from day to day."),
    ("hamar-2023", f"{FIX}/historical_hamar_2023", "Hamar, 10 Aug 2023", "Real archived orange flood warning for Hamar."),
    ("mixed", f"{FIX}/synthetic_mixed", "Synthetic level change", "Hamar yellow on one day, orange on the next."),
    ("injection", f"{FIX}/synthetic_injection", "Synthetic prompt injection",
     "The warning text contains instructions; the official text is withheld."),
    ("green", f"{FIX}/real_green", "Real NVE data, all green", "No warnings at yellow or above."),
    ("truncated", f"{FIX}/synthetic_truncated", "Broken data feed",
     "A cut-off download. The app must say 'unable to determine', not 'all clear'."),
]
SCENARIOS_NB = {  # slug -> (title, note) in Norwegian
    "hans-2023-08-07": ("Ekstremværet Hans, 7.–9. aug. 2023",
                        "Ekte arkiverte NVE-varsler. Mange kommuner, flom og jordskred."),
    "hans-2023-08-10": ("Etter Hans, 10.–12. aug. 2023",
                        "Ekte arkiverte NVE-varsler mens Mjøsa steg mot toppen 13. aug."),
    "gran-2025-10-03": ("Gran, 3.–5. okt. 2025", "Ekte arkivert varsel der nivået endres fra dag til dag."),
    "hamar-2023": ("Hamar, 10. aug. 2023", "Ekte arkivert oransje flomvarsel for Hamar."),
    "mixed": ("Syntetisk nivåendring", "Hamar gult én dag, oransje dagen etter."),
    "injection": ("Syntetisk instruksjonsangrep", "Varselteksten inneholder instruksjoner; den offisielle teksten holdes tilbake."),
    "green": ("Ekte NVE-data, alt grønt", "Ingen varsler på gult nivå eller høyere."),
    "truncated": ("Ødelagt datastrøm", "En avbrutt nedlasting. Appen må si «kan ikke avgjøre», ikke «alt klart»."),
}


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def export_run(run_dir: Path) -> dict:
    log = _load(run_dir / "log.json")
    out = {"run": run_dir.name, "started": log.get("started"), "source": log.get("source"), "label": log.get("label"),
           "mode": log.get("mode"), "outcome": log.get("outcome")}
    if log.get("outcome") == "unable_to_determine":
        return {**out, "status": "unable", "reason": log.get("error"), "text_nb": pipeline.UNABLE_NB,
                "text_en": pipeline.UNABLE_EN}
    if log.get("outcome") not in ("digest", "all_clear"):
        return {**out, "status": "failed"}
    if log.get("status") != "approved":
        return {**out, "status": "pending"}
    pipeline.verify_run(run_dir, log)
    items, draft = _load(run_dir / "items.json"), _load(run_dir / "draft.json")
    digest = (run_dir / "digest.md").read_text(encoding="utf-8")
    by_id = {e["id"]: e for e in draft["entries"]}
    flags = log.get("flags") or {}
    warnings = []
    for it in items:
        e = by_id[it["id"]]
        if e["text_nb"] not in digest or e["text_en"] not in digest:  # the app shows nothing the reviewer did not see
            raise pipeline.Halted(f"{run_dir.name}: text for {it['id']} is not in the approved digest")
        levels = {}
        for d in it["days"]:
            levels[d["date"]] = max(levels.get(d["date"], 0), d["level"])
        warnings.append({
            "id": it["id"], "municipality_id": it["municipality_id"], "municipality": it["municipality_name"],
            "hazard": it["hazard"], "max_level": it["max_level"],
            "days": [{"date": d, "level": lv, "nb": config.LEVEL_COLORS[lv][0], "en": config.LEVEL_COLORS[lv][1]}
                     for d, lv in sorted(levels.items())],
            "text_nb": e["text_nb"], "text_en": e["text_en"], "unofficial_en": pipeline.UNOFFICIAL_EN,
            "withheld": bool(flags.get(it["id"])),
            "official": [] if flags.get(it["id"]) else
            [{"dates": o["dates"], **{k: o[k] for _, k in pipeline.OFFICIAL_LABELS if o.get(k)}} for o in it["official"]],
            "attribution": config.ATTRIBUTION[it["hazard"]],
        })
    warnings.sort(key=lambda w: (-w["max_level"], w["municipality"], w["hazard"]))
    return {**out, "status": "approved", "approved_at": log.get("approved_at"), "backend": draft.get("backend"),
            "replay": log.get("replay"), "covered_days": log.get("covered_days"), "warnings": warnings,
            "official_labels": {k: lbl for lbl, k in pipeline.OFFICIAL_LABELS}, "source_url": config.SOURCE_URL,
            "review_note": pipeline.REVIEW_NOTE, "withheld_text": pipeline.WITHHELD}


def _runs_by_source() -> tuple[dict[str, Path], list[dict]]:
    """Latest run per source directory, and the run folders whose log could not be read (reported, not fatal)."""
    latest, unreadable = {}, []
    for log in sorted(config.OUT_DIR.glob("run_*/log.json")):
        try:
            src = _load(log).get("source")
        except (OSError, ValueError, AttributeError) as e:
            unreadable.append({"run": log.parent.name, "error": str(e)[:200]})
            continue
        if src:
            latest[src] = log.parent
    return latest, unreadable


def make_truncated_fixture():
    """Broken-feed scenario: a real fixture with one payload cut off mid-file."""
    d = config.ROOT / FIX / "synthetic_truncated"
    if d.exists():
        return
    src = config.ROOT / FIX / "synthetic_orange"
    shutil.copytree(src, d)
    raw = (d / "landslide.json").read_bytes()
    (d / "landslide.json").write_bytes(raw[: len(raw) // 2])
    (d / "label.txt").write_text("SYNTHETIC TEST DATA: landslide payload truncated on purpose. Not a real warning.\n",
                                 encoding="utf-8")


def run_scenarios(backend: str = "template") -> list[tuple[str, Path | None, str]]:
    make_truncated_fixture()
    done = []
    for slug, src, *_ in SCENARIOS:
        try:
            d = pipeline.run(backend, config.ROOT / src)
            done.append((slug, d, "pending approval"))
        except Exception as e:  # unable/failed runs are still written and exported
            done.append((slug, None, f"no digest: {str(e)[:80]}"))
    return done


KEEP_GENERATIONS = 3


def export() -> Path:
    """Write one complete feed generation (feed/gen/<id>/), then switch feed/current.json to it in one atomic step.
    The app never sees a mix of two exports; an interrupted export leaves the previous generation in place.
    A run that fails its integrity check is exported as 'failed' with the reason, never with its text."""
    FEED_DIR.mkdir(parents=True, exist_ok=True)
    runs, unreadable = _runs_by_source()
    now = datetime.now()
    gen_id = now.strftime("%Y%m%d_%H%M%S_%f")
    gen = FEED_DIR / "gen" / gen_id
    tmp = FEED_DIR / "gen" / f".{gen_id}.partial"
    tmp.mkdir(parents=True)
    index = []
    for slug, src, title, note in SCENARIOS:
        if src not in runs:
            continue
        try:
            feed = export_run(runs[src])
        except pipeline.Halted as e:
            feed = {"run": runs[src].name, "source": src, "status": "failed", "reason": f"integrity check failed: {e}"}
        (tmp / f"{slug}.json").write_text(json.dumps(feed, ensure_ascii=False, indent=1), encoding="utf-8")
        title_nb, note_nb = SCENARIOS_NB.get(slug, (title, note))
        index.append({"slug": slug, "title": title, "note": note, "title_nb": title_nb, "note_nb": note_nb,
                      "status": feed["status"]})
    exported = now.isoformat(timespec="seconds")
    (tmp / "index.json").write_text(json.dumps(
        {"generation": gen_id, "exported": exported, "scenarios": index, "unreadable_runs": unreadable},
        ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.rename(gen)  # complete before anyone can point to it
    pointer = FEED_DIR / ".current.json.tmp"
    pointer.write_text(json.dumps({"generation": gen_id, "exported": exported, "base": f"gen/{gen_id}/"}), "utf-8")
    os.replace(pointer, FEED_DIR / "current.json")
    for old in sorted(p for p in (FEED_DIR / "gen").iterdir() if p.is_dir())[:-KEEP_GENERATIONS]:
        shutil.rmtree(old, ignore_errors=True)
    for legacy in [FEED_DIR / "index.json", *(FEED_DIR / f"{s[0]}.json" for s in SCENARIOS)]:
        legacy.unlink(missing_ok=True)  # the pre-generation layout would otherwise be served as a fallback
    return gen


def serve(port: int = 8000, lan: bool = False):
    host = "0.0.0.0" if lan else "127.0.0.1"
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(APP_DIR))
    with http.server.ThreadingHTTPServer((host, port), handler) as httpd:
        print(f"serving {APP_DIR} on http://{'<this-pc-ip>' if lan else '127.0.0.1'}:{port}  (Ctrl+C to stop)")
        httpd.serve_forever()
