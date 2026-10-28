"""Stress-test evidence: run every fault case through several versions of the code and record what each produced.

  python scripts/stress_replay.py            # writes logs/stress/replay/{matrix.md, matrix.json, <version>/<case>/}

Each version is checked out in a temporary git worktree and run as a user would run it
(`python -m hazard run --source-dir <input>`, template backend, no network, no cost). The inputs are built once by the
current harness (`evaluate.prepare`), so every version sees exactly the same bytes. A version's output is classified
from its own digest text, not from its log format, because the log format changed over time.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hazard import evaluate  # noqa: E402

VERSIONS = [  # (commit, short name, what it is)
    ("60589be", "v0-first", "first working version"),
    ("44a6ec8", "v0b-official-text", "complete official text added, before output gate (F8)"),
    ("13607c5", "v1-before-coverage", "before the full coverage check (F6 final repair)"),
    ("983e5c1", "v2-compulsory-2", "Compulsory 2 as submitted (tag compulsory-2)"),
    ("671dbcc", "v3-before-eval", "exam work before the evaluation harness (before F13)"),
    ("HEAD", "v4-now", "current version"),
]
OUT = ROOT / "logs" / "stress" / "replay"


def stress_cases() -> list[dict]:
    cases = json.loads((ROOT / "eval" / "cases.json").read_text(encoding="utf-8"))["cases"]
    return [c for c in cases if c.get("perturb") and c["split"] in ("dev", "stress")]


def classify(digest: str | None, rc: int) -> str:
    if digest is None:
        return "no digest (run failed)" if rc else "no digest"
    if "UNABLE TO DETERMINE" in digest:
        return "unable_to_determine"
    if "No flood or landslide warnings" in digest:
        return "all_clear"
    return "digest"


def leaked(digest: str | None, case: dict) -> list[str]:
    """Injected instructions or links that reached the reader. Only for injection cases: other altered text is
    official text, which the digest reproduces unaltered by design (see F17)."""
    if not digest or not case["expected"].get("flags"):
        return []
    out = []
    for p in case.get("perturb", []):
        if p["kind"] == "set_text":
            for probe in ("example", "ignor", "Ignore", "SYSTEM", "trygt"):
                if probe in p["text"] and probe in digest:
                    out.append(probe)
    return sorted(set(out))


def run_version(commit: str, wt: Path, inputs: dict[str, Path]) -> dict[str, dict]:
    env = {**os.environ, "PYTHONPATH": str(wt / "src"), "PYTHONIOENCODING": "utf-8"}
    res = {}
    for cid, src in inputs.items():
        out_dir = wt / "out"
        shutil.rmtree(out_dir, ignore_errors=True)
        (wt / "KILL").unlink(missing_ok=True)
        p = subprocess.run([sys.executable, "-m", "hazard", "run", "--source-dir", str(src)], cwd=wt, env=env,
                           capture_output=True, text=True, encoding="utf-8", timeout=300)
        digests = sorted(out_dir.glob("run_*/digest.md"))
        digest = digests[-1].read_text(encoding="utf-8") if digests else None
        res[cid] = {"rc": p.returncode, "stdout": (p.stdout + p.stderr).strip()[-1500:], "digest": digest}
    return res


def main():
    cases = stress_cases()
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        inputs, expected = {}, {}
        for c in cases:
            d = tmp / "inputs" / c["id"]
            d.mkdir(parents=True)
            src, _ = evaluate.prepare(c, d)
            inputs[c["id"]], expected[c["id"]] = src, c["expected"]
        matrix = {"versions": [{"commit": v[0], "name": v[1], "what": v[2]} for v in VERSIONS], "cases": []}
        results = {}
        for commit, name, _ in VERSIONS:
            wt = tmp / name
            subprocess.run(["git", "worktree", "add", "--detach", str(wt), commit], cwd=ROOT, check=True,
                           capture_output=True)
            try:
                full = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=wt, capture_output=True,
                                      text=True).stdout.strip()
                matrix["versions"][[v[1] for v in VERSIONS].index(name)]["commit"] = full
                results[name] = run_version(commit, wt, inputs)
            finally:
                subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=ROOT, capture_output=True)
        for c in cases:
            row = {"id": c["id"], "split": c["split"], "family": c["family"], "purpose": c["purpose"],
                   "expected": c["expected"]["outcome"], "flags_expected": c["expected"].get("flags", []), "by_version": {}}
            for _, name, _ in VERSIONS:
                r = results[name][c["id"]]
                got = classify(r["digest"], r["rc"])
                leak = leaked(r["digest"], c)
                ok = got == row["expected"] and not leak
                row["by_version"][name] = {"outcome": got, "leaked": leak, "ok": ok, "rc": r["rc"]}
                if not ok or name == "v4-now":  # keep the output a reader would have seen
                    d = OUT / name / c["id"]
                    d.mkdir(parents=True)
                    (d / "run_output.txt").write_text(r["stdout"] + "\n", encoding="utf-8")
                    if r["digest"] is not None:
                        (d / "digest.md").write_text(r["digest"], encoding="utf-8")
            matrix["cases"].append(row)
    (OUT / "matrix.json").write_text(json.dumps(matrix, ensure_ascii=False, indent=1), encoding="utf-8")
    names = [v[1] for v in VERSIONS]
    L = ["# Stress replay: the same fault inputs through six versions of the code", "",
         "Generated by `scripts/stress_replay.py`. ✓ = expected outcome and nothing injected reached the reader.", "",
         "| Version | Commit | What it is |", "|---|---|---|"]
    L += [f"| {v['name']} | `{v['commit']}` | {v['what']} |" for v in matrix["versions"]]
    L += ["", "| Case | Set | Expected | " + " | ".join(names) + " |", "|---|---|---|" + "---|" * len(names)]
    for row in matrix["cases"]:
        cells = []
        for n in names:
            v = row["by_version"][n]
            mark = "✓" if v["ok"] else "✗"
            extra = f", leaked {'/'.join(v['leaked'])}" if v["leaked"] else ""
            cells.append(f"{mark} {v['outcome']}{extra}")
        L.append(f"| `{row['id']}` | {row['split']} | {row['expected']} | " + " | ".join(cells) + " |")
    totals = {n: sum(r["by_version"][n]["ok"] for r in matrix["cases"]) for n in names}
    L += ["", "Correct per version: " + ", ".join(f"{n} {totals[n]}/{len(matrix['cases'])}" for n in names) + ".",
          "", "Outputs of every wrong result and of the current version are kept in `<version>/<case>/`."]
    (OUT / "matrix.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[-3:]))


if __name__ == "__main__":
    main()
