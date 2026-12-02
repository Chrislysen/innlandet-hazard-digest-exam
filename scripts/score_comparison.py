"""Score the blind AI-vs-template ratings once every rater is done (opens KEY.json, so run it only then).

  python scripts/score_comparison.py eval/compare/<run>      # prints and writes RESULTS.md next to the sheet

Per question: mean (or share of "yes") for the agent and the template with counts, the paired difference per warning
and rater (agent minus template), and how often the raters gave the same score.
"""
import csv
import json
import sys
from collections import defaultdict
from fractions import Fraction
from math import lcm
from pathlib import Path

QUESTIONS = ("advice", "added", "clear", "useful", "nb_en")
TESTED = ("clear", "useful")  # eval/compare/PROTOCOL.md: exact paired sign-flip test, each at p <= 0.025


def sign_flip_p(diffs: list[float], scale: int | None = None) -> float:
    """Exact two-sided paired sign-flip p-value (zeros dropped). Differences are rater means, so they are multiples
    of 1/(number of raters) and, as fractions, exact for any number of raters; scaling by the least common multiple of
    the denominators gives integers, so the null distribution is counted exactly."""
    fr = [Fraction(x).limit_denominator(10 ** 4) for x in diffs]  # undoes the float rounding of a mean such as 1/3
    scale = scale or lcm(*(f.denominator for f in fr))
    diffs = [round(f * scale) for f in fr]
    xs = [abs(x) for x in diffs if x != 0]
    if not xs:
        return 1.0
    counts = {0: 1}
    for x in xs:
        nxt = defaultdict(int)
        for total, c in counts.items():
            nxt[total + x] += c
            nxt[total - x] += c
        counts = nxt
    observed = abs(sum(diffs))
    return sum(c for total, c in counts.items() if abs(total) >= observed) / 2 ** len(xs)


def main(d: Path):
    key = json.loads((d / "KEY.json").read_text(encoding="utf-8"))
    rows = [r for r in csv.DictReader((d / "ratings.csv").open(encoding="utf-8")) if r["rater"].strip()]
    if not rows:
        sys.exit("no ratings with a rater name yet")
    score = defaultdict(lambda: defaultdict(list))   # q -> source -> values
    per = defaultdict(dict)                          # (q, warning, rater) -> source -> value
    for r in rows:
        src = "agent" if key[r["id"]]["agent"] == r["text"] else "template"
        for q in QUESTIONS:
            if r[q].strip() == "":
                continue
            v = float(r[q])
            score[q][src].append(v)
            per[(q, r["id"], r["rater"].strip())][src] = v
    raters = sorted({r["rater"].strip() for r in rows})
    L = [f"# Blind comparison results ({d.name})", "",
         f"Raters: {', '.join(raters)}. Warnings rated: {len({r['id'] for r in rows})}. Scores as on the sheet "
         "(advice 0-2, added 0/1, clear 1-5, useful 1-5, nb_en 0-2).", "",
         "| Question | Agent mean (n) | Template mean (n) | Paired diff agent - template (n pairs) | Raters agree |",
         "|---|---|---|---|---|"]
    for q in QUESTIONS:
        a, t = score[q]["agent"], score[q]["template"]
        pairs = [v["agent"] - v["template"] for v in (per[k] for k in per if k[0] == q) if len(v) == 2]
        agree_n = agree = 0
        if len(raters) > 1:
            by_item = defaultdict(dict)
            for (qq, wid, rater), v in per.items():
                if qq == q:
                    for src, val in v.items():
                        by_item[(wid, src)][rater] = val
            for vals in by_item.values():
                if len(vals) > 1:
                    agree_n += 1
                    agree += len(set(vals.values())) == 1
        m = lambda xs: f"{sum(xs) / len(xs):.2f} ({len(xs)})" if xs else "–"
        L.append(f"| {q} | {m(a)} | {m(t)} | {m(pairs)} | " + (f"{agree}/{agree_n}" if agree_n else "–") + " |")
    L += ["", "For `added`, the mean is the share of texts that added something (lower is better).", "",
          "Paired test per warning (difference agent - template, averaged over raters; ties dropped):", ""]
    for q in TESTED:
        by_w = defaultdict(list)
        for (qq, wid, _), v in per.items():
            if qq == q and len(v) == 2:
                by_w[wid].append(v["agent"] - v["template"])
        diffs = [sum(v) / len(v) for v in by_w.values()]
        nz = [x for x in diffs if abs(x) > 1e-9]
        L.append(f"- `{q}`: {len(diffs)} warnings, agent higher in {sum(x > 0 for x in nz)}, template higher in "
                 f"{sum(x < 0 for x in nz)}, tied {len(diffs) - len(nz)}; exact sign-flip p = {sign_flip_p(diffs):.4f}")
    (d / "RESULTS.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
