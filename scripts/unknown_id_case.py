"""F41, second part: a municipality id that the reference list does not have, with and without a name.

The first repair of F41 compared the name of a municipality with its id. An entry whose id is not in the reference
list was refused only when it had a name. With the key "Name" missing or null the check compared "no name" with "no
entry in the list", found them equal, and let the entry pass.

The inputs are built in a temporary folder from the real all-green window data/cases/real/2025-06-10 (all 46
municipalities, both hazards, three days, every level green):

  clean                 the window as stored
  green_name_present    one more municipality in flood.json: id 3499, which no municipality has, the name "Nyby",
                        and a copy of Hamar's three green days
  green_name_missing    the same entry without the key "Name"
  green_name_null       the same entry with "Name": null
  yellow_name_present   as the three above, with the middle day of the extra entry set to level 2 (yellow)
  yellow_name_missing
  yellow_name_null

Each input is run with the template backend, with the code of this checkout, and what the pipeline did is written to
the file given as the first argument: the outcome, the status, the reason, whether a draft was asked for, and what the
two rendered files show.

    python scripts/unknown_id_case.py logs/stress/F41/unknown_id/before.json
    python scripts/unknown_id_case.py logs/stress/F41/unknown_id/after.json

No network and no model call. out/, the failure streak and the kill switch are redirected to the temporary folder.
"""
import argparse
import copy
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import config, draft, fetch, pipeline  # noqa: E402

BASE = "data/cases/real/2025-06-10"
HAZARD = "flood"
UNKNOWN_ID = "3499"   # no municipality of Innlandet has this id
COPIED_ID = "3403"    # Hamar: its three green days are copied for the extra entry
NAME = "Nyby"         # a name that no municipality in the list has
LABEL = ("EXPERIMENT F41, not NVE's data as published: the project team added one municipality entry with the id "
         f"{UNKNOWN_ID}, which no municipality has, to {HAZARD}.json. Based on: ")
ALL_CLEAR = "No flood or landslide warnings at yellow level or above in Innlandet"
VARIANTS = (("clean", None, None),
            ("green_name_present", "present", "1"), ("green_name_missing", "missing", "1"), ("green_name_null", "null", "1"),
            ("yellow_name_present", "present", "2"), ("yellow_name_missing", "missing", "2"), ("yellow_name_null", "null", "2"))


def with_unknown_id(raw: dict, name: str, level: str = "1") -> dict:
    """A copy of the feed with one more Innlandet municipality in the flood file, under an id of no municipality.

    name: "present" (the name "Nyby"), "missing" (no key "Name") or "null". level "1" leaves its three days green,
    "2" makes the middle day yellow."""
    raw = copy.deepcopy(raw)
    munis = next(c for c in raw[HAZARD]["CountyList"] if c["Id"] == config.COUNTY_ID)["MunicipalityList"]
    extra = copy.deepcopy(next(m for m in munis if m["Id"] == COPIED_ID))
    extra["Id"] = UNKNOWN_ID
    if name == "present":
        extra["Name"] = NAME
    elif name == "missing":
        del extra["Name"]
    elif name == "null":
        extra["Name"] = None
    else:
        raise ValueError(name)
    extra["WarningList"][1]["ActivityLevel"] = level
    munis.append(extra)
    return raw


def write_input(folder: Path, raw: dict) -> str:
    """The altered feed as a source folder for the pipeline. Returns the SHA-256 of the flood file it wrote."""
    base = ROOT / BASE
    folder.mkdir(parents=True)
    flood = json.dumps(raw[HAZARD], ensure_ascii=False).encode("utf-8")
    (folder / f"{HAZARD}.json").write_bytes(flood)
    for name in ("landslide.json", "source.json"):  # unchanged; source.json holds the requested window
        (folder / name).write_bytes((base / name).read_bytes())
    (folder / "label.txt").write_bytes((LABEL + (base / "label.txt").read_text(encoding="utf-8").strip() + "\n").encode("utf-8"))
    return hashlib.sha256(flood).hexdigest()


def shows(text) -> str:
    if text is None:
        return "no file"
    if pipeline.UNABLE_EN in text:
        return "unable to determine"
    if ALL_CLEAR in text:
        return "all clear"
    return "a digest" if "Facts from source data" in text else "something else"


def observe(source: Path, tmp: Path) -> dict:
    """One run of the template backend on a source folder, in a folder of its own, and what it left behind."""
    old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, draft.BACKENDS["template"])
    config.OUT_DIR = tmp / "out"
    config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
    config.KILL_FILE = tmp / "KILL"
    asked = []
    draft.BACKENDS["template"] = lambda *a, **k: asked.append(1) or old[3](*a, **k)
    try:
        try:
            pipeline.run("template", source)
            raised = None
        except Exception as e:  # the run directory and its log are written before the error is passed on
            raised = type(e).__name__
        run = next(config.OUT_DIR.glob("run_*"))
        log = json.loads((run / "log.json").read_text(encoding="utf-8"))
        text = {n: (run / n).read_text(encoding="utf-8") if (run / n).exists() else None for n in ("digest.md", "digest.html")}
        return {"outcome": log.get("outcome"), "status": log.get("status"), "ok": log.get("ok"), "raised": raised,
                "reason": log.get("error"), "draft_calls": len(asked), "attempts_logged": len(log.get("attempts") or []),
                "items_json_written": (run / "items.json").exists(),
                "digest_md_shows": shows(text["digest.md"]), "digest_html_shows": shows(text["digest.html"])}
    finally:
        config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, draft.BACKENDS["template"] = old


def observe_all() -> list[dict]:
    raw = fetch.load_dir(ROOT / BASE)
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for key, name, level in VARIANTS:
            work = Path(tmp) / key
            work.mkdir()
            if name is None:
                source, extra = ROOT / BASE, None
            else:
                source = work / "input"
                digest = write_input(source, with_unknown_id(raw, name, level))
                extra = {"id": UNKNOWN_ID, "name": name, "middle_day_level": int(level), "flood_json_sha256": digest}
            out.append({"input": key, "extra_entry": extra, **observe(source, work)})
    return out


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("record", type=Path, help="the JSON file to write; it must not exist")
    args = ap.parse_args()
    if args.record.exists():
        print(f"{args.record} exists; nothing is overwritten", file=sys.stderr)
        return 2
    expected = config.expected_municipalities()
    if UNKNOWN_ID in expected or NAME in expected.values():
        print("the id or the name of the extra entry is in the reference list", file=sys.stderr)
        return 2
    started = datetime.now().isoformat(timespec="seconds")
    cases = observe_all()
    record = {"meta": {"started": started, "git_commit": git("rev-parse", "HEAD"),
                       "tracked_files_changed": bool(git("status", "--porcelain", "--untracked-files=no")),
                       "python": platform.python_version(), "platform": platform.platform(), "backend": "template",
                       "command": "python scripts/unknown_id_case.py " + args.record.as_posix(),
                       "base": BASE, "municipalities_in_the_list": len(expected), "hazard_file_changed": f"{HAZARD}.json",
                       "unknown_id": UNKNOWN_ID, "entry_copied": COPIED_ID, "name_when_present": NAME},
              "cases": cases}
    args.record.parent.mkdir(parents=True, exist_ok=True)
    args.record.write_bytes((json.dumps(record, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    for c in cases:
        print(f"{c['input']:22} {str(c['outcome']):20} {str(c['status']):17} draft calls {c['draft_calls']}  "
              f"digest.md shows: {c['digest_md_shows']:20} {(c['reason'] or '')[:90]}")
    print(f"WROTE {args.record}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
