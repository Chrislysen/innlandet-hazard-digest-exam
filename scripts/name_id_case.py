"""F41: a municipality whose display name does not belong to its id.

The input of the experiment is logs/stress/F41/input: the case folder data/cases/real/2025-10-03 in which the flood file
names municipality 3446 "Hamar" instead of "Gran". The id, the three warnings and their dates stay Gran's, the landslide
file is unchanged, and label.txt says that the input was altered. This script builds that input again on every call and
stops if the stored copy differs.

It then, with the code of this checkout:
  1. runs the template backend on the input through the evaluation harness (evaluate.run_case), once judged with the
     label of the unaltered case ("digest") and once with the label of the regression case ("unable_to_determine");
  2. reads the two rendered files back with the evaluator's own check (evaluate.check_shown);
  3. tries the approval step and the app export on a copy of a run that holds the wrong heading: the run of step 1 if
     it made a digest, otherwise the stored run named with --older.
Everything it saw is written to the folder given as the first argument, which must be new or empty.

    python scripts/name_id_case.py logs/stress/F41/before
    python scripts/name_id_case.py logs/stress/F41/after --older logs/stress/F41/before

Template backend only: no network and no model call. The runs, the approval and the export use a temporary folder, as
the evaluation harness does, so out/, the failure streak and the kill switch of this checkout are not touched.
"""
import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import app, config, evaluate, fetch, pipeline  # noqa: E402

CASE_DIR = "data/cases/real/2025-10-03"
INPUT = ROOT / "logs" / "stress" / "F41" / "input"
CASE_ID = "regress-name-id-3446"
HAZARD = "flood"
FIND = b'{"Id": "3446", "Name": "Gran", "WarningList": ['
PUT = b'{"Id": "3446", "Name": "Hamar", "WarningList": ['
LABEL = ("EXPERIMENT F41, not NVE's data as published: in flood.json the project team changed the display name of "
         "municipality 3446 from Gran to Hamar. Based on: ")
PURPOSE = ("The flood file names municipality 3446 'Hamar' instead of 'Gran'; the id and the three warnings stay "
           "Gran's. A name that does not belong to its id must be refused, not printed as a heading.")
