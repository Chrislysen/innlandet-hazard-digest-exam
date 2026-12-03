"""Score the quick preference test (eval/preference/PROTOCOL.md) from the exported Google Forms answers.

  python scripts/score_preference.py eval/preference/<run> [responses.csv]     # default: responses.csv in that folder
  python scripts/score_preference.py --counts eval/preference/<run>/respondent_counts.csv

Opens KEY.json (which of A/B is the AI's), so run it only when the answers are in. Writes RESULTS.md, results.json and
respondent_counts.csv in the folder. The CSV is Google Forms' export: a timestamp column ("Tidsmerke" or "Timestamp"),
then one column per question with the question title as header; the example columns are found by "Varsel <number>" in the
header. Answers are A, B, "Like gode" or empty (case and surrounding spaces ignored); anything else stops the run with the
row and column, and nothing is written. The sign test is exact, counted with integers; the free-text answers are counted,
never printed.

respondent_counts.csv has one line per respondent: in how many examples that respondent chose the AI's version, the
template's version, "Like gode", or gave no answer. It holds no time, no free text and no single choice, and its lines are
sorted by the counts, not in the order the answers arrived. With --counts the totals, the number of respondents who lean
each way, the sign test and the verdict are computed again from such a file alone, without KEY.json and without the
answers, and compared with results.json if that file is in the same folder (exit code 1 if they differ). Nothing is
written. The counts in the file are already scored: they cannot be checked against the answers without the key.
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
COUNT_FIELDS = ("ai", "template", "like_gode", "no_answer")
COUNTS_NAME = "respondent_counts.csv"
USAGE = ("usage: python scripts/score_preference.py eval/preference/<run> [responses.csv]\n"
         "       python scripts/score_preference.py --counts eval/preference/<run>/respondent_counts.csv")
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


def read_answers(folder: Path, responses: Path):
    """(key, example numbers, header, data rows, example columns, answers) from KEY.json and the exported answers.
    An answer that is not A, B, Like gode or empty stops the run."""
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
    return key, numbers, header, rows, cols, answers


def sign_and_verdict(lean: dict) -> tuple[dict, str]:
    """(sign test, verdict) from the number of respondents who lean to the AI's version, to the template's, or neither,
    by the reading rule fixed in the protocol."""
    m = lean["ai"] + lean["template"]
    p = sign_test_p(lean["ai"], lean["template"]) if m >= MIN_LEANING else None
    if p is not None and p <= ALPHA and lean["ai"] > lean["template"]:
        verdict = "AI version preferred"
    elif p is not None and p <= ALPHA and lean["template"] > lean["ai"]:
        verdict = "Template version preferred"
    else:
        verdict = "no clear preference"
    return ({"leaning_respondents": m, "tested": p is not None,
             "p_value": float(p) if p is not None else None,
             "p_fraction": f"{p.numerator}/{p.denominator}" if p is not None else None}, verdict)


def score(folder: Path, responses: Path) -> dict | None:
    key, numbers, header, rows, cols, answers = read_answers(folder, responses)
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
    sign, verdict = sign_and_verdict(lean)
    plan = folder / "plan.json"
    planned = json.loads(plan.read_text(encoding="utf-8")).get("protocol_sha256") if plan.exists() else None
    now = hashlib.sha256(PROTOCOL.read_bytes()).hexdigest() if PROTOCOL.exists() else None
    return {"folder": folder.name, "respondents": len(rows), "examples": per_example,
            "totals": {k: sum(e[k] for e in per_example) for k in ("ai", "template", "like_gode", "no_answer")},
            "lean": lean,
            "sign_test": sign,
            "verdict": verdict, "protocol_sha256_in_plan": planned, "protocol_sha256_now": now,
            "protocol_unchanged": None if planned is None or now is None else planned == now,
            "free_text_answers": free}


def respondent_counts(key: dict, answers: list[dict]) -> list[dict]:
    """One entry per respondent: in how many examples they chose the AI's version, the template's version, "Like gode",
    or gave no answer. Sorted by these counts (most for the AI's version first), so the order says nothing about the
    order in which the answers arrived."""
    out = []
    for one in answers:
        c = dict.fromkeys(COUNT_FIELDS, 0)
        for n, v in one.items():
            agent = key[f"V{n}"]["agent"]
            c["no_answer" if v is None else "like_gode" if v == "T" else "ai" if v == agent else "template"] += 1
        out.append(c)
    return sorted(out, key=lambda c: (-c["ai"], c["template"], c["like_gode"], c["no_answer"]))


def counts_csv(counts: list[dict]) -> str:
    """The text of respondent_counts.csv. The labels R01, R02, ... only number the sorted lines."""
    lines = ["respondent," + ",".join(COUNT_FIELDS)]
    lines += [f"R{i:02d}," + ",".join(str(c[k]) for k in COUNT_FIELDS) for i, c in enumerate(counts, 1)]
    return "\n".join(lines) + "\n"


def read_counts(path: Path) -> list[dict]:
    """The entries of a respondent_counts.csv. A wrong header, a label used twice, a count that is not a whole number
    from 0 up, or respondents with different numbers of examples stop the run."""
    rows = [r for r in csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"), newline="")) if any(c.strip() for c in r)]
    want = ["respondent", *COUNT_FIELDS]
    if not rows or [c.strip() for c in rows[0]] != want:
        sys.exit(f"error: {path.name} must start with the header line {','.join(want)}")
    out, seen = [], set()
    for r_no, row in enumerate(rows[1:], start=2):
        cells = [c.strip() for c in row]
        if len(cells) != len(want) or not all(re.fullmatch(r"\d+", c) for c in cells[1:]):
            sys.exit(f"error: {path.name}, line {r_no}: expected a label and {len(COUNT_FIELDS)} whole numbers from 0 up")
        if cells[0] in seen:
            sys.exit(f"error: {path.name}, line {r_no}: the label '{cells[0]}' is used twice")
        seen.add(cells[0])
        out.append({k: int(v) for k, v in zip(COUNT_FIELDS, cells[1:])})
    sizes = {sum(c.values()) for c in out}
    if len(sizes) > 1:
        sys.exit(f"error: {path.name}: the respondents do not all have the same number of examples ({sorted(sizes)})")
    return out


def from_counts(counts: list[dict]) -> dict:
    """What can be computed again from the counts per respondent alone: totals, how many respondents lean each way, the
    sign test and the verdict. The names and the reading rule are those of score()."""
    lean = {"ai": 0, "template": 0, "neither": 0}
    for c in counts:
        d = c["ai"] - c["template"]
        lean["ai" if d > 0 else "template" if d < 0 else "neither"] += 1
    sign, verdict = sign_and_verdict(lean)
    return {"respondents": len(counts), "examples_per_respondent": sum(counts[0].values()) if counts else 0,
            "totals": {k: sum(c[k] for c in counts) for k in COUNT_FIELDS}, "lean": lean, "sign_test": sign,
            "verdict": verdict}


def counts_report(r: dict) -> list[str]:
    t, s = r["totals"], r["sign_test"]
    L = [f"Respondents: {r['respondents']}, each with {r['examples_per_respondent']} examples.",
         f"Choices: the AI's version {t['ai']}, the template's version {t['template']}, \"Like gode\" {t['like_gode']}, "
         f"no answer {t['no_answer']} (of {sum(t.values())}).",
         f"Respondents who lean to the AI's version: {r['lean']['ai']}; to the template's: {r['lean']['template']}; "
         f"neither: {r['lean']['neither']}."]
    if s["tested"]:
        L.append(f"Exact two-sided sign test over the {s['leaning_respondents']} respondents who lean one way or the other: "
                 f"p = {s['p_value']:.4f} ({s['p_fraction']}).")
    else:
        L.append(f"Not tested: {s['leaning_respondents']} respondents lean one way or the other, fewer than {MIN_LEANING}.")
    return L + [f"Verdict: {r['verdict']}."]


def main_counts(path: Path) -> int:
    if not path.is_file():
        sys.exit(f"error: {path} not found")
    r = from_counts(read_counts(path))
    L = [f"Computed again from {path.name}. Its counts are already scored with the answer key; KEY.json and the answers "
         "are not read.", ""] + counts_report(r)
    code, stored = 0, path.parent / "results.json"
    if stored.is_file():
        s = json.loads(stored.read_text(encoding="utf-8"))
        differ = [k for k in ("respondents", "totals", "lean", "sign_test", "verdict") if s.get(k) != r[k]]
        if differ:
            L += ["", "DIFFERS from results.json in: " + ", ".join(differ) + "."]
            code = 1
        else:
            L += ["", "These numbers equal those in results.json (respondents, totals, lean, sign test, verdict)."]
    print("\n".join(L))
    return code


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
    if len(args) == 2 and args[0] == "--counts":
        return main_counts(Path(args[1]))
    if not args or len(args) > 2 or args[0].startswith("--"):
        sys.exit(USAGE)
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
    key, _, _, _, _, answers = read_answers(folder, responses)
    (folder / COUNTS_NAME).write_text(counts_csv(respondent_counts(key, answers)), encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
