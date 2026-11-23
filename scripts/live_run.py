"""One unattended live run for the scheduled workflow (.github/workflows/live.yml).

It calls pipeline.run("template") against the live NVE API: the same code path as `python -m hazard run`. It never
approves anything and never uses the AI backend. Afterwards it writes a small record JSON (--record) and, when the
environment variable GITHUB_STEP_SUMMARY is set, appends a readable block to it.

Exit code 0 means the pipeline behaved as designed. That includes "unable to determine", a failed run and a run
that the kill switch halted: those are correct behaviour and are reported in the record, not hidden. A non-zero exit
code means the harness itself crashed (3).

  --simulate-outage  point the fetch at an address nothing listens on (127.0.0.1:9), so the real fetch code fails
                     after its normal retries without any request leaving the machine. Production code is untouched;
                     only config.API_BASE is replaced for this process.
  --reset-kill       the human reset: delete the KILL file and the failure streak, then run.

Standard library only.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import config, pipeline  # noqa: E402

UNREACHABLE_API = "http://127.0.0.1:9/outage/{hazard}/{start}/{end}"  # port 9 (discard): nothing listens there


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=20)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return os.environ.get("GITHUB_SHA", "unknown")


def workflow_run_url() -> str | None:
    server, repo, run_id = (os.environ.get(k) for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
    return f"{server}/{repo}/actions/runs/{run_id}" if server and repo and run_id else None


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetched_inputs(today: date, since: float) -> dict[str, str]:
    """SHA-256 of the raw payloads this run saved (fetch.fetch_all keeps them in config.RAW_DIR/<today>/).
    Files older than the start of this run are ignored, so a leftover from an earlier run is never reported."""
    folder = config.RAW_DIR / today.isoformat()
    if not folder.is_dir():
        return {}
    return {f.name: sha256(f) for f in sorted(folder.glob("*.json")) if f.stat().st_mtime >= since - 1}


def reset_kill_switch() -> None:
    """What a person does by hand: delete the KILL file and the failure streak."""
    for f in (config.KILL_FILE, config.FAILURE_STREAK_FILE):
        if f.exists():
            f.unlink()


def execute(simulate_outage: bool = False, reset_kill: bool = False, today: date | None = None) -> dict:
    """Run once and return the record. `today` exists only so tests can use a saved window."""
    started = datetime.now(timezone.utc)
    day = today or date.today()
    t0 = time.monotonic()
    streak_before = pipeline._streak()
    kill_before = config.KILL_FILE.exists()
    if reset_kill:
        reset_kill_switch()
    config.OUT_DIR.mkdir(parents=True, exist_ok=True)
    known = {p.name for p in config.OUT_DIR.glob("run_*")}
    saved_api = config.API_BASE
    if simulate_outage:
        config.API_BASE = UNREACHABLE_API
    outcome_exc = None
    try:
        pipeline.run("template", None, day)            # live, template backend, stops at the human gate
    except pipeline.Halted as e:
        outcome_exc = ("halted", str(e))
    except Exception as e:                              # a failed run is logged by the pipeline itself
        outcome_exc = ("pipeline_error", str(e))
    finally:
        config.API_BASE = saved_api

    new = sorted(p for p in config.OUT_DIR.glob("run_*") if p.name not in known)
    log = {}
    run_dir = new[-1] if new else None
    if run_dir is not None and (run_dir / "log.json").exists():
        log = json.loads((run_dir / "log.json").read_text(encoding="utf-8"))
    if outcome_exc and outcome_exc[0] == "halted":
        outcome, status, error = "halted", "halted", outcome_exc[1]
    elif log:
        outcome, status, error = log.get("outcome", "unknown"), log.get("status", "unknown"), log.get("error")
    else:                                               # neither a halt nor a run folder: the harness cannot explain it
        raise RuntimeError(f"pipeline stopped without a run folder or a halt: {outcome_exc}")
    items = None
    if run_dir is not None and (run_dir / "items.json").exists():
        items = len(json.loads((run_dir / "items.json").read_text(encoding="utf-8")))
    if not config.FAILURE_STREAK_FILE.exists():         # keep a state file so the workflow cache always has one
        pipeline._set_streak(pipeline._streak())
    return {
        "schema": 1,
        "time_utc": started.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "git_commit": git_commit(),
        "workflow_run_url": workflow_run_url(),
        "backend": "template",
        "simulate_outage": simulate_outage,
        "reset_kill": reset_kill,
        "outcome": outcome,                             # digest | all_clear | unable_to_determine | failed | halted
        "items": items,                                 # null when no run reached the point of knowing
        "covered_days": log.get("covered_days", []),
        "run_status": status,                           # pending_approval | failed | halted
        "approved": status == "approved",               # always false: the harness never approves
        "error": error,
        "run_folder": run_dir.name if run_dir else None,
        "duration_s": round(time.monotonic() - t0, 2),
        "failure_streak_before": streak_before,
        "failure_streak_after": pipeline._streak(),
        "kill_file_exists_before": kill_before,
        "kill_file_exists": config.KILL_FILE.exists(),
        "input_sha256": fetched_inputs(day, started.timestamp()),
    }


def summary_block(r: dict) -> str:
    kill = lambda b: "ENGAGED" if b else "off"  # noqa: E731
    rows = [
        ("Time (UTC)", r["time_utc"]),
        ("Commit", f"`{r['git_commit'][:10]}`"),
        ("Outcome", f"**{r['outcome']}**"),
        ("Run status", r["run_status"] + " (nothing is approved or published by this workflow)"),
        ("Items", "not determined" if r["items"] is None else r["items"]),
        ("Covered days", ", ".join(r["covered_days"]) or "none"),
        ("Failure streak", f"{r['failure_streak_before']} -> {r['failure_streak_after']}"),
        ("KILL file", f"{kill(r['kill_file_exists_before'])} -> {kill(r['kill_file_exists'])}"),
        ("Simulated outage", "yes" if r["simulate_outage"] else "no"),
        ("Human reset", "yes" if r["reset_kill"] else "no"),
        ("Duration", f"{r['duration_s']} s"),
    ]
    if r["error"]:
        rows.append(("Reason", str(r["error"]).replace("|", "/").replace("\n", " ")[:300]))
    if r["input_sha256"]:
        rows.append(("Input SHA-256", "<br>".join(f"{k}: `{v[:16]}...`" for k, v in r["input_sha256"].items())))
    return "### Live run\n\n| | |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in rows) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--record", type=Path, required=True, help="where to write the record JSON")
    p.add_argument("--simulate-outage", action="store_true", help="make the fetch fail without network")
    p.add_argument("--reset-kill", action="store_true", help="human reset: delete KILL and the failure streak first")
    args = p.parse_args(argv)
    try:
        record = execute(args.simulate_outage, args.reset_kill)
        args.record.parent.mkdir(parents=True, exist_ok=True)
        args.record.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps(record, ensure_ascii=False, indent=1))
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(summary_block(record) + "\n")
    except Exception:                                   # harness crash: the only non-zero exit
        traceback.print_exc()
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