RESULT_INPUTS = ("src", "context", "data", "eval/cases.json", "eval/validator_cases.json")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def differing_leaves(a, b, path=""):
    """Every value that differs between two JSON documents of the same shape."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        for k in a:
            yield from differing_leaves(a[k], b[k], f"{path}.{k}" if path else k)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from differing_leaves(x, y, f"{path}[{i}]")
    elif a != b:
        yield {"path": path, "before": a, "after": b}


def build_input() -> dict:
    """The altered copy of the case folder, and a description of the change that can be checked against the files."""
    src = ROOT / CASE_DIR
    files = {f.name: f.read_bytes() for f in sorted(src.iterdir()) if f.is_file()}
    original = files[f"{HAZARD}.json"]
    if original.count(FIND) != 1:
        sys.exit(f"STOP: expected the municipality entry once in {CASE_DIR}/{HAZARD}.json, found {original.count(FIND)}")
    files[f"{HAZARD}.json"] = original.replace(FIND, PUT)
    files["label.txt"] = (LABEL + files["label.txt"].decode("utf-8").strip() + "\n").encode("utf-8")
    if INPUT.exists():
        stored = {f.name: f.read_bytes() for f in sorted(INPUT.iterdir()) if f.is_file()}
        if stored != files:
            sys.exit(f"STOP: {INPUT.relative_to(ROOT).as_posix()} differs from a fresh build of the altered input")
    else:
        INPUT.mkdir(parents=True)
        for name, data in files.items():
            (INPUT / name).write_bytes(data)
    leaves = list(differing_leaves(json.loads(original), json.loads(files[f"{HAZARD}.json"])))
    return {"based_on": CASE_DIR, "input": INPUT.relative_to(ROOT).as_posix(),
            "file_changed": f"{HAZARD}.json", "bytes_replaced": {"at_byte": original.index(FIND), "before": FIND.decode(),
                                                                "after": PUT.decode()},
            "values_that_differ": leaves,
            "sha256": {"original": {n: sha256((src / n).read_bytes()) for n in sorted(files)},
                       "altered": {n: sha256(files[n]) for n in sorted(files)}},
            "files_identical_to_the_original": sorted(n for n in files if files[n] == (src / n).read_bytes()),
            "label_of_the_altered_input": files["label.txt"].decode("utf-8").strip()}


def judged(label_outcome: str, keep: Path) -> dict:
    """One run of the harness on the altered input, judged against the given hand-written outcome."""
    case = {"id": CASE_ID, "split": "regression", "family": "name-id",
            "provenance": "real data altered by the team (synthetic fault)", "purpose": PURPOSE,
            "input": INPUT.relative_to(ROOT).as_posix(), "expected": {"outcome": label_outcome},
            "source_window": CASE_DIR, "parent_case": "real-2025-10-03"}
    keep.mkdir(parents=True)
    return evaluate.run_case(case, "template", keep)


def headings(text: str, fmt: str) -> list[dict]:
    """The warning headings and their facts, as a reader sees them (parsed by the evaluator's own reader)."""
    return [{"municipality": b["municipality"], "hazard": b["hazard"], "highest_level": b["heading_max"],
             "days": [f"{d} {nb}/{en} ({lv})" for d, nb, en, lv in b["days"]]} for b in evaluate.shown_facts(text, fmt)]


def read_back(run: Path, want: dict) -> dict:
    """What the two rendered files of a run show, and how the evaluator's check of this checkout counts it."""
    items = json.loads((run / "items.json").read_text(encoding="utf-8"))
    out = {"items_json": [{k: it[k] for k in ("id", "municipality_id", "municipality_name", "hazard", "max_level", "days")}
                          for it in items]}
    for fmt, name in (("md", "digest.md"), ("html", "digest.html")):
        text = (run / name).read_text(encoding="utf-8")
        chk = evaluate.check_shown(text, fmt, want, items)
        out[name] = {"headings_shown": headings(text, fmt), "counts": chk["counts"], "examples": chk["examples"],
                     "facts_expected": sum(len(v) for v in want.values()),
                     "errors_total": sum(v for k, v in chk["counts"].items() if k != "correct")}
    return out


def approval_and_export(run_src: Path, approved_log: Path | None, tmp: Path) -> tuple[dict, bytes | None]:
    """The approval step and the app export on a copy of a run, in a temporary out/ and feed/ folder."""
    out_dir, feed = tmp / "out", tmp / "feed"
    run = out_dir / "run_F41_wrong_heading"
    shutil.copytree(run_src, run)
    log = json.loads((run / "log.json").read_text(encoding="utf-8"))
    old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, app.FEED_DIR, app.SCENARIOS)
    config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE = out_dir, out_dir / ".streak", tmp / "KILL"
    app.FEED_DIR, app.SCENARIOS = feed, [("name-id", log["source"], "F41", "display name of municipality 3446 changed")]
    res, approved = {"run_status_before": log.get("status"), "run_ok_before": log.get("ok")}, None
    try:
        try:
            target = pipeline.approve(run)
            text = target.read_text(encoding="utf-8")
            approved = (run / "log.json").read_bytes()
            res["approval"] = {"result": "approved", "published_file": f"published/{target.name}",
                               "headings_published": [ln for ln in text.splitlines() if ln.startswith("## ")],
                               "status_line_published": text.strip().splitlines()[-1]}
        except pipeline.Halted as e:
            published = sorted(p.name for p in (out_dir / "published").glob("*")) if (out_dir / "published").exists() else []
            res["approval"] = {"result": "halted", "message": str(e), "files_published": published}
            if approved_log is not None:  # the export of a run that was approved before the repair
                (run / "log.json").write_bytes(approved_log.read_bytes())
                res["export_uses"] = "log.json as the code before the repair left it after its approval (approved_log.json)"
        status = json.loads((run / "log.json").read_text(encoding="utf-8")).get("status")
        gen = app.export()
        doc = json.loads((gen / "name-id.json").read_text(encoding="utf-8"))
        res["export"] = {"run_status_at_export": status, "status": doc.get("status"), "reason": doc.get("reason"),
                         "warnings": [{k: w[k] for k in ("id", "municipality_id", "municipality", "hazard", "max_level")}
                                      | {"days": [f"{d['date']} {d['nb']}/{d['en']} ({d['level']})" for d in w["days"]]}
                                      for w in doc.get("warnings") or []]}
    finally:
        config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, app.FEED_DIR, app.SCENARIOS = old
    return res, approved


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()


