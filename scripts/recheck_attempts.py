"""Re-check the stored agent drafts of an evaluation with the current checker (free; no model call).

  python scripts/recheck_attempts.py eval/results/<run>      # prints and writes logs/stress/F22/recheck_<run>_<commit>.json

This answers "would the drafts the agent actually wrote pass the checker now?" It is not a re-run: the repair
attempt the agent wrote in response to the old feedback is kept as it was.
"""
import json
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hazard import normalize, validate  # noqa: E402


def item_from_dict(d: dict) -> normalize.Item:
    return normalize.Item(**{k: d[k] for k in ("id", "municipality_id", "municipality_name", "hazard", "max_level",
                                               "days", "texts", "official") if k in d})


def main(run: Path):
    z = zipfile.ZipFile(run / "cases.zip")
    names = z.namelist()
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    out = {"run": run.name, "checker_commit": commit, "cases": {}}
    before, after = Counter(), Counter()
    for n in sorted(names):
        if "/attempts/attempt_" not in n:
            continue
        case = n.split("/")[1]
        a = json.loads(z.read(n))
        if not a.get("entries"):
            continue
        items = [item_from_dict(d) for d in json.loads(z.read(f"cases/{case}/run/items.json"))]
        res = validate.validate(items, {"entries": a["entries"]})
        rec = out["cases"].setdefault(case, {})
        rec[n.rsplit("/", 1)[1]] = {"ok_then": a["ok"], "ok_now": res.ok, "problems_now": res.problems[:20]}
        before[a["ok"]] += 1
        after[res.ok] += 1
    adopt_then = sum(any(v["ok_then"] for v in c.values()) for c in out["cases"].values())
    adopt_now = sum(any(v["ok_now"] for v in c.values()) for c in out["cases"].values())
    first_now = sum(c.get("attempt_1.json", {}).get("ok_now", False) for c in out["cases"].values())
    out["summary"] = {"attempts": sum(before.values()), "attempts_ok_then": before[True], "attempts_ok_now": after[True],
                      "cases_with_agent_draft": len(out["cases"]), "cases_adoptable_then": adopt_then,
                      "cases_adoptable_now": adopt_now, "first_attempt_ok_now": first_now}
    (ROOT / "logs" / "stress" / "F22").mkdir(parents=True, exist_ok=True)
    (ROOT / "logs" / "stress" / "F22" / f"recheck_{run.name}_{commit}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
