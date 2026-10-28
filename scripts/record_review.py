"""Record a reviewer's verdict on case labels in eval/reviews.json, then regenerate the case files.

  python scripts/record_review.py --by Sindre --agree real-2018-05-09 real-2019-04-27
  python scripts/record_review.py --by Sindre --agree-all --except real-2021-05-12      # development labels only
  python scripts/record_review.py --by Sindre --disagree real-2021-05-12 --note "4 Oct should be yellow"

Each verdict stores the date and a SHA-256 of the exact label it was given for; if the label changes later, the
verdict is shown as stale and no longer counts. --agree-all covers the development split only unless --split is given.
Only "agree" fills reviewed_by; a disagreement is kept with its note (review_disputed_by) so the label can be discussed.
"""
import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hazard import review  # noqa: E402


def current_cases() -> dict[str, dict]:
    out = {}
    for name in ("cases.json", "validator_cases.json"):
        for c in json.loads((ROOT / "eval" / name).read_text(encoding="utf-8"))["cases"]:
            if c.get("contract", "summary_v2") == "summary_v2":
                out[c["id"]] = c
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--by", required=True, help="reviewer's first name")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--agree", nargs="+", metavar="ID")
    g.add_argument("--agree-all", action="store_true")
    g.add_argument("--disagree", nargs="+", metavar="ID")
    p.add_argument("--except", dest="skip", nargs="+", default=[], metavar="ID")
    p.add_argument("--split", default="dev", choices=["dev", "stress", "heldout"], help="for --agree-all")
    p.add_argument("--note", default="")
    a = p.parse_args(argv)
    if a.disagree and not a.note:
        sys.exit("a disagreement needs --note saying what is wrong")
    cases = current_cases()
    unknown = sorted(set((a.agree or a.disagree or []) + a.skip) - set(cases))
    if unknown:
        sys.exit(f"unknown ids: {unknown}")
    ids = [i for i, c in cases.items() if c.get("split", "dev") == a.split] if a.agree_all else (a.agree or a.disagree)
    ids = [i for i in ids if i not in a.skip]
    reviews = review.load()
    verdict = "agree" if (a.agree or a.agree_all) else "disagree"
    for i in ids:
        reviews.setdefault(i, {})[a.by] = {"verdict": verdict, "date": date.today().isoformat(), "note": a.note,
                                           "content_sha256": review.label_hash(cases[i])}
    review.REVIEWS.write_text(json.dumps(dict(sorted(reviews.items())), ensure_ascii=False, indent=1), encoding="utf-8")
    for script in ("make_eval_cases.py", "make_validator_cases.py", "make_review_sheet.py"):
        subprocess.run([sys.executable, str(ROOT / "scripts" / script)], check=True)
    print(f"{a.by}: {len(ids)} label(s) recorded as {verdict}")


if __name__ == "__main__":
    main()
