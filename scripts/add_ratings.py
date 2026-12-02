"""Merge the answers returned by raters (the CSV from rate.html, or the same text pasted into a .txt file) into ratings.csv.

  python scripts/add_ratings.py eval/compare/<run> returned1.csv [returned2.csv ...] [--replace]

Each file is checked first: the header is exactly that of ratings.csv; every (id, text) pair of the sheet appears once
and no other; one rater code only; values are integers in range (advice 0-2, added 0-1, clear 1-5, useful 1-5, nb_en
0-2), empty allowed and counted. If any file fails nothing is written. Then ratings.csv becomes the header plus the rows
of all raters (the empty rows without a rater that make_comparison_sheet wrote are dropped). A rater code that is
already present is refused unless --replace is given. Never opens KEY.json: the sheet's pairs come from ratings.csv.
"""
import argparse
import csv
import io
import os
import re
import sys
from pathlib import Path

HEADER = ["id", "text", "rater", "advice", "added", "clear", "useful", "nb_en", "note"]
RANGES = {"advice": (0, 2), "added": (0, 1), "clear": (1, 5), "useful": (1, 5), "nb_en": (0, 2)}


def read_rows(path: Path) -> list[list[str]]:
    """Rows of a CSV or pasted-text file; a BOM, trailing blank lines and Windows or Unix line ends are tolerated."""
    text = path.read_text(encoding="utf-8-sig")
    return [r for r in csv.reader(io.StringIO(text, newline="")) if r]


def check_file(path: Path, pairs: set) -> tuple[str, list[dict], list[str]]:
    """(rater, rows, problems) for one returned file."""
    try:
        rows = read_rows(path)
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        return "", [], [f"cannot read the file: {e}"]
    if not rows or [c.strip() for c in rows[0]] != HEADER:
        return "", [], [f"header is not exactly {','.join(HEADER)}"]
    bad, out, seen, raters = [], [], set(), set()
    for n, r in enumerate(rows[1:], 2):
        if len(r) != len(HEADER):
            bad.append(f"line {n}: {len(r)} columns instead of {len(HEADER)}")
            continue
        row = dict(zip(HEADER, r))
        row = {k: (v.strip() if k != "note" else v) for k, v in row.items()}
        pair = (row["id"], row["text"])
        if pair not in pairs:
            bad.append(f"line {n}: unknown id/text {pair[0]!r}/{pair[1]!r}")
        elif pair in seen:
            bad.append(f"line {n}: {pair[0]} {pair[1]} appears more than once")
        seen.add(pair)
        raters.add(row["rater"])
        for q, (lo, hi) in RANGES.items():
            v = row[q]
            if v and not (re.fullmatch(r"[0-9]+", v) and lo <= int(v) <= hi):
                bad.append(f"line {n}: {q} = {v!r} is not an integer from {lo} to {hi}")
        out.append(row)
    if missing := sorted(pairs - seen):
        bad.append("missing " + ", ".join(f"{i} {t}" for i, t in missing[:6]) + (" ..." if len(missing) > 6 else "")
                   + f" ({len(missing)} of {len(pairs)} pairs)")
    if len(raters) != 1 or "" in raters:
        bad.append("expected exactly one rater code in the file, found " + (", ".join(sorted(map(repr, raters))) or "none"))
    return (next(iter(raters)) if len(raters) == 1 else ""), out, bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path, help="eval/compare/<run>")
    ap.add_argument("files", type=Path, nargs="+")
    ap.add_argument("--replace", action="store_true", help="replace the rows of a rater code already present")
    a = ap.parse_args(argv)
    ratings = a.run / "ratings.csv"
    have = read_rows(ratings)
    if not have or have[0] != HEADER:
        sys.exit(f"{ratings}: header is not exactly {','.join(HEADER)}")
    old = [dict(zip(HEADER, r)) for r in have[1:] if len(r) == len(HEADER)]
    pairs = {(r["id"], r["text"]) for r in old}
    kept = [r for r in old if r["rater"].strip()]
    present = {r["rater"].strip().casefold() for r in kept}
    new, problems = {}, []
    for f in a.files:
        rater, rows, bad = check_file(f, pairs)
        if not bad:
            if rater.casefold() in new:
                bad.append(f"rater {rater} is also in an earlier file of this call")
            elif rater.casefold() in present and not a.replace:
                bad.append(f"rater {rater} is already in ratings.csv (use --replace to replace)")
        problems += [f"{f}: {b}" for b in bad]
        if not bad:
            new[rater.casefold()] = (rater, rows)
    if problems:
        sys.exit("nothing written:\n" + "\n".join(problems))
    kept = [r for r in kept if r["rater"].strip().casefold() not in new]
    allrows = kept + [r for _, rows in new.values() for r in rows]
    tmp = ratings.with_name(ratings.name + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        w.writerows(allrows)
    os.replace(tmp, ratings)
    for rater in sorted({r["rater"].strip() for r in allrows}):
        mine = [r for r in allrows if r["rater"].strip() == rater]
        filled = sum(1 for r in mine for q in RANGES if r[q].strip())
        print(f"{rater}: {filled} of {len(mine) * len(RANGES)} answers filled in" + (" (new)" if rater.casefold() in new else ""))
    print(f"wrote {ratings}: {len({r['rater'].strip() for r in allrows})} raters, {len(allrows)} rows")


if __name__ == "__main__":
    main()
