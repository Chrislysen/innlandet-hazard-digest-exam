"""Collect the evidence of the scheduled live runs into logs/live/ so a person can commit it.

Uses the GitHub CLI (`gh run list`, `gh run download`) for the workflow live.yml and writes
  logs/live/runs.json   one entry per completed run: the record written by scripts/live_run.py plus run metadata
  logs/live/README.md   a table: date, outcome, items, streak, kill state, run URL

Needs `gh` logged in with read access to the repository. Standard library only. Re-running it rewrites both files
from the runs GitHub still has (artifacts are kept for 90 days).

  python scripts/collect_live_runs.py [--branch BRANCH] [--limit 100] [--workflow live.yml]
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "live"


def gh(*args: str, cwd: Path = ROOT) -> str:
    out = subprocess.run(["gh", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {out.stderr.strip()[:300]}")
    return out.stdout


def list_runs(workflow: str, branch: str | None, limit: int) -> list[dict]:
    args = ["run", "list", "--workflow", workflow, "--limit", str(limit), "--json",
            "databaseId,status,conclusion,event,headBranch,headSha,createdAt,url,displayTitle"]
    if branch:
        args += ["--branch", branch]
    return json.loads(gh(*args))


def read_record(run_id: int) -> dict | None:
    """The record JSON from the run's artifact, or None when the run produced none."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            gh("run", "download", str(run_id), "--name", f"live-run-{run_id}", "--dir", tmp)
        except RuntimeError:
            return None
        found = sorted(Path(tmp).rglob("live_record.json"))
        return json.loads(found[0].read_text(encoding="utf-8")) if found else None


def collect(workflow: str, branch: str | None, limit: int) -> list[dict]:
    entries = []
    for run in sorted(list_runs(workflow, branch, limit), key=lambda r: r["createdAt"]):
        if run["status"] != "completed":
            continue
        entries.append({"run_id": run["databaseId"], "run_url": run["url"], "event": run["event"],
                        "branch": run["headBranch"], "created_at": run["createdAt"],
                        "conclusion": run["conclusion"], "record": read_record(run["databaseId"])})
    return entries


def kill_text(r: dict) -> str:
    before, after = r["kill_file_exists_before"], r["kill_file_exists"]
    if before == after:
        return "ENGAGED" if after else "off"
    return "off -> ENGAGED" if after else "ENGAGED -> off"


def table(entries: list[dict]) -> str:
    rows = ["| Date (UTC) | Trigger | Outcome | Items | Streak | KILL | Notes | Run |", "|---|---|---|---|---|---|---|---|"]
    for e in entries:
        r, url = e["record"], f"[{e['run_id']}]({e['run_url']})"
        if r is None:
            rows.append(f"| {e['created_at'][:10]} | {e['event']} | no record ({e['conclusion']}) | | | | "
                        f"the harness did not finish | {url} |")
            continue
        notes = [n for n, on in (("simulated outage", r["simulate_outage"]), ("human reset", r["reset_kill"])) if on]
        rows.append(f"| {r['time_utc'][:16].replace('T', ' ')} | {e['event']} | {r['outcome']} | "
                    f"{'n/a' if r['items'] is None else r['items']} | "
                    f"{r['failure_streak_before']} -> {r['failure_streak_after']} | {kill_text(r)} | "
                    f"{', '.join(notes)} | {url} |")
    return "\n".join(rows)


def readme(entries: list[dict], workflow: str, branch: str | None) -> str:
    scope = f"branch `{branch}`" if branch else "all branches"
    return "\n".join([
        "# Live runs",
        "",
        "Unattended runs of the pipeline against the live NVE API (template backend, up to the human gate). The workflow file names two daily slots, 05:17 and 14:23 UTC. Both have been on `main` only since 2 Dec 2026; until then one slot was in force, so the eight scheduled runs below (one a day, 24 Nov to 1 Dec) ran the code of 24 Nov and started 9 to 19 hours after that slot (F38 in `logs/failures.md`).",
        f"Written by `scripts/collect_live_runs.py` from the GitHub Actions runs of `.github/workflows/{workflow}` "
        f"({scope}); the full records are in `runs.json`. Nothing in these runs was approved or published.",
        "",
        "Streak is the number of failed runs in a row before and after the run. `ENGAGED` means the KILL file existed: "
        "a run that finds it is halted without fetching (outcome `halted`). Runs marked simulated outage fetch from an "
        "unreachable address on purpose, to show the kill switch. Outcome `unable_to_determine` is the correct result "
        "when the data cannot be fetched or is incomplete; it is not an all-clear. Trigger `schedule` is a run started by the schedule, "
        "`workflow_dispatch` a person starting it; `push` runs are the demonstration before the workflow was on the "
        "default branch, where dispatch is not possible.",
        "",
        table(entries) if entries else "No completed runs found.",
        "",
    ])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--workflow", default="live.yml")
    p.add_argument("--branch", help="only runs of this branch (default: all)")
    p.add_argument("--limit", type=int, default=100)
    args = p.parse_args(argv)
    entries = collect(args.workflow, args.branch, args.limit)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "runs.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT / "README.md").write_text(readme(entries, args.workflow, args.branch), encoding="utf-8")
    print(f"wrote {len(entries)} runs to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