def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path, help="new or empty folder for the record, e.g. logs/stress/F41/after")
    ap.add_argument("--older", type=Path, help="record folder of an earlier call whose run holds the wrong heading "
                                               "(its run.zip and approved_log.json are used for step 2 and 3)")
    args = ap.parse_args(argv)
    out = args.out if args.out.is_absolute() else ROOT / args.out
    if out.exists() and any(out.iterdir()):
        sys.exit(f"STOP: {out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    older = None if args.older is None else (args.older if args.older.is_absolute() else ROOT / args.older)

    meta = {"started": datetime.now().isoformat(timespec="seconds"), "git_commit": git("rev-parse", "HEAD"),
            "git_dirty": bool(git("status", "--porcelain", "--", *RESULT_INPUTS)),
            "python": platform.python_version(), "platform": platform.platform(), "backend": "template",
            "command": "python scripts/name_id_case.py " + " ".join(Path(a).as_posix() for a in (argv or sys.argv[1:]))}
    write_json(out / "input_change.json", build_input())
    want = evaluate.oracle(fetch.load_dir(INPUT))
    meta["oracle_facts"] = {k: dict(sorted(v.items())) for k, v in sorted(want.items())}

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        records = {label: judged(label, tmp / f"label_{label}") for label in ("digest", "unable_to_determine")}
        for label, rec in records.items():
            write_json(out / f"record_label_{label}.json", rec)
        run = tmp / "label_digest" / "run"
        with zipfile.ZipFile(out / "run.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:  # exact bytes of the run
            for p in sorted(run.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(run).as_posix())
        for name in ("digest.md", "digest.html"):  # the two rendered files once more, as text for reading
            (out / name).write_text((run / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        made_digest = records["digest"]["actual_outcome"] == "digest"
        shown = {"this_run": read_back(run, want) if made_digest else None}
        wrong = run if made_digest else None
        approved_log = None
        if older is not None:
            wrong = tmp / "older_run"
            with zipfile.ZipFile(older / "run.zip") as z:
                z.extractall(wrong)
            shown["older_run"] = {"from": (older / "run.zip").relative_to(ROOT).as_posix(), **read_back(wrong, want)}
            approved_log = older / "approved_log.json" if (older / "approved_log.json").exists() else None
        write_json(out / "shown_check.json", shown)
        gate = None
        if wrong is not None:
            gate, approved = approval_and_export(wrong, approved_log, tmp / "gate")
            gate["run_tried"] = "the run of this call" if wrong == run else (older / "run.zip").relative_to(ROOT).as_posix()
            if approved is not None:
                (out / "approved_log.json").write_bytes(approved)
        write_json(out / "approval_export.json", gate)
    write_json(out / "meta.json", meta)

    print(f"code {meta['git_commit'][:7]}{' with uncommitted changes' if meta['git_dirty'] else ''}; input {INPUT.relative_to(ROOT).as_posix()}")
    for label, rec in records.items():
        print(f"judged with the label '{label}': actual outcome {rec['actual_outcome']}, outcome as expected: {rec['outcome_ok']}"
              + (f"; facts {rec['fact_pairs_correct']}/{rec['fact_pairs_expected']}; digest.md {rec['shown_md']['correct']} "
                 f"correct, {rec['rendered_pairs_wrong']} wrong; digest.html {rec['shown_html']['correct']} correct, "
                 f"{sum(v for k, v in rec['shown_html'].items() if k != 'correct')} wrong" if "shown_md" in rec else "")
              + (f"; reason: {rec['error']}" if rec.get("error") else ""))
    for which, doc in shown.items():
        if doc:
            for name in ("digest.md", "digest.html"):
                d = doc[name]
                print(f"{which}, {name}: headings {[h['municipality'] + ' / ' + h['hazard'] for h in d['headings_shown']]}; "
                      f"{d['counts']['correct']} of {d['facts_expected']} facts counted correct, {d['errors_total']} errors "
                      f"{ {k: v for k, v in d['counts'].items() if k != 'correct' and v} }")
    if gate:
        print("approval:", json.dumps(gate["approval"], ensure_ascii=False))
        print("export:", json.dumps(gate["export"], ensure_ascii=False))
    print(f"WROTE {out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
