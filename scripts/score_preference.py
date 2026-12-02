"""Score the quick preference test (eval/preference/PROTOCOL.md) from the exported Google Forms answers.

  python scripts/score_preference.py eval/preference/<run> [responses.csv]     # default: responses.csv in that folder

Opens KEY.json (which of A/B is the AI's), so run it only when the answers are in. Writes RESULTS.md and results.json in
the folder. The CSV is Google Forms' export: a timestamp column ("Tidsmerke" or "Timestamp"), then one column per question
with the question title as header; the example columns are found by "Varsel <number>" in the header. Answers are A, B,
"Like gode" or empty (case and surrounding spaces ignored); anything else stops the run with the row and column, and
nothing is written. The sign test is exact, counted with integers; the free-text answers are counted, never printed.
"""
import csv
import hashlib
import io
import json
import re
import sys
from fractions import Fraction
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "eval" / "preference" / "PROTOCOL.md"
ALPHA = Fraction(1, 20)
MIN_LEANING = 6   # below this the two-sided test cannot reach 0.05 (6 against 0 gives 1/32)
TIE = "like gode"
LIMITS = [
    "Preference is not correctness. Respondents do not compare a summary with NVE's text; whether AI summaries change "
    "NVE's meaning is tested elsewhere (ST3, ST4, ST5).",
    "The template sentence is the same in every example, so it can be recognised after the first one.",
    "Six examples from one stored run, and respondents the authors know: a small convenience sample.",
]


def sign_test_p(a: int, b: int) -> Fraction:
    """Exact two-sided sign test for a against b (ties already left out): twice the smaller tail of Binomial(a+b, 1/2),
    at most 1. Integers only until the end."""
    m = a + b
    return min(Fraction(1), Fraction(2 * sum(comb(m, i) for i in range(min(a, b) + 1)), 2 ** m))


def read_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    """(header, data rows). Comma or semicolon: the header line decides, ignoring what is inside quotes (a title such as
    "Hvilken er best, A eller B?" holds a comma but never a semicolon)."""
    text = path.read_text(encoding="utf-8-sig")
    first = text.split("\n", 1)[0]
    delim = ";" if ";" in re.sub(r'"[^"]*"', "", first) else ","
    rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=delim) if any(c.strip() for c in r)]
    if not rows:
        sys.exit(f"{path.name} is empty")
    return [c.strip() for c in rows[0]], rows[1:]


def example_columns(header: list[str], numbers: list[int]) -> dict[int, int]:
    """example number -> column index. A missing, duplicated or unknown example column is an error."""
    found: dict[int, list[int]] = {}
    for i, h in enumerate(header):
        m = re.search(r"Varsel\s+(\d+)", h, re.I)
        if m:
            found.setdefault(int(m.group(1)), []).append(i)
    for num, cols in found.items():
        if len(cols) > 1:
            sys.exit(f"error: the example column 'Varsel {num}' appears {len(cols)} times in the header")
    missing = [n for n in numbers if n not in found]
    if missing:
        sys.exit("error: no column for " + ", ".join(f"'Varsel {n}'" for n in missing) + " in the header")
    extra = sorted(set(found) - set(numbers))
    if extra:
        sys.exit("error: the header has a column for " + ", ".join(f"'Varsel {n}'" for n in extra)
                 + ", which KEY.json does not have")
    return {n: found[n][0] for n in numbers}


