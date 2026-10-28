"""Record a reviewer's verdict on case labels in eval/reviews.json, then regenerate the case files.

  python scripts/record_review.py --by Sindre --agree real-2018-05-09 real-2019-04-27
  python scripts/record_review.py --by Sindre --agree-all --except gran-mixed-days
  python scripts/record_review.py --by Sindre --disagree gran-mixed-days --note "4 Oct should be yellow"

Only "agree" fills reviewed_by. A disagreement is kept with its note so the label can be discussed and changed by hand.
"""
import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEWS = ROOT / "eval" / "reviews.json"


def all_ids() -> list[str]:
    ids = []
    for name in ("cases.json", "validator_cases.json"):
        cases = json.loads((ROOT / "eval" / name).read_text(encoding="utf-8"))["cases"]
        ids += [c["id"] for c in cases if c.get("contract", "summary_v2") == "summary_v2"]
    return ids


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--by", required=True, help="reviewer's first name")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--agree", nargs="+", metavar="ID")
    g.add_argument("--agree-all", action="store_true")
    g.add_argument("--disagree", nargs="+", metavar="ID")
    p.add_argument("--except", dest="skip", nargs="+", default=[], metavar="ID")
    p.add_argument("--note", default="")
    a = p.parse_args(argv)
    known = all_ids()
    ids = known if a.agree_all else (a.agree or a.disagree)
    unknown = sorted(set(ids) - set(known))
    if unknown:
        sys.exit(f"unknown ids: {unknown}")
    reviews = json.loads(REVIEWS.read_text(encoding="utf-8")) if REVIEWS.exists() else {}
    verdict = "agree" if (a.agree or a.agree_all) else f"disagree ({date.today()}): {a.note or 'no note'}"
    for i in ids:
        if i not in a.skip:
            reviews.setdefault(i, {})[a.by] = verdict
    REVIEWS.write_text(json.dumps(dict(sorted(reviews.items())), ensure_ascii=False, indent=1), encoding="utf-8")
    for script in ("make_eval_cases.py", "make_validator_cases.py", "make_review_sheet.py"):
        subprocess.run([sys.executable, str(ROOT / "scripts" / script)], check=True)
    print(f"{a.by}: {len([i for i in ids if i not in a.skip])} label(s) recorded as {verdict.split(' ')[0]}")


if __name__ == "__main__":
    main()