def score(folder: Path, responses: Path) -> dict | None:
    key = json.loads((folder / "KEY.json").read_text(encoding="utf-8"))
    numbers = sorted(int(k[1:]) for k in key)
    header, rows = read_rows(responses)
    cols = example_columns(header, numbers)
    answers = []   # per respondent: {example number: "A" | "B" | "T" (like gode) | None}
    for r_no, row in enumerate(rows, start=2):   # row 1 is the header, as in a spreadsheet
        one = {}
        for n, c in cols.items():
            raw = row[c].strip() if c < len(row) else ""
            v = raw.casefold()
            if v not in ("a", "b", TIE, ""):
                sys.exit(f"error: row {r_no}, column '{header[c]}': '{raw}' is not A, B, Like gode or empty")
            one[n] = None if v == "" else "T" if v == TIE else v.upper()
        answers.append(one)
    if not any(v is not None for one in answers for v in one.values()):
        return None
    other = [i for i in range(1, len(header)) if i not in cols.values()]   # after the timestamp: the free-text question
    free = sum(any(i < len(r) and r[i].strip() for i in other) for r in rows)

    per_example, lean = [], {"ai": 0, "template": 0, "neither": 0}
    for n in numbers:
        ai_is = key[f"V{n}"]["agent"]
        votes = [one[n] for one in answers]
        per_example.append({"example": n, "case": key[f"V{n}"]["case"], "item": key[f"V{n}"]["item"],
                            "ai": votes.count(ai_is), "template": votes.count("B" if ai_is == "A" else "A"),
                            "like_gode": votes.count("T"), "no_answer": votes.count(None)})
    for one in answers:
        d = sum((v == key[f"V{n}"]["agent"]) - (v in ("A", "B") and v != key[f"V{n}"]["agent"])
                for n, v in one.items())
        lean["ai" if d > 0 else "template" if d < 0 else "neither"] += 1
    m = lean["ai"] + lean["template"]
    p = sign_test_p(lean["ai"], lean["template"]) if m >= MIN_LEANING else None
    if p is not None and p <= ALPHA and lean["ai"] > lean["template"]:
        verdict = "AI version preferred"
    elif p is not None and p <= ALPHA and lean["template"] > lean["ai"]:
        verdict = "Template version preferred"
    else:
        verdict = "no clear preference"
    plan = folder / "plan.json"
    planned = json.loads(plan.read_text(encoding="utf-8")).get("protocol_sha256") if plan.exists() else None
    now = hashlib.sha256(PROTOCOL.read_bytes()).hexdigest() if PROTOCOL.exists() else None
    return {"folder": folder.name, "respondents": len(rows), "examples": per_example,
            "totals": {k: sum(e[k] for e in per_example) for k in ("ai", "template", "like_gode", "no_answer")},
            "lean": lean,
            "sign_test": {"leaning_respondents": m, "tested": p is not None,
                          "p_value": float(p) if p is not None else None,
                          "p_fraction": f"{p.numerator}/{p.denominator}" if p is not None else None},
            "verdict": verdict, "protocol_sha256_in_plan": planned, "protocol_sha256_now": now,
            "protocol_unchanged": None if planned is None or now is None else planned == now,
            "free_text_answers": free}


def results_md(r: dict) -> str:
    L = [f"# Quick preference test, results ({r['folder']})", "",
         f"Respondents: {r['respondents']}. Protocol: `eval/preference/PROTOCOL.md`.", "",
         "| Example | Warning | AI's version | Template's version | Like gode | No answer |", "|---|---|---|---|---|---|"]
    L += [f"| {e['example']} | {e['item']} | {e['ai']} | {e['template']} | {e['like_gode']} | {e['no_answer']} |"
          for e in r["examples"]]
    t = r["totals"]
    L += [f"| Total | | {t['ai']} | {t['template']} | {t['like_gode']} | {t['no_answer']} |", "",
          "Respondents by what they chose (examples with the AI's version minus examples with the template's):", "",
          f"- Lean to the AI's version: {r['lean']['ai']}",
          f"- Lean to the template's version: {r['lean']['template']}",
          f"- Neither (difference zero, left out of the test): {r['lean']['neither']}", ""]
    s = r["sign_test"]
    if s["tested"]:
        L.append(f"Exact two-sided sign test over the {s['leaning_respondents']} respondents who lean one way or the other: "
                 f"p = {s['p_value']:.4f} ({s['p_fraction']}).")
    else:
        L.append(f"Not tested: {s['leaning_respondents']} respondents lean one way or the other, fewer than {MIN_LEANING}, "
                 "so the test cannot reach 0.05. The counts above are the result.")
    L += ["", f"**Verdict: {r['verdict']}.**", ""]
    if r["protocol_unchanged"] is None:
        L.append("Protocol file: not compared (plan.json or the protocol file is missing).")
    elif r["protocol_unchanged"]:
        L.append("Protocol file: its SHA-256 equals the one in plan.json.")
    else:
        L.append("Protocol file: its SHA-256 differs from the one in plan.json. The change must be named when the result "
                 "is reported.")
    L += ["", f"Respondents who wrote a free-text answer: {r['free_text_answers']} (not printed here).", "",
          "Limits:", ""] + [f"- {x}" for x in LIMITS]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or len(args) > 2:
        sys.exit("usage: python scripts/score_preference.py eval/preference/<run> [responses.csv]")
    folder = Path(args[0])
    responses = Path(args[1]) if len(args) > 1 else folder / "responses.csv"
    for need in (folder / "KEY.json", responses):
        if not need.is_file():
            sys.exit(f"error: {need} not found")
    r = score(folder, responses)
    if r is None:
        print("No answers yet")
        return 0
    text = results_md(r)
    (folder / "RESULTS.md").write_text(text, encoding="utf-8", newline="\n")
    (folder / "results.json").write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
