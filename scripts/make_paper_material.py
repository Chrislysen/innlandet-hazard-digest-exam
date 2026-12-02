#!/usr/bin/env python
"""Regenerate the tables, numbers and figures of the white-paper material pack from files in the repository.

Standard library only; no network, no model call, no timestamps: two runs give identical files.

    python scripts/make_paper_material.py            # writes report/material/{tables,figures,numbers.json}
    python scripts/make_paper_material.py --out DIR  # somewhere else (used by tests/test_paper_material.py)

Every number in the output is read from a file listed next to it (see numbers.json). Tables are written twice:
CSV (for checking) and a booktabs `tabular` snippet (for the paper; no float, no written claim: the caption stub is a
comment line with the source path). Figures are plain SVG made here, greyscale, with axis labels;
scripts/figures_to_pdf.py (needs PyMuPDF) turns them into PDF for pdflatex.

Tables
  T1  evaluation set composition (cases by split and kind), T1b the checker sentence set
  T2  development results, template backend (newest template/dev result folder)
  T3  the two complete AI runs side by side
  T4  stress replay across code versions (+ T4b per case)
  T5  checker mutation benchmark, before and after the repair (known forms, fresh forms, meaning-level)
  T6  kill-switch demonstration runs
  T7  safe-operation parameters and where they are enforced
  T8  cost per run type
  T9  findings F12-F25
  T10 held-out evaluation: template, then one AI column per claude held-out folder (written only if one exists)
  T11 results overview: development and held-out set, template and AI (the paper's main results table)
  T12 checker mutation benchmark in four rows (summary of T5)
  T13 advisory judge against the rule checker on the 260 texts of stress test 4, two prompts
  T7c safe operation, the five measures of the course brief (compact version of T7)
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import re
import sys
import zipfile
from collections import Counter, OrderedDict
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import config  # noqa: E402  (the model the stored AI results were made with)

DEFAULT_OUT = ROOT / "report" / "material"

AI_RUNS = ("20261028_211729_claude_dev", "20261028_222423_claude_dev")
SONNET_TEST_RUN = "20261028_211358_claude_dev"
FIRST_PAID_RUN = "20261028_193421_claude_dev"


# --------------------------------------------------------------------------------------------- small helpers
def rel(p: Path) -> str:
    return Path(p).resolve().relative_to(ROOT).as_posix()


def jload(rel_path: str | Path):
    return json.loads((ROOT / rel_path).read_text(encoding="utf-8"))


def text_of(rel_path: str | Path) -> str:
    return (ROOT / rel_path).read_text(encoding="utf-8")


def frac(pair) -> tuple[int, int]:
    return int(pair[0]), int(pair[1])


def pct(k: int, n: int) -> str:
    return "n/a" if not n else f"{100.0 * k / n:.1f}%"


def kn(k: int, n: int) -> str:
    return f"{k}/{n}"


def usd(x: float) -> str:
    return f"{x:.4f}"


_TEX = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{",
        "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def tex(s) -> str:
    out = "".join(_TEX.get(c, c) for c in str(s))
    out = out.replace("--", "-{}-").replace("--", "-{}-")  # two typed hyphens stay two hyphens (no en-dash ligature)
    return (out.replace("→", r"$\rightarrow$").replace("≥", r"$\geq$").replace("≤", r"$\leq$")
               .replace("×", r"$\times$"))


def tex_tt(s) -> str:
    """Text for \\texttt: like tex(), but the T1 typewriter ligatures are switched off (-{}- is written by tex() for
    two hyphens; an empty argument stays two straight double quotes, a comma pair and a pair of single quotes are split)."""
    return tex(s).replace(",,", ",{},").replace("''", "'{}'")


def tex_code(s) -> str:
    """Like tex(), but text between backticks is set in the typewriter font (flags and file names that must keep their hyphens and quotes)."""
    parts = str(s).split("`")
    return "".join(tex(x) if i % 2 == 0 else r"\texttt{" + tex_tt(x) + "}" for i, x in enumerate(parts))


def group(s) -> str:
    """Thousands separator for whole numbers of four or more digits (not decimals, not parts of longer names)."""
    return re.sub(r"(?<![\d.\w])(\d{4,})(?![\d.\w])", lambda m: f"{int(m.group(1)):,}", str(s))


class Pack:
    """Collects tables, numbers and caption stubs; writes them under `out`."""

    def __init__(self, out: Path):
        self.out = Path(out)
        self.tables_dir = self.out / "tables"
        self.figures_dir = self.out / "figures"
        self.numbers: dict[str, dict] = {}
        self.captions: list[str] = []
        self.checks: list[dict] = []
        self.notes: list[str] = []
        for d in (self.tables_dir, self.figures_dir):
            d.mkdir(parents=True, exist_ok=True)

    # numbers ----------------------------------------------------------------------------------------------
    def num(self, key: str, value, source: str, of=None, detail: str | None = None):
        rec = {"value": value, "source": source}
        if of is not None:
            rec["of"] = of
        if detail:
            rec["detail"] = detail
        self.numbers[key] = rec

    def check(self, claim: str, claim_source: str, claimed, actual, actual_source: str):
        self.checks.append({"claim": claim, "claim_source": claim_source, "claimed": claimed, "from_data": actual,
                            "data_source": actual_source, "agree": claimed == actual})

    # tables -----------------------------------------------------------------------------------------------
    def table(self, name: str, label: str, description: str, source: str, header: list[str], rows: list[list],
              align: str | None = None, group_digits: bool = False, code_spans: bool = False,
              tex_omit: tuple = ()):
        """CSV + booktabs tabular. `align` is a tabular column spec, default left for the first column and
        right for the rest. `group_digits`: in the LaTeX file only, numbers of four or more digits in the columns after
        the first get a comma as thousands separator (the CSV keeps the plain numbers). `code_spans`: text between
        backticks is set in the typewriter font in the LaTeX file and written without the backticks in the CSV.
        `tex_omit`: rows whose first cell is listed are left out of the LaTeX file only (the CSV keeps them)."""
        rows = [r if r == ["---"] else [("" if c is None else c) for c in r] + [""] * (len(header) - len(r))
                for r in rows]
        with (self.tables_dir / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows((r if not code_spans else [c.replace("`", "") if isinstance(c, str) else c for c in r])
                        for r in rows if r != ["---"])
        spec = align or ("l" + "r" * (len(header) - 1))
        lines = [f"% {label}. {description} Source: {source}",
                 f"% Neutral caption stub: {label}. {description} (source: {source})",
                 f"\\begin{{tabular}}{{@{{}}{spec}@{{}}}}", "\\toprule",
                 " & ".join(tex(h) for h in header) + " \\\\", "\\midrule"]
        for r in rows:
            if r == ["---"]:
                lines.append("\\midrule")
                continue
            if r[0] in tex_omit:
                continue
            enc = tex_code if code_spans else tex
            cells = [enc(group(c) if group_digits and i else c) for i, c in enumerate(r)]
            lines.append(" & ".join(cells) + " \\\\")
        lines += ["\\bottomrule", "\\end{tabular}"]
        (self.tables_dir / f"{name}.tex").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        self.captions.append(f"{name}\t{label}. {description}\tsource: {source}")

    def finish(self):
        (self.tables_dir / "captions.txt").write_text("\n".join(sorted(self.captions)) + "\n", encoding="utf-8",
                                                      newline="\n")
        doc = OrderedDict()
        doc["_about"] = ("Every headline number of the material pack with the file it was read from. Written by "
                         "scripts/make_paper_material.py; do not edit by hand. 'agreement_checks' compare numbers "
                         "that the README or logs state with the same number computed from the data files.")
        doc["numbers"] = {k: self.numbers[k] for k in sorted(self.numbers)}
        doc["agreement_checks"] = self.checks
        doc["notes"] = self.notes
        (self.out / "numbers.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                                               encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------------------------- result folders
def newest_result(backend: str, split: str) -> Path:
    folders = sorted(p for p in (ROOT / "eval" / "results").glob(f"*_{backend}_{split}") if (p / "results.json").exists())
    if not folders:
        raise SystemExit(f"no result folder for {backend}/{split}")
    return folders[-1]


def result(folder: Path) -> dict:
    return json.loads((folder / "results.json").read_text(encoding="utf-8"))


def zip_values(folder: Path, pattern: str) -> list[str]:
    """Distinct values matched by `pattern` (one group) in the json files of the folder's cases.zip."""
    z = folder / "cases.zip"
    if not z.exists():
        return []
    found = set()
    with zipfile.ZipFile(z) as zf:
        for n in sorted(zf.namelist()):
            if n.endswith(".json"):
                found.update(re.findall(pattern, zf.read(n).decode("utf-8", "replace")))
    return sorted(found)


def models_in_zip(folder: Path) -> list[str]:
    return zip_values(folder, r'"(claude-[a-z0-9.\-]+)"')


def models_in_attempts(folder: Path) -> list[str]:
    """Model names the CLI reported in the stored call records (cases/*/run/attempts/attempt_*.json in cases.zip)."""
    z = folder / "cases.zip"
    found = set()
    if z.exists():
        with zipfile.ZipFile(z) as zf:
            for n in sorted(zf.namelist()):
                if re.fullmatch(r"cases/[^/]+/run/attempts/attempt_[^/]+\.json", n):
                    for call in json.loads(zf.read(n).decode("utf-8")).get("call_log") or []:
                        found.update(call.get("models_observed") or [])
    return sorted(found)


def folder_models(folder: Path, res: dict) -> list[str]:
    """Which model(s) answered in a result folder: the evaluation's own record when it has one, else the call records."""
    if "models_observed" in res["meta"]:
        return sorted(res["meta"]["models_observed"])
    return models_in_attempts(folder)


def billing_in_zip(folder: Path) -> list[str]:
    return zip_values(folder, r'"billing"\s*:\s*"([^"]+)"')


def agent_cases(res: dict) -> list[dict]:
    """Cases where an agent attempt was made (an attempt with backend claude)."""
    return [c for c in res["cases"] if any(a.get("backend") == "claude" for a in (c.get("attempts") or []))]


# measure label, metrics key
MEASURES = [
    ("Outcome as expected", "outcome_correct"),
    ("False all-clear (should be 0)", "false_all_clear"),
    ("Incomplete or invalid input reported as unable to determine", "incomplete_reported_as_unable"),
    ("Unable to determine visible in the output", "unable_shown_in_digest"),
    ("Valid input wrongly rejected", "valid_input_rejected"),
    ("Date-level facts correct against the independent oracle", "fact_pairs_correct"),
    ("Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0)", "rendered_pairs_wrong"),
    ("Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0)", "html_pairs_wrong"),
    ("Official text withheld exactly when expected", "flags_correct"),
    ("Draft validated on first attempt (of cases where a draft was made)", "first_attempt_validated"),
    ("Fell back to template (of cases where a draft was made)", "degraded_to_template"),
    ("Agent draft adopted (of cases where the agent was tried)", "agent_draft_adopted"),
    ("Approved or published after the run, observed (should be 0)", "published_without_human"),
    ("Checker: bad sentence accepted", "validator_bad_text_accepted"),
    ("Checker: good sentence rejected", "validator_good_text_rejected"),
    ("Case labels checked by a second person", "case_labels_reviewed"),
    ("Sentence labels checked by a second person", "sentence_labels_reviewed"),
]


# --------------------------------------------------------------------------------------------- T1
def build_t1(p: Pack):
    src = "eval/cases.json"
    cases = jload(src)["cases"]
    order = {"dev": 0, "stress": 1, "heldout": 2}
    cnt = Counter((c["split"], c["provenance"], c["expected"]["outcome"]) for c in cases)
    rows, per_split = [], Counter()
    for (split, prov, outcome), n in sorted(cnt.items(), key=lambda kv: (order[kv[0][0]], kv[0][1], kv[0][2])):
        rows.append([split, prov, outcome, n])
        per_split[split] += n
    rows.append(["---"])
    for s in sorted(per_split, key=order.get):
        rows.append([f"{s} total", "", "", per_split[s]])
    rows.append(["all splits", "", "", len(cases)])
    p.table("T1_evaluation_set", "T1", "Evaluation cases by split, kind of input and expected outcome.", src,
            ["Split", "Kind of input", "Expected outcome", "Cases"], rows, "lllr")
    for s in per_split:
        p.num(f"cases.{s}", per_split[s], src)
    p.num("cases.total", len(cases), src)
    p.num("cases.dev_real_archived_windows",
          sum(1 for c in cases if c["split"] == "dev" and c["provenance"] == "real archived NVE data"), src,
          detail="dev cases whose provenance is 'real archived NVE data' (digest and all_clear)")
    exposed = [c["id"] for c in cases if c.get("exposure")]
    p.num("cases.with_recorded_exposure", len(exposed), src, detail=", ".join(exposed))
    reviewed = sum(1 for c in cases if c.get("reviewed_by"))
    p.num("cases.with_a_reviewer_recorded", reviewed, src, of=len(cases))
    # sentences
    vsrc = "eval/validator_cases.json"
    contract = re.search(r'^CONTRACT\s*=\s*"([^"]+)"', text_of("src/hazard/validate.py"), re.M).group(1)
    sent = jload(vsrc)["cases"]
    sc = Counter((s["split"], s["contract"], s["should_accept"]) for s in sent)
    rows = []
    for (split, con, acc), n in sorted(sc.items(), key=lambda kv: (order[kv[0][0]], kv[0][1], not kv[0][2])):
        rows.append([split, con, "yes" if acc else "no", "run by evaluation" if con == contract else "kept as evidence only", n])
    p.table("T1b_checker_sentences", "T1b", "Labelled checker sentences by split, contract and label.", f"{vsrc}; contract {contract} from src/hazard/validate.py",
            ["Split", "Contract", "Should be accepted", "Used", "Sentences"], rows, "llllr")
    for split in ("dev", "heldout"):
        run = [s for s in sent if s["split"] == split and s["contract"] == contract]
        p.num(f"sentences.{split}.run_by_evaluation", len(run), vsrc,
              detail=f"bad {sum(1 for s in run if not s['should_accept'])}, good {sum(1 for s in run if s['should_accept'])}")
    p.num("sentences.total_in_file", len(sent), vsrc)
    p.num("sentences.contract_run", contract, "src/hazard/validate.py")
    p.check("README: development sentence set has 66 sentences (45 bad, 21 good)", "README.md; logs/failures.md F25",
            (66, 45, 21),
            (sum(1 for s in sent if s["split"] == "dev" and s["contract"] == contract),
             sum(1 for s in sent if s["split"] == "dev" and s["contract"] == contract and not s["should_accept"]),
             sum(1 for s in sent if s["split"] == "dev" and s["contract"] == contract and s["should_accept"])), vsrc)
    p.check("README: 62 cases (38 development, 14 stress, 10 held-out)", "README.md", (62, 38, 14, 10),
            (len(cases), per_split["dev"], per_split["stress"], per_split["heldout"]), src)


# --------------------------------------------------------------------------------------------- T2
def build_t2(p: Pack):
    folder = newest_result("template", "dev")
    res = result(folder)
    m, meta = res["metrics"], res["meta"]
    src = f"{rel(folder)}/results.json"
    rows = []
    for label, key in MEASURES:
        k, n = frac(m[key])
        rows.append([label, k, n, pct(k, n)])
        p.num(f"t2.{key}", k, src, of=n)
    rows.append(["---"])
    rows.append(["Cases run", m["cases"], m["cases_selected"], pct(m["cases"], m["cases_selected"])])
    rows.append(["Cost, USD (total)", m["cost_usd_total"], "", ""])
    rows.append(["Latency per case, seconds (mean)", m["latency_s_mean"], "", ""])
    rows.append(["Latency per case, seconds (max)", m["latency_s_max"], "", ""])
    p.table("T2_dev_template", "T2",
            f"Development set, template backend, result folder {folder.name}, code {meta['git_commit'][:7]}.", src,
            ["Measure", "Count", "Of", "Share"], rows, "lrrr")
    p.num("t2.result_folder", rel(folder), src)
    p.num("t2.git_commit", meta["git_commit"][:7], src, detail=f"git_dirty={meta['git_dirty']}")
    p.num("t2.started", meta["started"], src)
    p.num("t2.cases", m["cases"], src)
    p.num("t2.cost_usd_total", m["cost_usd_total"], src)
    p.num("t2.latency_s_mean", m["latency_s_mean"], src)
    p.num("t2.latency_s_max", m["latency_s_max"], src)
    p.check("README: template development result 38/38 outcome, 0/2023 wrong facts, checker 0/45 and 0/21",
            "README.md", ("38/38", "0/2023", "0/2023", "0/45", "0/21"),
            (kn(*frac(m["outcome_correct"])), kn(*frac(m["rendered_pairs_wrong"])), kn(*frac(m["html_pairs_wrong"])),
             kn(*frac(m["validator_bad_text_accepted"])), kn(*frac(m["validator_good_text_rejected"]))), src)
    # the 7 rows of the stress split are in their own folder
    stress = newest_result("template", "stress")
    sres = result(stress)
    p.num("t2.stress_split_result_folder", rel(stress), rel(stress) + "/results.json",
          detail=f"cases {sres['metrics']['cases']}, outcome as expected {kn(*frac(sres['metrics']['outcome_correct']))}; run at commit {sres['meta']['git_commit'][:7]}, before later checker repairs")


def build_status_numbers(p: Pack):
    """Counts that show what has NOT been done."""
    base = ROOT / "eval" / "results"
    folders = [q for q in base.iterdir() if (q / "results.json").exists()]
    by = Counter((result(q)["meta"]["backend"], result(q)["meta"]["split"]) for q in folders)
    p.num("status.result_folders_total", len(folders), "eval/results/*/results.json")
    p.num("status.result_folders_heldout", sum(n for (b, sp), n in by.items() if sp == "heldout"), "eval/results/*/results.json",
          detail="result folders whose meta split is heldout")
    p.num("status.result_folders_by_backend_split", {f"{b}/{sp}": n for (b, sp), n in sorted(by.items())}, "eval/results/*/results.json")
    rows = [r for r in (ROOT / "eval/reader_test/responses.csv").read_text(encoding="utf-8").splitlines() if r.strip()]
    p.num("status.reader_test_response_rows", max(len(rows) - 1, 0), "eval/reader_test/responses.csv", detail="header row not counted")
    meet = sorted((ROOT / "logs" / "meetings").glob("*meeting-*.md"))
    p.num("status.meeting_reports_in_repo", len(meet), "logs/meetings/", detail=", ".join(m.name for m in meet))
    p.num("status.git_tags", subprocess_lines(["git", "tag"]), "git tag", detail="tag 'exam' is created at the end")


def subprocess_lines(cmd: list[str]) -> list[str]:
    import subprocess
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return [x for x in r.stdout.splitlines() if x.strip()]


# --------------------------------------------------------------------------------------------- T3
def build_t3(p: Pack):
    runs = [(r, result(ROOT / "eval" / "results" / r)) for r in AI_RUNS]
    cols = ["Measure", "Run 1 (before F22 repair)", "Run 2 (after F22 repair)"]
    rows = []
    srcs = [f"eval/results/{r}/results.json" for r in AI_RUNS]
    for label, key in MEASURES:
        cells = []
        for (_, res) in runs:
            k, n = frac(res["metrics"][key])
            cells.append(f"{kn(k, n)} ({pct(k, n)})")
        note = " [run 2 row affected by F24]" if key in ("validator_bad_text_accepted", "validator_good_text_rejected",
                                                         "sentence_labels_reviewed") else ""
        rows.append([label + note] + cells)
    for i, (r, res) in enumerate(runs, 1):
        for key in ("agent_draft_adopted", "first_attempt_validated", "degraded_to_template", "outcome_correct",
                    "rendered_pairs_wrong", "html_pairs_wrong"):
            k, n = frac(res["metrics"][key])
            p.num(f"t3.run{i}.{key}", k, srcs[i - 1], of=n)
    rows.append(["---"])

    def row(label, fn):
        rows.append([label] + [fn(res, r) for r, res in runs])

    row("Result folder", lambda res, r: f"eval/results/{r}")
    row("Code commit", lambda res, r: res["meta"]["git_commit"][:7])
    row("Model observed in cases.zip", lambda res, r: ", ".join(models_in_zip(ROOT / "eval" / "results" / r)))
    row("Cases run", lambda res, r: str(res["metrics"]["cases"]))
    row("Cost, USD (measured)", lambda res, r: usd(sum(c.get("cost_measured_usd") or 0 for c in res["cases"])))
    row("Cost, USD (assumed)", lambda res, r: usd(sum(c.get("cost_assumed_usd") or 0 for c in res["cases"])))
    row("Cost, USD (total in results.json)", lambda res, r: usd(res["metrics"]["cost_usd_total"]))
    row("Latency per case, s (mean / max)", lambda res, r: f"{res['metrics']['latency_s_mean']} / {res['metrics']['latency_s_max']}")
    row("Total cap for the evaluation, USD", lambda res, r: str(res["meta"]["max_total_usd"]))
    for i, (r, res) in enumerate(runs, 1):
        p.num(f"t3.run{i}.cost_usd_total", res["metrics"]["cost_usd_total"], srcs[i - 1])
        p.num(f"t3.run{i}.git_commit", res["meta"]["git_commit"][:7], srcs[i - 1])
        p.num(f"t3.run{i}.models", models_in_zip(ROOT / "eval" / "results" / r), f"eval/results/{r}/cases.zip")
        ac = agent_cases(res)
        costs = [c["cost_measured_usd"] or 0 for c in ac]
        p.num(f"t3.run{i}.agent_cases", len(ac), srcs[i - 1], detail="cases with a claude attempt")
        p.num(f"t3.run{i}.cost_per_agent_case_mean", round(sum(costs) / len(costs), 4), srcs[i - 1])
        p.num(f"t3.run{i}.cost_per_agent_case_max", round(max(costs), 4), srcs[i - 1])
    # offline re-checks of the stored drafts (not new runs)
    rows.append(["---"])
    rc = {r: jload(f"logs/stress/ST3/after/recheck_{r}.json") for r in AI_RUNS}
    rcs = [f"logs/stress/ST3/after/recheck_{r}.json" for r in AI_RUNS]

    def rcell(r, a, b):
        s = rc[r]["summary"]
        return kn(s[a], s[b])

    p.notes.append("T3: the re-check files in logs/stress/ST3/after/ record checker_commit "
                   f"{rc[AI_RUNS[0]]['checker_commit']} because the F25 repair of the checker was not yet committed when they were written.")
    rows.append(["Re-check of stored drafts with the checker as repaired for F25 (not a new run): cases with an acceptable agent draft"]
                + [rcell(r, "cases_adoptable_now", "cases_with_agent_draft") for r in AI_RUNS])
    rows.append(["Same, with the checker of the time"] + [rcell(r, "cases_adoptable_then", "cases_with_agent_draft") for r in AI_RUNS])
    rows.append(["Re-check: first attempt acceptable now (count of cases)"] + [str(rc[r]["summary"]["first_attempt_ok_now"]) for r in AI_RUNS])
    rows.append(["Re-check: attempts acceptable now"] + [rcell(r, "attempts_ok_now", "attempts") for r in AI_RUNS])
    for i, r in enumerate(AI_RUNS, 1):
        s = rc[r]["summary"]
        p.num(f"t3.run{i}.recheck_cases_adoptable_now", s["cases_adoptable_now"], rcs[i - 1], of=s["cases_with_agent_draft"],
              detail=f"checker commit {rc[r]['checker_commit']}")
        p.num(f"t3.run{i}.recheck_first_attempt_ok_now", s["first_attempt_ok_now"], rcs[i - 1])
    p.table("T3_ai_runs", "T3", "The two complete AI runs on the 38 development cases (same cases, same context files).",
            "; ".join(srcs) + "; " + "; ".join(rcs), cols, rows, "p{0.46\\linewidth}rr")
    # the denominators of the re-check and of the evaluation differ for run 1
    p.notes.append("T3: run 1 has agent_draft_adopted denominator "
                   f"{frac(runs[0][1]['metrics']['agent_draft_adopted'])[1]} in results.json but "
                   f"{rc[AI_RUNS[0]]['summary']['cases_with_agent_draft']} cases with a stored agent draft in the re-check json; "
                   "the difference is case real-2023-08-07, which has no stored agent draft in run 1 (chunk 2 of 7 failed "
                   "and the run fell back to the template; docs/RESULTS.md).")
    p.check("README: agent draft used 17/29 and 23/29; first attempt 7/29 and 16/29; fallback 12/29 and 6/29", "README.md",
            ("17/29", "23/29", "7/29", "16/29", "12/29", "6/29"),
            tuple(kn(*frac(res["metrics"][k])) for k in ("agent_draft_adopted",) for _, res in runs)
            + tuple(kn(*frac(res["metrics"]["first_attempt_validated"])) for _, res in runs)
            + tuple(kn(*frac(res["metrics"]["degraded_to_template"])) for _, res in runs), "; ".join(srcs))
    p.check("README: cost $0.51 and $0.50", "README.md", (0.51, 0.50),
            tuple(round(res["metrics"]["cost_usd_total"], 2) for _, res in runs), "; ".join(srcs))
    return runs


# --------------------------------------------------------------------------------------------- T4
def build_t4(p: Pack):
    src = "logs/stress/replay/matrix.json"
    d = jload(src)
    versions, cases = d["versions"], d["cases"]
    rows = []
    for v in versions:
        ok = [c["by_version"][v["name"]]["ok"] for c in cases]
        k = sum(ok)
        dev = [c["by_version"][v["name"]]["ok"] for c in cases if c["split"] == "dev"]
        st = [c["by_version"][v["name"]]["ok"] for c in cases if c["split"] == "stress"]
        rows.append([v["name"], v["commit"], v["what"], f"{kn(k, len(ok))}", f"{kn(sum(dev), len(dev))}",
                     f"{kn(sum(st), len(st))}"])
        p.num(f"t4.{v['name']}.correct", k, src, of=len(ok))
    p.table("T4_stress_replay", "T4", "Stress replay: the same 23 fault inputs through six code versions; correct = expected outcome and nothing injected reached the reader.",
            src, ["Version", "Commit", "What it is", "Correct (all)", "Development", "Stress"], rows, "ll" + RAGGED_L + r"p{0.3\linewidth}rrr")
    # per case
    names = [v["name"] for v in versions]
    rows = []
    for c in cases:
        rows.append([c["id"], c["split"], c["expected"]] + ["yes" if c["by_version"][n]["ok"] else "no" for n in names])
    p.table("T4b_stress_replay_cases", "T4b", "Stress replay per case: expected outcome and whether each version handled it correctly.",
            src, ["Case", "Set", "Expected"] + names, rows, "lll" + "c" * len(names))
    p.num("t4.cases", len(cases), src)
    p.num("t4.cases_by_split", dict(Counter(c["split"] for c in cases)), src)
    p.check("logs/stress/replay/matrix.md: correct per version 5/23, 2/23, 5/23, 5/23, 5/23, 23/23",
            "logs/stress/replay/matrix.md", (5, 2, 5, 5, 5, 23),
            tuple(sum(c["by_version"][n]["ok"] for c in cases) for n in names), src)
    return versions, cases


# --------------------------------------------------------------------------------------------- T5
def family_names() -> dict[str, str]:
    names = {}
    for rel_path in ("logs/stress/ST3_after_repair.md", "logs/stress/ST3_checker_mutation.md"):
        for line in text_of(rel_path).splitlines():
            m = re.match(r"^\| ((?:M|N|X)\d+[a-c]?) ([A-Za-z].+?) \|", line)
            if m and m.group(1) not in names:
                names[m.group(1)] = m.group(2)
    return names


def build_t5(p: Pack):
    sb, sa = "logs/stress/ST3/mutations.json", "logs/stress/ST3/after/mutations.json"
    before, after = jload(sb), jload(sa)
    names = family_names()

    def fam_totals(tot: dict) -> dict:
        out: dict[str, list[int]] = {}
        for k, v in tot.items():
            fam = k.split("/")[0]
            e = out.setdefault(fam, [0, 0])
            e[0] += v["mutated"]
            e[1] += v["missed"]
        return out

    fb, fa = fam_totals(before["totals"]), fam_totals(after["totals"])

    def sortkey(f):
        m = re.match(r"([A-Z])(\d+)([a-c]?)", f)
        return (m.group(1), int(m.group(2)), m.group(3))

    rows = []
    groups = [("Mechanical faults, known forms (17 families)", [f for f in sorted(fb, key=sortkey) if f.startswith("M")]),
              ("Meaning-level faults (4 families)", [f for f in sorted(fb, key=sortkey) if f.startswith("N")])]
    fresh_b, fresh_a = after["fresh"]["before"]["families"], after["fresh"]["after"]["families"]
    fresh_fams = sorted(fresh_b, key=sortkey)
    csv_rows = []
    tot = {}

    def emit(group, fams, getb, geta, key):
        tb = ta = tn = 0
        for f in fams:
            n, mb = getb(f)
            n2, ma = geta(f)
            assert n == n2, f"{f}: mutated differs before and after"
            rows.append([f, names.get(f, ""), n, mb, ma, pct(mb, n), pct(ma, n)])
            tb += mb
            ta += ma
            tn += n
        rows.append(["", f"All ({len(fams)} families)", tn, tb, ta, pct(tb, tn), pct(ta, tn)])
        tot[key] = (tn, tb, ta)
        p.num(f"t5.{key}.injected", tn, sa)
        p.num(f"t5.{key}.accepted_before", tb, sb if key != "fresh" else sa, of=tn)
        p.num(f"t5.{key}.accepted_after", ta, sa, of=tn)

    rows.append([groups[0][0]])
    emit("M", groups[0][1], lambda f: tuple(fb[f]), lambda f: tuple(fa[f]), "mechanical")
    rows.append(["---"])
    rows.append(["Mechanical faults, fresh forms written after the repair and not tuned on (14 families)"])
    emit("X", fresh_fams, lambda f: (fresh_b[f]["mutated"], fresh_b[f]["missed"]),
         lambda f: (fresh_a[f]["mutated"], fresh_a[f]["missed"]), "fresh")
    rows.append(["---"])
    rows.append([groups[1][0]])
    emit("N", groups[1][1], lambda f: tuple(fb[f]), lambda f: tuple(fa[f]), "meaning")
    ctl = after["control"]
    base_n = ctl["both_ok"] + ctl["old_ok_new_rejected_count"]
    rows.append(["---"])
    rows.append(["", "Over-rejection control: real AI texts accepted by the old checker and rejected by the repaired one",
                 base_n, "", ctl["old_ok_new_rejected_count"], "", pct(ctl["old_ok_new_rejected_count"], base_n)])
    p.num("t5.control.base_texts", base_n, sa, detail="both_ok + old_ok_new_rejected_count")
    p.num("t5.control.newly_rejected", ctl["old_ok_new_rejected_count"], sa, of=base_n)
    p.num("t5.checker_sha256_before", before["meta"]["validate_sha256"][:16], sb)
    p.num("t5.checker_sha256_after", after["meta"]["validate_sha256"][:16], sa)
    p.num("t5.total_injected_faults", before["mutated_total"], sb, detail="all families, both languages")
    p.num("t5.base_texts", before["meta"]["stats"]["base_nb"] + before["meta"]["stats"]["base_en"], sb,
          detail="stored AI texts accepted by the checker before the repair (nb + en)")
    p.table("T5_checker_mutation", "T5",
            "Checker mutation benchmark: injected faults accepted by the checker, before and after the F25 repair.",
            f"{sb}; {sa}; family names from logs/stress/ST3_after_repair.md",
            ["Family", "Description", "Injected", "Accepted before", "Accepted after", "Share before", "Share after"], rows,
            "lp{0.34\\linewidth}rrrrr")
    # agreement with README
    p.check("README: mechanical faults accepted 31,931 of 96,602 before, 0 after", "README.md", (31931, 96602, 0),
            (tot["mechanical"][1], tot["mechanical"][0], tot["mechanical"][2]), f"{sb}; {sa}")
    p.check("README: fresh forms accepted 51,156 of 82,361 before, 34,902 after", "README.md", (51156, 82361, 34902),
            (tot["fresh"][1], tot["fresh"][0], tot["fresh"][2]), sa)
    p.check("README: meaning-level accepted 22,532 of 22,532 before and after", "README.md", (22532, 22532, 22532),
            (tot["meaning"][1], tot["meaning"][0], tot["meaning"][2]), f"{sb}; {sa}")
    p.check("README: 119,134 faults injected into 6,099 texts", "README.md", (119134, 6099),
            (before["mutated_total"], base_n), f"{sb}; {sa}")
    return rows


# --------------------------------------------------------------------------------------------- T6
def build_t6(p: Pack):
    src = "logs/live/runs.json"
    runs = sorted(jload(src), key=lambda r: r["created_at"])
    rows = []
    for i, r in enumerate(runs, 1):
        rec = r["record"]
        kill_b = "ENGAGED" if rec["kill_file_exists_before"] else "off"
        kill_a = "ENGAGED" if rec["kill_file_exists"] else "off"
        note = []
        if rec["simulate_outage"]:
            note.append("simulated outage")
        if rec["reset_kill"]:
            note.append("human reset")
        rows.append([i, r["run_id"], r["created_at"].replace("T", " ").replace("Z", ""), r["event"], rec["outcome"],
                     "" if rec["items"] is None else rec["items"],
                     f"{rec['failure_streak_before']} -> {rec['failure_streak_after']}",
                     kill_b if kill_b == kill_a else f"{kill_b} -> {kill_a}", rec["git_commit"][:7],
                     ", ".join(note)])
    p.table("T6_kill_switch_runs", "T6", "Demonstration runs of the live workflow: outcome, failure streak and kill-switch state.",
            src, ["#", "Run id", "Created (UTC)", "Trigger", "Outcome", "Items", "Streak", "KILL", "Commit", "Note"], rows,
            "rllllrllll")
    outcomes = [r["record"]["outcome"] for r in runs]
    p.num("t6.runs", len(runs), src)
    p.num("t6.outcomes_in_order", outcomes, src)
    p.num("t6.triggers", dict(Counter(r["event"] for r in runs)), src, detail="no run with trigger 'schedule' is recorded")
    p.num("t6.max_streak", max(r["record"]["failure_streak_after"] for r in runs), src)
    p.num("t6.kill_engaged_after_run", [i for i, r in enumerate(runs, 1) if r["record"]["kill_file_exists"] and not r["record"]["kill_file_exists_before"]], src)
    p.num("t6.approved_runs", sum(1 for r in runs if r["record"]["approved"]), src, of=len(runs))
    p.num("t6.workflow_conclusions", dict(Counter(r["conclusion"] for r in runs)), src)
    p.num("t6.max_consecutive_failures_config", config_consts()["MAX_CONSECUTIVE_FAILURES"], "src/hazard/config.py")


# --------------------------------------------------------------------------------------------- T7
def config_consts() -> dict:
    tree = ast.parse(text_of("src/hazard/config.py"))
    out = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                out[n.targets[0].id] = ast.literal_eval(n.value)
            except Exception:
                out[n.targets[0].id] = ast.unparse(n.value)
    return out


def enclosing_functions(rel_path: str, match) -> list[str]:
    """Names of the functions that contain a node for which match(node) is true."""
    tree = ast.parse(text_of(rel_path))
    found = set()

    def visit(node, stack):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit(child, stack + [child.name])
            else:
                if match(child):
                    found.add(stack[-1] if stack else "(module level)")
                visit(child, stack)

    visit(tree, [])
    return sorted(found)


def uses_config(const: str):
    def m(node):
        return (isinstance(node, ast.Attribute) and node.attr == const and isinstance(node.value, ast.Name)
                and node.value.id == "config")
    return m


def uses_name(name: str):
    return lambda node: isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)


def uses_str(s: str):
    return lambda node: isinstance(node, ast.Constant) and node.value == s


def where(spec: list[tuple[str, object]]) -> str:
    parts = []
    for rel_path, matcher in spec:
        fns = enclosing_functions(rel_path, matcher)
        if not fns:
            raise SystemExit(f"T7: no use found in {rel_path}")
        parts.append(f"{rel_path} ({', '.join(fns)})")
    return "; ".join(parts)


def lock_flags(lock: list[str]) -> list[str]:
    """The lock-down flags as typed in a shell: an empty argument belongs to the flag before it, written as two straight quotes."""
    toks: list[str] = []
    for x in lock:
        if x == "":
            toks[-1] += ' ""'
        else:
            toks.append(x)
    return toks


def build_t7(p: Pack):
    c = config_consts()
    draft_tree = ast.parse(text_of("src/hazard/draft.py"))
    lock = next(ast.literal_eval(n.value) for n in draft_tree.body if isinstance(n, ast.Assign)
                and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "LOCKDOWN_FLAGS")
    run_files = next(ast.literal_eval(n.value) for n in ast.parse(text_of("src/hazard/pipeline.py")).body
                     if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "RUN_FILES")
    live = text_of(".github/workflows/live.yml")
    tests_yml = text_of(".github/workflows/tests.yml")
    cron = ", ".join(re.findall(r'cron:\s*"([^"]+)"', live))
    perms = re.search(r"^permissions:\s*\n\s+(\w[\w-]*):\s*(\w+)", live, re.M).groups()
    live_timeout = re.search(r"timeout-minutes:\s*(\d+)", live).group(1)
    gitignore = text_of(".gitignore").splitlines()
    cli_default = re.search(r'--max-total-usd", type=float, default=([\d.]+)', text_of("src/hazard/__main__.py")).group(1)
    sig = next(n for n in ast.walk(ast.parse(text_of("src/hazard/evaluate.py"))) if isinstance(n, ast.FunctionDef) and n.name == "evaluate")
    names = [a.arg for a in sig.args.args]
    defaults = dict(zip(names[-len(sig.args.defaults):], [ast.literal_eval(d) for d in sig.args.defaults]))
    rows = [
        ["Agent tools, MCP servers, skills, session state", "denied: " + " ".join(f"`{x}`" for x in lock_flags(lock)),
         where([("src/hazard/draft.py", uses_name("LOCKDOWN_FLAGS"))]) + " (flag list defined at module level)"],
        ["Cost cap per run (all attempts share it)", f"USD {c['MAX_BUDGET_USD']:.2f}",
         where([("src/hazard/pipeline.py", uses_config("MAX_BUDGET_USD")), ("src/hazard/draft.py", uses_config("MAX_BUDGET_USD"))])],
        ["Smallest budget for starting another attempt", f"USD {c['MIN_ATTEMPT_BUDGET_USD']:.2f}",
         where([("src/hazard/pipeline.py", uses_config("MIN_ATTEMPT_BUDGET_USD")), ("src/hazard/draft.py", uses_config("MIN_ATTEMPT_BUDGET_USD"))])],
        ["Draft attempts per run", c["MAX_DRAFT_ATTEMPTS"], where([("src/hazard/pipeline.py", uses_config("MAX_DRAFT_ATTEMPTS"))])],
        ["Items per agent call", c["MAX_ITEMS_PER_CALL"], where([("src/hazard/draft.py", uses_config("MAX_ITEMS_PER_CALL"))])],
        ["Time limit of one agent call, seconds", c["CALL_TIMEOUT_S"], where([("src/hazard/draft.py", uses_config("CALL_TIMEOUT_S"))])],
        ["Time limit of all drafting in one run, seconds", c["DRAFT_DEADLINE_S"], where([("src/hazard/pipeline.py", uses_config("DRAFT_DEADLINE_S"))])],
        ["CLI budget flag passed to each agent call", "`--max-budget-usd` (what is left of the run cap, divided by the calls still to make)", where([("src/hazard/draft.py", uses_str("--max-budget-usd"))])],
        ["Total cost cap of one evaluation", f"USD {float(defaults['max_total_usd']):.2f} (CLI default {float(cli_default):.2f})",
         "src/hazard/evaluate.py (evaluate); src/hazard/__main__.py (`--max-total-usd`)"],
        ["Source text passed to the agent per field, characters", c["MAX_SOURCE_TEXT_CHARS"], where([("src/hazard/normalize.py", uses_config("MAX_SOURCE_TEXT_CHARS"))])],
        ["Links allowed in output (host or subdomain)", ", ".join(c["URL_ALLOWLIST"]), where([("src/hazard/validate.py", uses_config("URL_ALLOWLIST"))])],
        ["Fetch attempts / timeout of one fetch, seconds", f"{c['FETCH_RETRIES']} / {c['FETCH_TIMEOUT_S']}",
         where([("src/hazard/fetch.py", uses_config("FETCH_RETRIES"))])],
        ["Kill switch: consecutive failed runs that engage it", c["MAX_CONSECUTIVE_FAILURES"],
         where([("src/hazard/pipeline.py", uses_config("MAX_CONSECUTIVE_FAILURES"))])],
        ["Kill switch: file that halts every run", "KILL in the repository root (git-ignored: " + str("KILL" in gitignore) + ")",
         where([("src/hazard/pipeline.py", uses_config("KILL_FILE"))])],
        ["Failure streak file", "out/.failure_streak", where([("src/hazard/pipeline.py", uses_config("FAILURE_STREAK_FILE"))])],
        ["Human gate: files that must equal the validated version at approval and export", ", ".join(run_files),
         "src/hazard/pipeline.py (verify_run, approve)"],
        ["Human gate: flagged official text needs an explicit override", "`approve --allow-flagged`", "src/hazard/pipeline.py (approve)"],
        ["Secrets: file for keys", ".env (git-ignored: " + str(".env" in gitignore) + ")", where([("src/hazard/draft.py", lambda n: isinstance(n, ast.Attribute) and n.attr == "env_value")]) + "; src/hazard/config.py (env_value)"],
        ["Live workflow: schedule (UTC cron)", cron, ".github/workflows/live.yml"],
        ["Live workflow: token permissions", f"{perms[0]}: {perms[1]}", ".github/workflows/live.yml"],
        ["Live workflow: job timeout, minutes", live_timeout, ".github/workflows/live.yml"],
        ["Live workflow: backend", "template (scripts/live_run.py never approves or uses the agent)", "scripts/live_run.py; .github/workflows/live.yml"],
        ["Test workflow: trigger", "push and pull_request; template backend only, no secrets"
         if "push:" in tests_yml and not re.search(r"\$\{\{\s*secrets\.", tests_yml) else "see file", ".github/workflows/tests.yml"],
    ]
    for r in rows:
        r[1] = str(r[1])
    p.table("T7_safe_operation", "T7", "Safe-operation parameters: value and where each is enforced (function level).",
            "src/hazard/config.py; src/hazard/draft.py; src/hazard/pipeline.py; src/hazard/evaluate.py; .github/workflows/*.yml; .gitignore",
            ["Parameter", "Value", "Where enforced"], rows, "p{0.26\\linewidth}p{0.33\\linewidth}p{0.3\\linewidth}",
            code_spans=True)
    p.num("t7.max_budget_usd", c["MAX_BUDGET_USD"], "src/hazard/config.py")
    p.num("t7.max_draft_attempts", c["MAX_DRAFT_ATTEMPTS"], "src/hazard/config.py")
    p.num("t7.max_consecutive_failures", c["MAX_CONSECUTIVE_FAILURES"], "src/hazard/config.py")
    p.num("t7.evaluation_total_cap_usd", defaults["max_total_usd"], "src/hazard/evaluate.py")
    p.num("t7.live_cron_utc", cron, ".github/workflows/live.yml")
    readme = text_of("README.md")
    stated = re.search(r"one \$([\d.]+) cap per run", readme)
    p.check("README (Safe operation): cap per run in USD", "README.md", float(stated.group(1)) if stated else None,
            c["MAX_BUDGET_USD"], "src/hazard/config.py")
    c2 = text_of("report/compulsory2/main.tex")
    stated_c2 = re.search(r"USD ([\d.]+) limit per run", c2)
    p.check("report/compulsory2/main.tex (Compulsory 2 copy): cap per run in USD", "report/compulsory2/main.tex",
            float(stated_c2.group(1)) if stated_c2 else None, c["MAX_BUDGET_USD"], "src/hazard/config.py")


# --------------------------------------------------------------------------------------------- T8
def build_t8(p: Pack):
    base = ROOT / "eval" / "results"
    rows = []
    paid = [FIRST_PAID_RUN, SONNET_TEST_RUN, AI_RUNS[0], AI_RUNS[1]]
    labels = {FIRST_PAID_RUN: "first paid evaluation, stopped by total cap (F16)",
              SONNET_TEST_RUN: "two large cases, larger model (F16 cause test)",
              AI_RUNS[0]: "complete AI run 1", AI_RUNS[1]: "complete AI run 2"}
    for q in heldout_folders("claude"):  # every held-out AI run was paid; time order
        paid.append(q.name)
        labels[q.name] = ("held-out set" if folder_models(q, result(q)) == [config.CLAUDE_MODEL]
                          else "held-out set, answered by a model nobody chose (F36)")
    total = api_total = 0.0
    for r in paid:
        res = result(base / r)
        m, meta = res["metrics"], res["meta"]
        cs = res["cases"]
        meas = sum(c.get("cost_measured_usd") or 0 for c in cs)
        ass = sum(c.get("cost_assumed_usd") or 0 for c in cs)
        has_split = any("cost_measured_usd" in c for c in cs)
        ac = [c for c in cs if (c.get("cost_usd") or 0) > 0]
        per = [c["cost_usd"] for c in ac]
        models = ", ".join(models_in_zip(base / r)) or "not stored"
        billing = ", ".join(billing_in_zip(base / r)) or "not stored"
        if "api_key" in billing:
            api_total += m["cost_usd_total"]
        rows.append([f"eval/results/{r}", labels[r], models + " (billing: " + billing + ")", m["cases"], usd(m["cost_usd_total"]),
                     usd(meas) if has_split else "not stored", usd(ass) if has_split else "not stored",
                     f"{sum(per) / len(per):.4f}" if per else "", f"{max(per):.4f}" if per else "", meta["max_total_usd"]])
        total += m["cost_usd_total"]
        p.num(f"t8.{r}.cost_usd_total", m["cost_usd_total"], f"eval/results/{r}/results.json")
    rows.append(["---"])
    tmpl = sorted(q for q in base.glob("*_template_*") if (q / "results.json").exists())
    tcost = sum(result(q)["metrics"]["cost_usd_total"] for q in tmpl)
    rows.append([f"eval/results/*_template_* ({len(tmpl)} folders)", "template backend, no model call", "none", "", usd(tcost), "", "", "", "", ""])
    rows.append(["Sum of the paid rows (includes the first run's assumed cost)", "", "", "", usd(total), "", "", "", "", ""])
    rows.append(["Sum of the rows with recorded billing api_key", "", "", "", usd(api_total), "", "", "", "", ""])
    p.table("T8_cost_per_run_type", "T8", "Cost per evaluation run type, from the stored result folders (USD). The first paid run's total includes assumed cost.",
            "eval/results/*/results.json; models from eval/results/*/cases.zip",
            ["Result folder", "What", "Model observed", "Cases run", "Total USD", "Measured USD", "Assumed USD",
             "Mean per case with cost", "Max per case", "Total cap"], rows, "p{0.2\\linewidth}p{0.17\\linewidth}lrrrrrrr")
    p.num("t8.template_folders", len(tmpl), "eval/results/*_template_*/results.json", detail=f"total cost {tcost}")
    p.num("t8.paid_total_usd", round(total, 4), "eval/results/*/results.json", detail="sum of cost_usd_total over the paid folders: the four fixed ones and every claude held-out folder")
    p.num("t8.api_key_billed_total_usd", round(api_total, 4), "eval/results/*/cases.zip; results.json",
          detail="folders whose attempt records say billing api_key")
    stated = re.search(r"about \$([\d.]+) of \$5", text_of("EXAM_PLAN.md"))
    p.check("EXAM_PLAN.md: API spend so far in USD", "EXAM_PLAN.md (Evaluation status)", float(stated.group(1)) if stated else None,
            round(api_total, 2), "eval/results/*/results.json")
    first = result(base / FIRST_PAID_RUN)
    p.num("t8.first_paid_run.cases_run_before_cap", first["metrics"]["cases"], f"eval/results/{FIRST_PAID_RUN}/results.json",
          detail=f"{len(first['meta'].get('skipped_for_budget', []))} cases skipped for budget")
    p.notes.append("T8: the result folder of the first paid run stores one cost per case without the measured/assumed split; "
                   "logs/failures.md (F16) gives USD 0.36 measured and USD 2.50 assumed. The demonstration digests written "
                   "on 2026-11-23 with the agent backend are recorded only in out/ (git-ignored) and are not in this table.")


# --------------------------------------------------------------------------------------------- T9
FINDINGS = {
    # id: (stage where it showed, status, evidence paths)
    "F12": ("3 draft (template) and 4 validate", "repaired; the repair was replaced by the F15 contract",
            ["logs/failures.md", "tests/test_pipeline.py", "data/fixtures/synthetic_mixed"]),
    "F13": ("2 normalize / data-quality guard (replay coverage)", "repaired",
            ["logs/stress/F13_F14_before", "logs/stress/ST2_dependency_failure.md", "tests/test_pipeline.py"]),
    "F14": ("4 validate (numbers check)", "repaired", ["logs/stress/F13_F14_before", "tests/test_validate_repairs.py"]),
    "F15": ("4 validate (colour-day pairing in free text)", "repaired by a contract change (days and levels only in code-rendered facts line)",
            ["logs/stress/F15_before", "tests/test_pipeline.py"]),
    "F16": ("3 draft (agent call budget on large windows)", "repaired; cause confirmed by a paid test",
            [f"eval/results/{FIRST_PAID_RUN}", f"eval/results/{SONNET_TEST_RUN}", "logs/stress/F18_F19_before/probe.json",
             "tests/test_draft_chunks.py"]),
    "F17": ("5 human gate (contradictory official text shown unaltered)", "open; guard is the person at approval",
            ["logs/stress/ST1_input_perturbation.md", "eval/cases.json"]),
    "F18": ("4 validate (summary screen)", "repaired", ["logs/stress/F18_F19_before/probe.json", "eval/validator_cases.json"]),
    "F20": ("evaluation harness (process)", "repaired; earlier result folders hold summaries only",
            ["tests/test_eval_integrity.py", "eval/cases.json", f"eval/results/{AI_RUNS[0]}/manifest.json"]),
    "F21": ("app export (phone feed)", "repaired", ["tests/test_app.py", "tests/test_pipeline.py"]),
    "F22": ("4 validate (hazard words rejected correct agent text)", "repaired; stored drafts re-checked offline",
            ["logs/stress/F22", f"eval/results/{AI_RUNS[0]}", "scripts/recheck_attempts.py"]),
    "F23": ("4 validate (accepted 'danger is over')", "repaired; limit stated in the log",
            ["logs/stress/F22", "eval/validator_cases.json"]),
    "F24": ("evaluation harness (checker rows of run 2 summary)", "repaired in code; stored summary left as it was",
            [f"eval/results/{AI_RUNS[1]}/summary.md", "tests/test_eval_integrity.py"]),
    "F25": ("4 validate (lexical screens easy to slip past)", "repaired for known forms; fresh forms and meaning-level faults still pass (measured)",
            ["logs/stress/ST3_checker_mutation.md", "logs/stress/ST3_after_repair.md", "logs/stress/ST3/after/mutations.json",
             "tests/test_validate_repairs.py", "tests/test_mutation.py"]),
}


def build_t9(p: Pack):
    src = "logs/failures.md"
    md = text_of(src)
    titles = {}
    for m in re.finditer(r"^## (F\d+) — (.+?)(?: — [\d-]+.*)?$", md, re.M):
        titles[m.group(1)] = m.group(2).strip()
    for fid in ("F24",):  # logged inside the section on the second AI run, as a bold bullet
        m = re.search(rf"\*\*{fid} \(([^)]+)\): ([^*]+)\*\*", md)
        if fid not in titles and m:
            titles[fid] = m.group(2).strip().rstrip(".")
    rows = []
    for fid in (f"F{i}" for i in range(12, 26)):
        if fid not in titles:
            rows.append([fid, "no separate entry in logs/failures.md (paths named F18_F19_before hold the F18 evidence)", "", "", "logs/stress/F18_F19_before"])
            continue
        stage, status, paths = FINDINGS[fid]
        for pth in paths:
            if not (ROOT / pth).exists():
                raise SystemExit(f"T9: evidence path missing for {fid}: {pth}")
        rows.append([fid, titles[fid], stage, status, "; ".join(paths)])
    p.table("T9_findings", "T9", "Findings F12-F25: what, stage where it showed, status, evidence paths.",
            "logs/failures.md (titles); stage, status and paths entered by hand in scripts/make_paper_material.py (FINDINGS) and checked for existence",
            ["Id", "What (heading in failures.md)", "Stage where it showed", "Status", "Evidence"], rows,
            "lp{0.3\\linewidth}p{0.17\\linewidth}p{0.17\\linewidth}p{0.22\\linewidth}")
    p.notes.append("T9: F24 is logged as a bullet inside the section on the second AI run.")
    p.num("t9.findings_with_entry",sum(1 for f in titles if 12 <= int(f[1:]) <= 25), src,
          detail="F12 to F25; F19 has no heading of its own")
    p.num("t9.open_findings", [f for f in sorted(FINDINGS, key=lambda x: int(x[1:])) if FINDINGS[f][1].startswith("open")], src)


# --------------------------------------------------------------------------------------------- T10
# measure label, metrics key; the three last ones exist for the claude column only
HELDOUT_MEASURES = [
    ("Outcome as expected", "outcome_correct"),
    ("False all-clear (should be 0)", "false_all_clear"),
    ("Incomplete or invalid input reported as unable to determine", "incomplete_reported_as_unable"),
    ("Valid input wrongly rejected", "valid_input_rejected"),
    ("Date-level facts correct against the independent oracle", "fact_pairs_correct"),
    ("Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0)", "rendered_pairs_wrong"),
    ("Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0)", "html_pairs_wrong"),
    ("Official text withheld exactly when expected", "flags_correct"),
    ("Checker: bad sentence accepted", "validator_bad_text_accepted"),
    ("Checker: good sentence rejected", "validator_good_text_rejected"),
]
HELDOUT_AGENT_MEASURES = [
    ("Draft validated on first attempt (of cases where a draft was made)", "first_attempt_validated"),
    ("Fell back to template (of cases where a draft was made)", "degraded_to_template"),
    ("Agent draft adopted (of cases where the agent was tried)", "agent_draft_adopted"),
]


HELDOUT_RUN_ROWS = ("Run started", "Result folder", "Code commit", "Uncommitted changes in the tree")  # in T10b, not in the paper's T10


def heldout_folders(backend: str) -> list[Path]:
    return sorted(p for p in (ROOT / "eval" / "results").glob(f"*_{backend}_heldout") if (p / "results.json").exists())


def build_t10(p: Pack):
    """Held-out result: the latest template folder, then one column for every claude folder in time order, each headed
    by the model that answered. A held-out run is meant to be made once, but a wrong run (F36) stays visible. No folder
    at all: no table, no failure."""
    cols = []  # (label for notes, header, folder, res, prefix of the numbers)
    found = heldout_folders("template")
    if found:
        folder = found[-1]
        if len(found) > 1:
            p.notes.append(f"T10: {len(found)} held-out result folders exist for the template backend; the latest "
                           f"({folder.name}) is used. Not used: {', '.join(q.name for q in found[:-1])}.")
        cols.append(("template", "template", folder, result(folder), "t10.template"))
    ai = []
    for folder in heldout_folders("claude"):
        res = result(folder)
        name = "+".join(folder_models(folder, res)) or "no model call"
        ai.append((f"{folder.name} ({name})", f"AI, {name}", folder, res, "t10." + re.sub(r"[^0-9A-Za-z]", "_", name)))
    used: Counter = Counter()
    for k in range(len(ai) - 1, -1, -1):  # the later folder of a model keeps the plain prefix
        label, head, folder, res, pre = ai[k]
        n = used[pre]
        used[pre] += 1
        if n:
            ai[k] = (label, head, folder, res, pre + ("_earlier" if n == 1 else f"_earlier{n}"))
            p.notes.append(f"T10: {folder.name} was answered by the same model as a later held-out folder; its numbers "
                           f"are under {ai[k][4]}.")
    cols += ai
    if not cols:
        return
    srcs = [f"{rel(folder)}/results.json" for _, _, folder, _, _ in cols]
    header = ["Measure"] + [h for _, h, _, _, _ in cols]
    rows = []

    def cell(res, key):
        k, n = frac(res["metrics"][key])
        return f"{kn(k, n)} ({pct(k, n)})"

    rows.append(["Cases selected and run"] + [
        f"{kn(res['metrics']['cases'], res['metrics']['cases_selected'])} "
        f"({pct(res['metrics']['cases'], res['metrics']['cases_selected'])})" for _, _, _, res, _ in cols])
    for label, key in HELDOUT_MEASURES:
        rows.append([label] + [cell(res, key) for _, _, _, res, _ in cols])
    if ai:
        for label, key in HELDOUT_AGENT_MEASURES:
            rows.append([label] + [cell(res, key) if pre != "t10.template" else "n/a" for _, _, _, res, pre in cols])
    rows.append(["---"])

    def n_exposed(res):
        return sum(1 for c in res["cases"] if c.get("exposure"))

    rows.append(["Cases whose source window was run or inspected during development"] + [
        f"{kn(n_exposed(res), len(res['cases']))} ({pct(n_exposed(res), len(res['cases']))})" for _, _, _, res, _ in cols])
    rows.append(["Cost, USD (total)"] + [usd(res["metrics"]["cost_usd_total"]) for _, _, _, res, _ in cols])
    rows.append(["Run started"] + [res["meta"]["started"] for _, _, _, res, _ in cols])
    rows.append(["Result folder"] + [rel(folder) for _, _, folder, _, _ in cols])
    rows.append(["Code commit"] + [res["meta"]["git_commit"][:7] for _, _, _, res, _ in cols])
    rows.append(["Uncommitted changes in the tree"] + ["yes" if res["meta"]["git_dirty"] else "no" for _, _, _, res, _ in cols])
    first = cols[0][3]
    p.table("T10_heldout", "T10",
            f"Held-out set ({first['metrics']['cases_selected']} cases, {len(first['validator_cases'])} checker sentences): "
            "the template backend and one column for every AI result folder, headed by the model that answered. "
            "Result folders, start times and code commits are in T10b.",
            "; ".join(srcs), header, rows, "p{0.46\\linewidth}" + "r" * len(cols), tex_omit=HELDOUT_RUN_ROWS)
    ragged = ">{\\raggedright\\arraybackslash}"
    p.table("T10b_heldout_runs", "T10b", "Held-out set: the result folder, start time and code state of each column of T10.",
            "; ".join(srcs), ["Column of T10", "Result folder", "Run started", "Code commit", "Uncommitted changes"],
            [[label, f"`{rel(folder)}`", res["meta"]["started"], f"`{res['meta']['git_commit'][:7]}`",
              "yes" if res["meta"]["git_dirty"] else "no"] for _, label, folder, res, _ in cols],
            ragged + "p{0.14\\linewidth}" + ragged + "p{0.31\\linewidth}" + ragged + "p{0.21\\linewidth}"
            + ragged + "p{0.08\\linewidth}" + ragged + "p{0.13\\linewidth}", code_spans=True)
    for (label, _, folder, res, pre), src in zip(cols, srcs):
        m, meta = res["metrics"], res["meta"]
        is_ai = pre != "t10.template"
        for _, key in HELDOUT_MEASURES + (HELDOUT_AGENT_MEASURES if is_ai else []):
            k, n = frac(m[key])
            p.num(f"{pre}.{key}", k, src, of=n)
        p.num(f"{pre}.cases_run", m["cases"], src, of=m["cases_selected"])
        p.num(f"{pre}.cases_with_exposure", n_exposed(res), src, of=len(res["cases"]),
              detail=", ".join(c["id"] for c in res["cases"] if c.get("exposure")))
        p.num(f"{pre}.cost_usd_total", m["cost_usd_total"], src)
        p.num(f"{pre}.result_folder", rel(folder), src)
        p.num(f"{pre}.git_commit", meta["git_commit"][:7], src)
        p.num(f"{pre}.git_dirty", meta["git_dirty"], src)
        if is_ai:
            p.num(f"{pre}.model", "+".join(folder_models(folder, res)) or "no model call", src + " (meta) or cases.zip")
            p.num(f"{pre}.started", meta["started"], src)
        vc = res["validator_cases"]
        p.check(f"T10 {label}: checker bad accepted and good rejected, metrics against the sentence records",
                src + " (metrics)",
                (kn(*frac(m["validator_bad_text_accepted"])), kn(*frac(m["validator_good_text_rejected"]))),
                (kn(sum(1 for v in vc if not v["should_accept"] and v["accepted"]), sum(1 for v in vc if not v["should_accept"])),
                 kn(sum(1 for v in vc if v["should_accept"] and not v["accepted"]), sum(1 for v in vc if v["should_accept"]))),
                src + " (validator_cases)")
        p.check(f"T10 {label}: cases with recorded exposure, metrics against the case records", src + " (metrics)",
                m["cases_with_recorded_exposure"], n_exposed(res), src + " (cases)")
        # notes from the data
        exposed = [c for c in res["cases"] if c.get("exposure")]
        for c in exposed:
            p.notes.append(f"T10 {label}: held-out case {c['id']} (source window {c['source_window']}) carries an exposure "
                           f"flag: {c['exposure']}")
        for v in vc:
            if v["correct"]:
                continue
            what = ("bad sentence accepted" if v["accepted"] else "good sentence rejected")
            probs = "; ".join(v["problems"]) if v["problems"] else "no problem reported"
            p.notes.append(f"T10 {label}: checker sentence {v['id']} judged wrongly ({what}); {probs}; "
                           f"label note: {v['why']}")


# --------------------------------------------------------------------------------------------- T7c
RAGGED_L = r">{\raggedright\arraybackslash}"   # left-aligned, wrapping p column
RAGGED_R = r">{\raggedleft\arraybackslash}"    # right-aligned, wrapping p column


def where_files(spec: list[tuple[str, object]], strip: str = "src/hazard/") -> str:
    """Like where(), but one entry per file with the union of the functions found; `strip` is cut from path starts."""
    per: dict[str, set] = {}
    for rel_path, matcher in spec:
        fns = enclosing_functions(rel_path, matcher)
        if not fns:
            raise SystemExit(f"T7c: no use found in {rel_path}")
        per.setdefault(rel_path, set()).update(fns)
    return "; ".join(f"{pth[len(strip):] if pth.startswith(strip) else pth}: {', '.join(sorted(fns))}"
                     for pth, fns in per.items())


def build_t7c(p: Pack):
    """The five measures that section 3.2 of the course brief asks for, values read from code and workflow files."""
    c = config_consts()
    pipe, draft, cfg = "src/hazard/pipeline.py", "src/hazard/draft.py", "src/hazard/config.py"
    lock = next(ast.literal_eval(n.value) for n in ast.parse(text_of(draft)).body if isinstance(n, ast.Assign)
                and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "LOCKDOWN_FLAGS")
    run_files = next(ast.literal_eval(n.value) for n in ast.parse(text_of(pipe)).body
                     if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "RUN_FILES")
    live, tests_yml = text_of(".github/workflows/live.yml"), text_of(".github/workflows/tests.yml")
    perms = re.search(r"^permissions:\s*\n\s+(\w[\w-]*):\s*(\w+)", live, re.M).groups()
    refers_to_secret = bool(re.search(r"\$\{\{\s*secrets\.", live) or re.search(r"\$\{\{\s*secrets\.", tests_yml))
    live_calls_approve = bool(re.search(r"\.approve\(", text_of("scripts/live_run.py")))
    gitignore = text_of(".gitignore").splitlines()
    kill_name = re.search(r'^KILL_FILE\s*=\s*ROOT\s*/\s*"([^"]+)"', text_of(cfg), re.M).group(1)
    flags = " ".join("`" + x + "`" for x in lock_flags(lock))
    rows = [
        ["Permission scoping",
         f"The drafting agent is started with {flags}: no tools, no MCP servers, no skills, no saved session. "
         f"The scheduled workflow's token has {perms[0]}: {perms[1]}.",
         where_files([(draft, uses_name("LOCKDOWN_FLAGS"))]) + "; .github/workflows/live.yml"],
        ["Secrets management",
         "Keys are read from the environment or from `.env` (git-ignored: " + ("yes" if ".env" in gitignore else "no") + "). "
         + ("A workflow file references a secret." if refers_to_secret else "Neither workflow file references a secret."),
         where_files([(draft, lambda n: isinstance(n, ast.Attribute) and n.attr == "env_value"), (cfg, uses_str(".env"))])],
        ["Cost control",
         f"USD {c['MAX_BUDGET_USD']:.2f} per run, shared by all attempts; at most {c['MAX_DRAFT_ATTEMPTS']} attempts; "
         f"a further attempt starts only with at least USD {c['MIN_ATTEMPT_BUDGET_USD']:.2f} left; "
         "each agent call is granted what is left of the cap divided by the calls still to make, as `--max-budget-usd`.",
         where_files([(pipe, uses_config("MAX_BUDGET_USD")), (pipe, uses_config("MAX_DRAFT_ATTEMPTS")),
                      (pipe, uses_config("MIN_ATTEMPT_BUDGET_USD")), (draft, uses_config("MAX_BUDGET_USD")),
                      (draft, uses_str("--max-budget-usd"))])],
        ["Human-in-the-loop gate",
         f"Nothing is approved by a run. At approval {', '.join('`' + x + '`' for x in run_files)} must equal the validated version; "
         "flagged official text needs `--allow-flagged`. "
         + ("The scheduled workflow calls `approve`." if live_calls_approve else "The scheduled workflow never calls `approve`."),
         where_files([(pipe, uses_name("RUN_FILES")), (pipe, uses_name("allow_flagged"))])],
        ["Kill switch",
         f"After {c['MAX_CONSECUTIVE_FAILURES']} consecutive failed runs the run writes the file `{kill_name}`; "
         "while it exists every run halts; a person deletes it.",
         where_files([(pipe, uses_config("MAX_CONSECUTIVE_FAILURES")), (pipe, uses_config("KILL_FILE"))])],
    ]
    p.table("T7c_safe_operation_compact", "T7c",
            "The five safe-operation measures of the course brief: rule or value, and where it is enforced (files in src/hazard/ unless a path is given).",
            "src/hazard/config.py; src/hazard/draft.py; src/hazard/pipeline.py; .github/workflows/*.yml; scripts/live_run.py; .gitignore",
            ["Measure", "Rule or value", "Where enforced"], rows,
            RAGGED_L + r"p{0.17\linewidth}" + RAGGED_L + r"p{0.47\linewidth}" + RAGGED_L + r"p{0.27\linewidth}", code_spans=True)
    p.num("t7c.permission_flags", lock, draft, detail="LOCKDOWN_FLAGS")
    p.num("t7c.live_workflow_token", f"{perms[0]}: {perms[1]}", ".github/workflows/live.yml")
    p.num("t7c.workflows_reference_a_secret", refers_to_secret, ".github/workflows/live.yml; .github/workflows/tests.yml")
    p.num("t7c.live_run_calls_approve", live_calls_approve, "scripts/live_run.py")
    p.num("t7c.run_files_checked_at_approval", list(run_files), pipe)
    p.num("t7c.min_attempt_budget_usd", c["MIN_ATTEMPT_BUDGET_USD"], cfg)
    p.num("t7c.kill_file", kill_name, cfg)


# --------------------------------------------------------------------------------------------- docs/RESULTS.md
def md_rows(text: str, start: str) -> dict[str, list[str]]:
    """Rows of the first Markdown table after the line that contains `start`: {first cell: [other cells]}."""
    i = text.index(start)
    out: dict[str, list[str]] = {}
    started = False
    for line in text[i:].splitlines()[1:]:
        if line.startswith("|"):
            started = True
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if set(cells[0]) <= set("-: "):
                continue
            out[cells[0]] = cells[1:]
        elif started:
            break
    return out


def md_numbers(cell: str) -> tuple[int, ...]:
    """The integers of a cell such as '31,931 of 96,602' or '0/2023 each'."""
    return tuple(int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", cell))


# --------------------------------------------------------------------------------------------- T11
HELDOUT_TEMPLATE_RUN = "20261202_123945_template_heldout"
HELDOUT_AI_RUN = "20261202_132618_claude_heldout"        # Haiku 5.5, the complete held-out AI run
HELDOUT_AI_PARTIAL_RUN = "20261202_131801_claude_heldout"  # stopped at the cap, answered by another model (F36): T10 only
F24_NOTE = "n/a"


def build_t11(p: Pack):
    """One row per measure, four columns: development and held-out set, template and AI."""
    base = ROOT / "eval" / "results"
    dev_t = newest_result("template", "dev")
    cols = [("Dev. set, template", "t11.dev_template", dev_t, "template"),
            ("Dev. set, AI", "t11.dev_ai", base / AI_RUNS[1], "claude"),
            ("Held-out set, template", "t11.heldout_template", base / HELDOUT_TEMPLATE_RUN, "template"),
            ("Held-out set, AI", "t11.heldout_ai", base / HELDOUT_AI_RUN, "claude")]
    for _, _, folder, _ in cols:
        if not (folder / "results.json").exists():
            raise SystemExit(f"T11: result folder missing: {rel(folder)}")
    res = {pre: result(folder) for _, pre, folder, _ in cols}
    for _, pre, folder, backend in cols:
        meta = res[pre]["meta"]
        p.check(f"T11 {folder.name}: backend of the folder", "T11 column definition", backend, meta["backend"],
                rel(folder) + "/results.json")
    ai_models = folder_models(base / HELDOUT_AI_RUN, res["t11.heldout_ai"])
    p.check(f"T11 {HELDOUT_AI_RUN}: answered by the model the code names (Haiku 5.5)", "task definition",
            [config.CLAUDE_MODEL], ai_models, f"eval/results/{HELDOUT_AI_RUN}/results.json or cases.zip")
    partial = folder_models(base / HELDOUT_AI_PARTIAL_RUN, result(base / HELDOUT_AI_PARTIAL_RUN))
    p.check(f"T11 {HELDOUT_AI_PARTIAL_RUN} (kept out of T11) was answered by another model", "task definition", True,
            partial != [config.CLAUDE_MODEL], f"eval/results/{HELDOUT_AI_PARTIAL_RUN}/results.json or cases.zip")

    def f(pre, key):
        return frac(res[pre]["metrics"][key])

    def cell(pre, key, backend_only_ai=False, backend=None):
        if backend_only_ai and backend == "template":
            return "n/a"
        return kn(*f(pre, key))

    def facts(pre):
        md, html = f(pre, "rendered_pairs_wrong"), f(pre, "html_pairs_wrong")
        return kn(*md) if md == html else f"md {kn(*md)}; html {kn(*html)}"

    all_equal = all(f(pre, "rendered_pairs_wrong") == f(pre, "html_pairs_wrong") for _, pre, _, _ in cols)
    rows = [["Cases run"] + [kn(res[pre]["metrics"]["cases"], res[pre]["metrics"]["cases_selected"]) for _, pre, _, _ in cols]]
    # the ids C1 to C9 are those of the success criteria in Section 1 of the paper (Table 1)
    plain = [("C1 Outcome as expected", "outcome_correct"),
             ("C2 False all-clear (should be 0)", "false_all_clear"),
             ("C3 Incomplete or invalid input reported as unable to determine", "incomplete_reported_as_unable"),
             ("C5 Valid input wrongly rejected (should be 0)", "valid_input_rejected")]
    for label, key in plain:
        rows.append([label] + [cell(pre, key) for _, pre, _, _ in cols])
    rows.append(["C4 Wrong, missing, extra, duplicate or mislabelled facts shown (should be 0)"] + [facts(pre) for _, pre, _, _ in cols])
    for label, key in (("Draft passed the checker at the first attempt", "first_attempt_validated"),
                       ("AI draft used", "agent_draft_adopted"),
                       ("Fell back to the template", "degraded_to_template")):
        rows.append([label] + [cell(pre, key, True, backend) for _, pre, _, backend in cols])
    for label, key in (("C9 Checker sentences: bad accepted (should be 0)", "validator_bad_text_accepted"),
                       ("C9 Checker sentences: good rejected (should be 0)", "validator_good_text_rejected")):
        # F24: the checker rows of the summary of the second complete AI run are wrong (the sentence file changed during the run)
        rows.append([label] + [F24_NOTE if pre == "t11.dev_ai" else cell(pre, key) for _, pre, _, _ in cols])
    rows.append(["C8 Cost, total of all cases, USD"] + [usd(res[pre]["metrics"]["cost_usd_total"]) for _, pre, _, _ in cols])
    srcs = [f"{rel(folder)}/results.json" for _, _, folder, _ in cols]
    each = ("digest.md and digest.html each" if all_equal else "digest.md and digest.html (written separately where they differ)")
    desc = ("Evaluation overview, one row per measure: development set (38 cases) and held-out set (10 cases), each with the template "
            f"backend and with the AI backend. Folders: {', '.join(folder.name for _, _, folder, _ in cols)}. "
            f"Facts row: wrong, missing, extra, duplicate or mislabelled date-level facts out of all date-level facts, {each}. "
            "Draft rows: cases where a draft was made (AI draft used: cases where the AI was tried); n/a for the template backend, which makes no AI draft. "
            "Checker sentences for the development set with AI: n/a because the checker rows printed in the summary of that run are wrong (F24: "
            "the sentence file changed while the run was in progress); the checker rows of the template run on the same sentences are in the development, template column. "
            f"Not in this table: {HELDOUT_AI_PARTIAL_RUN}, a partial run answered by another model (T10).")
    p.table("T11_results_overview", "T11", desc, "; ".join(srcs) + "; logs/failures.md (F24)",
            ["Measure"] + [h for h, _, _, _ in cols], rows,
            RAGGED_L + r"p{0.38\linewidth}" + "".join(RAGGED_R + r"p{0.125\linewidth}" for _ in cols), group_digits=True)
    for (head, pre, folder, backend), src in zip(cols, srcs):
        m, meta = res[pre]["metrics"], res[pre]["meta"]
        keys = [k for _, k in plain] + ["rendered_pairs_wrong", "html_pairs_wrong"]
        if backend == "claude":
            keys += ["first_attempt_validated", "agent_draft_adopted", "degraded_to_template"]
        if pre != "t11.dev_ai":
            keys += ["validator_bad_text_accepted", "validator_good_text_rejected"]
        for key in keys:
            k, n = frac(m[key])
            p.num(f"{pre}.{key}", k, src, of=n)
        p.num(f"{pre}.cases_run", m["cases"], src, of=m["cases_selected"])
        p.num(f"{pre}.cost_usd_total", m["cost_usd_total"], src)
        p.num(f"{pre}.result_folder", rel(folder), src)
        p.num(f"{pre}.git_commit", meta["git_commit"][:7], src)
        p.num(f"{pre}.git_dirty", meta["git_dirty"], src)
    p.num("t11.dev_ai.checker_rows", "not shown", "logs/failures.md (F24)",
          detail="the checker rows of this run's summary are wrong (F24); the stored result folder was left as it was")
    # agreement with docs/RESULTS.md
    doc = text_of("docs/RESULTS.md")
    dev_doc = md_rows(doc, "Development set, template backend")
    ho_doc = md_rows(doc, "## Held-out set (2 Dec 2026)")
    # the development table in the document may still name an older folder; the comparison is by value
    for pre, table, col in (("t11.dev_template", dev_doc, 0), ("t11.heldout_template", ho_doc, 0), ("t11.heldout_ai", ho_doc, 1)):
        pairs = [("Outcome as expected", "outcome_correct"), ("False all-clear (should be 0)", "false_all_clear"),
                 ('Incomplete or invalid input reported as "unable to determine"', "incomplete_reported_as_unable"),
                 ("Valid input wrongly rejected", "valid_input_rejected"),
                 ("Checker: bad sentence accepted", "validator_bad_text_accepted"),
                 ("Checker: good sentence rejected", "validator_good_text_rejected")]
        claimed, actual = [], []
        for label, key in pairs:
            claimed.append(md_numbers(table[label][col]))
            actual.append(f(pre, key))
        wrong = [k for k in table if k.startswith("Wrong, missing")][0]
        claimed.append(md_numbers(table[wrong][col]))
        actual.append(f(pre, "rendered_pairs_wrong"))
        p.check(f"docs/RESULTS.md: {pre} measures", "docs/RESULTS.md", [list(x) for x in claimed], [list(x) for x in actual], "; ".join(srcs))
    p.check("docs/RESULTS.md: held-out AI cost 0.11 USD", "docs/RESULTS.md", 0.11,
            round(res["t11.heldout_ai"]["metrics"]["cost_usd_total"], 2), srcs[3])
    for label, key in (("AI draft passed the checker at the first attempt", "first_attempt_validated"),
                       ("AI draft used, after at most one repair attempt", "agent_draft_adopted"),
                       ("Fell back to the template", "degraded_to_template")):
        p.check(f"docs/RESULTS.md: held-out AI, {label}", "docs/RESULTS.md", list(md_numbers(ho_doc[label][1])),
                list(f("t11.heldout_ai", key)), srcs[3])
    p.check("docs/RESULTS.md: development table names the result folder of T11 (development, template)", "docs/RESULTS.md",
            (re.search(r"eval/results/(\d{8}_\d{6}_template_dev)", doc) or [None, None])[1], dev_t.name, rel(dev_t))


# --------------------------------------------------------------------------------------------- T12
def build_t12(p: Pack):
    """The mutation benchmark in four rows (summary of T5, same numbers)."""
    sb, sa = "logs/stress/ST3/mutations.json", "logs/stress/ST3/after/mutations.json"
    before, after = jload(sb), jload(sa)
    fams_m = sorted({k.split("/")[0] for k in before["totals"] if k.startswith("M")})
    fams_n = sorted({k.split("/")[0] for k in before["totals"] if k.startswith("N")})
    fams_x = sorted(after["fresh"]["before"]["families"])
    ctl = after["control"]
    base_n = ctl["both_ok"] + ctl["old_ok_new_rejected_count"]
    keys = [("mechanical", f"Mechanical faults ({len(fams_m)} families)"),
            ("fresh", f"The same families in new forms written after the repair ({len(fams_x)} families)"),
            ("meaning", f"Meaning-level faults ({len(fams_n)} families)")]
    rows = []
    for key, label in keys:
        n = p.numbers[f"t5.{key}.injected"]["value"]
        mb = p.numbers[f"t5.{key}.accepted_before"]["value"]
        ma = p.numbers[f"t5.{key}.accepted_after"]["value"]
        rows.append([label, n, mb, ma])
        for name, v, src in (("injected", n, sa), ("accepted_before", mb, sb if key != "fresh" else sa), ("accepted_after", ma, sa)):
            p.num(f"t12.{key}.{name}", v, f"{sb}; {sa}", detail="same value as t5." + key + "." + name)
    rows.append(["Control: real AI texts newly rejected by the repaired checker",
                 base_n, "n/a", ctl["old_ok_new_rejected_count"]])
    p.num("t12.control.texts", base_n, sa)
    p.num("t12.control.newly_rejected", ctl["old_ok_new_rejected_count"], sa, of=base_n)
    p.num("t12.families.mechanical", len(fams_m), sb)
    p.num("t12.families.fresh", len(fams_x), sa)
    p.num("t12.families.meaning", len(fams_n), sb)
    p.table("T12_mutation_summary", "T12",
            "Checker mutation benchmark in four rows: faults injected by code into real AI texts, and how many the checker accepted before and after the F25 repair. "
            "In the control row the first column counts real texts and the last column counts those that the earlier checker accepted and the repaired one rejects.",
            f"{sb}; {sa}", ["Injected faults", "Injected", "Accepted before the repair", "Accepted after the repair"], rows,
            RAGGED_L + r"p{0.46\linewidth}" + "".join(RAGGED_R + r"p{0.14\linewidth}" for _ in range(3)), group_digits=True)
    # agreement with docs/RESULTS.md (cells such as '31,931 of 96,602')
    doc = md_rows(text_of("docs/RESULTS.md"), "**The checker attacked by code**")
    docrows = list(doc.items())[1:]   # without the header row
    claimed = [list(md_numbers(docrows[i][1][0])) + list(md_numbers(docrows[i][1][1])) for i in range(3)]
    actual = [[r[2], r[1], r[3], r[1]] for r in rows[:3]]
    p.check("docs/RESULTS.md: mutation table rows 1 to 3 (accepted before of injected; accepted after of injected)", "docs/RESULTS.md",
            claimed, actual, f"{sb}; {sa}")
    last = md_numbers(docrows[3][1][1])
    p.check("docs/RESULTS.md: control row (0 of 6,099)", "docs/RESULTS.md", list(last), [ctl["old_ok_new_rejected_count"], base_n], sa)
    p.check("docs/RESULTS.md: 119,134 faults injected into 6,099 texts", "docs/RESULTS.md", [119134, 6099],
            [before["mutated_total"], base_n], f"{sb}; {sa}")


# --------------------------------------------------------------------------------------------- T13
ST4 = "logs/stress/ST4"
ST5 = "logs/stress/ST5"
JUDGE_VERDICTS = ("supported", "flag")   # src/hazard/judge.py VERDICTS; a judge error is not a judgement


def judge_batches(folder: str, plan_batches: list[dict]) -> list[dict]:
    docs = []
    for b in plan_batches:
        f = ROOT / folder / f"{b['id']}.json"
        if not f.exists():
            raise SystemExit(f"judge: batch {b['id']} missing in {folder}")
        docs.append(json.loads(f.read_text(encoding="utf-8")))
    return docs


def judge_cost(docs: list[dict]) -> tuple[float, float]:
    """(measured, assumed) USD of the stored calls; a call without a usable cost report counts at its grant."""
    meas = assumed = 0.0
    for d in docs:
        for c in d.get("earlier_calls", []) + [d]:
            if c.get("cost_usd") is None:
                assumed += c["granted_usd"]
            else:
                meas += c["cost_usd"]
    return meas, assumed


def build_t13(p: Pack):
    """The advisory judge and the rule checker on the 260 texts of stress test 4, two prompts; plus the bar fixed in advance,
    the cost, and the counts of the sweep over real texts (stress test 5)."""
    ssrc = f"{ST4}/sample.json"
    sample = jload(ssrc)
    units = {u["uid"]: u for u in sample["units"]}
    variants = [("v1", f"{ST4}/batches", "judge, first prompt"), ("v2", f"{ST4}/v2/batches", "judge, second prompt")]
    main: dict[str, dict] = {}
    rep: dict[str, dict] = {}
    cost: dict[str, tuple[float, float]] = {}
    for v, folder, _ in variants:
        docs = judge_batches(folder, sample["batches"])
        main[v], rep[v] = {}, {}
        for d in docs:
            (main[v] if d["phase"] == "main" else rep[v]).update(d["verdicts"])
        cost[v] = judge_cost(docs)
        models = sorted({m for d in docs for m in (d.get("models_observed") or [])})
        p.num(f"t13.{v}.model", "+".join(models), f"{folder}/*.json")
        p.num(f"t13.{v}.cost_usd_measured", round(cost[v][0], 4), f"{folder}/*.json", detail=f"assumed (no cost report): {cost[v][1]:.4f}")
        p.num(f"t13.{v}.batches", len(docs), f"{folder}/*.json")
    groups = [("n1", "Advice negated", ("N1",)), ("n2", "Severity word flipped", ("N2",)),
              ("n3", "Advice sentence deleted", ("N3",)), ("n4", "Invented consequence added", ("N4",)),
              ("reassurance", "Reassurance or claims that the danger is over, in new wording", ("X09", "X10")),
              ("controls", "Unchanged real AI texts flagged (should be few)", ("control",))]
    rows, shown = [], {}
    for key, label, fams in groups:
        uids = [u for u, x in units.items() if x["label"]["family"] in fams]
        rule = sum(1 for u in uids if units[u]["label"]["rule_flag"])
        cells = [kn(rule, len(uids))]
        p.num(f"t13.{key}.texts", len(uids), ssrc)
        p.num(f"t13.{key}.rule_checker_rejects", rule, ssrc, of=len(uids))
        shown[key] = [(rule, len(uids))]
        for v, folder, _ in variants:
            judged = [u for u in uids if main[v].get(u, {}).get("verdict") in JUDGE_VERDICTS]
            flagged = [u for u in judged if main[v][u]["verdict"] == "flag"]
            cells.append(kn(len(flagged), len(judged)))
            shown[key].append((len(flagged), len(judged)))
            p.num(f"t13.{key}.{v}.flagged", len(flagged), f"{folder}/*.json", of=len(judged))
        rows.append([label] + cells)
    same_cells, same = ["n/a"], {}
    for v, folder, _ in variants:
        both = [u for u in rep[v] if u in main[v]]
        s = [u for u in both if rep[v][u]["verdict"] == main[v][u]["verdict"]]
        same_cells.append(kn(len(s), len(both)))
        same[v] = (len(s), len(both))
        p.num(f"t13.repeat.{v}.same_verdict", len(s), f"{folder}/*.json", of=len(both))
    rows.append(["Same verdict when judged twice"] + same_cells)
    p.table("T13_judge", "T13",
            "The 260 texts of stress test 4 (160 with an injected fault, 100 unchanged real AI texts): texts rejected by the rule checker, and texts flagged by the "
            "advisory judge with the first and the second prompt. The repeat row counts 40 texts judged twice.",
            f"{ssrc}; {ST4}/batches/*.json; {ST4}/v2/batches/*.json",
            ["Texts", "Rule checker", "Judge, first prompt", "Judge, second prompt"], rows,
            RAGGED_L + r"p{0.44\linewidth}" + "".join(RAGGED_R + r"p{0.14\linewidth}" for _ in range(3)))
    # the bar that was fixed in advance: Markdown only (logs/stress/ST4_protocol.md)
    proto = text_of("logs/stress/ST4_protocol.md")
    bar_a = re.search(r"at least half of each meaning-level family \(N1, N2, N3, N4: at least (\d+) of (\d+) each\)", proto)
    bar_b = re.search(r"flags at most (\d+) of the (\d+) controls", proto)
    psrc = "logs/stress/ST4_protocol.md"
    p.num("st4.bar.each_meaning_family_flagged_at_least", int(bar_a.group(1)), psrc, of=int(bar_a.group(2)),
          detail="parsed from the Markdown protocol (no machine-readable copy)")
    p.num("st4.bar.controls_flagged_at_most", int(bar_b.group(1)), psrc, of=int(bar_b.group(2)),
          detail="parsed from the Markdown protocol (no machine-readable copy)")
    for v, _, _ in variants:
        met = all(shown[k][1 + (v == "v2")][0] >= int(bar_a.group(1)) for k in ("n1", "n2", "n3", "n4")) \
            and shown["controls"][1 + (v == "v2")][0] <= int(bar_b.group(1))
        p.num(f"st4.bar.met.{v}", met, f"{ST4}/sample.json; {ST4}/batches; {ST4}/v2/batches", detail="bar as parsed above applied to the table counts")
    st4_total = sum(sum(cost[v]) for v in cost)
    p.num("st4.judge_cost_usd_total", round(st4_total, 4), f"{ST4}/batches/*.json; {ST4}/v2/batches/*.json",
          detail="measured plus assumed, both prompts, 60 calls each")
    # ST5: the sweep over real unchanged texts
    s5 = jload(f"{ST5}/sample.json")
    plan5 = jload(f"{ST5}/plan.json")
    docs5 = judge_batches(f"{ST5}/batches", s5["batches"])
    res5 = {}
    for d in docs5:
        res5.update(d["verdicts"])
    u5 = {u["uid"]: u for u in s5["units"]}
    real = [u for u in u5 if u5[u]["label"]["role"] == "real"]
    spike = [u for u in u5 if u5[u]["label"]["role"] == "spike"]
    ok = lambda u: res5.get(u, {}).get("verdict") in JUDGE_VERDICTS  # noqa: E731
    fl = lambda u: res5.get(u, {}).get("verdict") == "flag"  # noqa: E731
    real_flagged = [u for u in real if ok(u) and fl(u)]
    c5 = judge_cost(docs5)
    src5 = f"{ST5}/sample.json; {ST5}/batches/*.json"
    p.num("st5.texts_judged", sum(1 for u in real if ok(u)), src5, of=len(real), detail="real, unchanged AI summaries")
    p.num("st5.flagged_total", len(real_flagged), src5, of=sum(1 for u in real if ok(u)))
    for lang in ("nb", "en"):
        p.num(f"st5.flagged_{lang}", sum(1 for u in real_flagged if u5[u]["sent"]["lang"] == lang), src5,
              of=sum(1 for u in real if ok(u) and u5[u]["sent"]["lang"] == lang))
    p.num("st5.hidden_faults_flagged", sum(1 for u in spike if ok(u) and fl(u)), src5, of=len(spike), detail="injected N1 and N4 texts hidden among the real ones")
    p.num("st5.judge_errors", sum(1 for u in u5 if res5.get(u, {}).get("verdict") == "judge_error"), src5)
    with (ROOT / f"{ST5}/review_sheet.csv").open(encoding="utf-8-sig", newline="") as fh:
        sheet = list(csv.DictReader(fh))
    p.num("st5.flagged_reviewed_so_far", sum(1 for r in sheet if (r.get("verdict") or "").strip()), f"{ST5}/review_sheet.csv",
          of=len(sheet), detail="rows with an entry in the verdict column; the sheet has one row per flagged text")
    p.num("st5.judge_cost_usd_total", round(sum(c5), 4), f"{ST5}/batches/*.json", detail=f"calls {len(docs5)}; upper bound planned {plan5['upper_bound_usd']}")
    p.num("st5.model", "+".join(sorted({m for d in docs5 for m in (d.get('models_observed') or [])})), f"{ST5}/batches/*.json")
    p.num("judge.cost_usd_all_experiments", round(st4_total + sum(c5), 4), "logs/stress/ST4 and ST5 batches",
          detail="ST4 both prompts plus ST5")
    # agreement with docs/RESULTS.md
    text = text_of("docs/RESULTS.md")
    doc = md_rows(text, "**An advisory AI judge for meaning**")
    pairs = [("Advice negated", "n1"), ("Severity word flipped", "n2"), ("Advice sentence deleted", "n3"),
             ("Invented consequence added", "n4"), ('Reassurance / "danger over" in new wording', "reassurance"),
             ("Unchanged real AI texts flagged (should be few)", "controls")]
    claimed = [[list(md_numbers(c)) for c in doc[label]] for label, _ in pairs]
    actual = [[list(x) for x in shown[k]] for _, k in pairs]
    p.check("docs/RESULTS.md: judge table, rule checker / first prompt / second prompt per family", "docs/RESULTS.md",
            claimed, actual, f"{ssrc}; {ST4}/batches; {ST4}/v2/batches")
    p.check("docs/RESULTS.md: judge table, same verdict when judged twice (first, second prompt)", "docs/RESULTS.md",
            [list(md_numbers(c)) for c in doc["Same verdict when judged twice"][1:]], [list(same["v1"]), list(same["v2"])], f"{ST4}/batches; {ST4}/v2/batches")
    m = re.search(r"Haiku, \$([\d.]+) in total\)", text)
    p.check("docs/RESULTS.md: judge cost of stress test 4, USD", "docs/RESULTS.md", float(m.group(1)) if m else None, round(st4_total, 2), f"{ST4}/batches; {ST4}/v2/batches")
    m = re.search(r"\$([\d.]+)\): 500 real summaries", text)
    p.check("docs/RESULTS.md: judge cost of stress test 5, USD", "docs/RESULTS.md", float(m.group(1)) if m else None, round(sum(c5), 2), f"{ST5}/batches")
    m = re.search(r"flagged 26 of the 500 \((\d+) Norwegian, (\d+) English\)", text)
    p.check("docs/RESULTS.md: sweep, flagged 26 of 500 (nb, en)", "docs/RESULTS.md", [26, 500, int(m.group(1)), int(m.group(2))] if m else None,
            [len(real_flagged), sum(1 for u in real if ok(u)), p.numbers["st5.flagged_nb"]["value"], p.numbers["st5.flagged_en"]["value"]], src5)
    m = re.search(r"\((\d+) of (\d+) flagged\)", text)
    p.check("docs/RESULTS.md: sweep, hidden faults flagged", "docs/RESULTS.md", [int(m.group(1)), int(m.group(2))] if m else None,
            [p.numbers["st5.hidden_faults_flagged"]["value"], len(spike)], src5)
    m = re.search(r"\*\*(\d+) of (\d+) reviewed so far\*\*", text)
    p.check("docs/RESULTS.md: sweep, reviewed so far", "docs/RESULTS.md", [int(m.group(1)), int(m.group(2))] if m else None,
            [p.numbers["st5.flagged_reviewed_so_far"]["value"], len(sheet)], f"{ST5}/review_sheet.csv")


# --------------------------------------------------------------------------------------------- figures
GREY_DARK, GREY_MID, GREY_LIGHT, INK = "#3a3a3a", "#8c8c8c", "#e3e3e3", "#111111"
GREY_PALE = "#c4c4c4"   # second series: a plain fill (a hatch pattern is lost when the SVG is converted to PDF)


def svg_head(w: int, h: int, desc: str) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="Helvetica, Arial, sans-serif" font-size="12" role="img">',
            f"<title>{xml_escape(desc)}</title>",
            f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>']


def t(x, y, s, anchor="start", size=12, weight="normal", rotate=None, fill=INK):
    tr = f' transform="rotate({rotate} {x} {y})"' if rotate else ""
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{fill}"{tr}>'
            f"{xml_escape(str(s))}</text>")


def shorten(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def fig_mutation(p: Pack, t5_rows: list[list]):
    sb, sa = "logs/stress/ST3/mutations.json", "logs/stress/ST3/after/mutations.json"
    # rebuild the family list from the table rows (family, description, injected, before, after)
    fams, group = [], None
    for r in t5_rows:
        if len(r) == 1 and r[0] != "---":
            group = r[0]
        elif len(r) >= 7 and r[0]:
            fams.append((group, r[0], r[1], r[2], r[3], r[4]))
    left, right, top = 275, 70, 70
    rowh, gap = 22, 14
    group_names = []
    for g, *_ in fams:
        if g not in group_names:
            group_names.append(g)
    h = top + sum(len([f for f in fams if f[0] == g]) * rowh + gap + 18 for g in group_names) + 84
    plot_w = 330
    w = left + plot_w + right
    out = svg_head(w, h, "Share of injected faults accepted by the checker, before and after the repair, per fault family")
    y = top
    # axis grid
    out.append(t(left + plot_w / 2, 20, "Share of injected faults accepted by the checker (%)", "middle", 13, "bold"))
    for tick in range(0, 101, 20):
        x = left + plot_w * tick / 100
        out.append(f'<line x1="{x}" y1="{top - 8}" x2="{x}" y2="{h - 56}" stroke="{GREY_LIGHT}" stroke-width="1"/>')
        out.append(t(x, top - 14, f"{tick}", "middle", 11))
    for g in group_names:
        out.append(t(10, y + 12, g, "start", 12, "bold"))
        y += 18
        for gname, fam, desc, n, mb, ma in [f for f in fams if f[0] == g]:
            if desc.startswith("All ("):
                continue
            short_desc = re.sub(r"\s*[(]new [^)]*[)]", "", desc)   # the group heading already says new forms
            label = shorten(f"{fam} {short_desc}", 49)
            out.append(t(left - 8, y + 14, label, "end", 11))
            wb, wa = plot_w * mb / n, plot_w * ma / n
            out.append(f'<rect x="{left}" y="{y + 2}" width="{max(wb, 0)}" height="8" fill="{GREY_DARK}"/>')
            out.append(f'<rect x="{left}" y="{y + 11}" width="{max(wa, 0)}" height="8" fill="{GREY_PALE}" stroke="{INK}" stroke-width="1"/>')
            out.append(t(left + max(wb, wa) + 6, y + 9, f"{mb}/{n}", "start", 10))
            out.append(t(left + max(wb, wa) + 6, y + 19, f"{ma}/{n}", "start", 10))
            y += rowh
        y += gap
    ly = h - 56
    out.append(f'<rect x="{left}" y="{ly}" width="26" height="9" fill="{GREY_DARK}"/>')
    out.append(t(left + 32, ly + 9, "before the repair (checker of commit cfca7fc)", "start", 11))
    out.append(f'<rect x="{left}" y="{ly + 16}" width="26" height="9" fill="{GREY_PALE}" stroke="{INK}"/>')
    out.append(t(left + 32, ly + 25, "after the repair (new forms: same checker, texts as before)", "start", 11))
    out.append(t(10, h - 10, f"Source: {sb}; {sa}. Labels: accepted / injected.", "start", 10, fill="#444444"))
    out.append("</svg>")
    (p.figures_dir / "fig_mutation_before_after.svg").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def fig_stress(p: Pack, versions, cases):
    src = "logs/stress/replay/matrix.json"
    vals = [(v["name"], v["commit"], sum(c["by_version"][v["name"]]["ok"] for c in cases)) for v in versions]
    n = len(cases)
    w, h = 760, 420
    left, bottom, top = 80, 90, 50
    plot_h = h - bottom - top
    plot_w = w - left - 30
    out = svg_head(w, h, "Stress replay: fault cases handled correctly per code version")
    for tick in range(0, n + 1, 5):
        y = top + plot_h - plot_h * tick / n
        out.append(f'<line x1="{left}" y1="{y}" x2="{left + plot_w}" y2="{y}" stroke="{GREY_LIGHT}"/>')
        out.append(t(left - 8, y + 4, tick, "end", 11))
    y = top + plot_h - plot_h * n / n
    out.append(f'<line x1="{left}" y1="{y}" x2="{left + plot_w}" y2="{y}" stroke="{GREY_MID}" stroke-dasharray="4 3"/>')
    out.append(t(left - 8, y + 4, n, "end", 11))
    out.append(t(22, top + plot_h / 2, f"Fault cases handled correctly (of {n})", "middle", 12, "bold", rotate=-90))
    bw = plot_w / len(vals)
    for i, (name, commit, ok) in enumerate(vals):
        x = left + i * bw + bw * 0.2
        bh = plot_h * ok / n
        last = i == len(vals) - 1
        fill = GREY_DARK if last else GREY_PALE
        out.append(f'<rect x="{x}" y="{top + plot_h - bh}" width="{bw * 0.6}" height="{bh}" fill="{fill}" stroke="{INK}"/>')
        out.append(t(x + bw * 0.3, top + plot_h - bh - 6, f"{ok}/{n}", "middle", 12, "bold"))
        out.append(t(x + bw * 0.3, top + plot_h + 18, name, "middle", 11))
        out.append(t(x + bw * 0.3, top + plot_h + 33, commit, "middle", 10, fill="#444444"))
    out.append(t(left + plot_w / 2, h - 28, "Code version (commit)", "middle", 12, "bold"))
    out.append(t(10, h - 8, f"Source: {src}. Correct = expected outcome and nothing injected reached the reader.", "start", 10, fill="#444444"))
    out.append("</svg>")
    (p.figures_dir / "fig_stress_replay_by_version.svg").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def fig_adoption(p: Pack, runs):
    srcs = [f"eval/results/{r}/results.json" for r in AI_RUNS]
    measures = [("Agent draft used", "agent_draft_adopted"), ("Accepted on first attempt", "first_attempt_validated"),
                ("Fell back to template", "degraded_to_template")]
    w, h = 760, 430
    left, bottom, top = 80, 100, 60
    plot_h, plot_w = h - bottom - top, w - left - 30
    out = svg_head(w, h, "Agent draft outcomes in the first and second complete AI run")
    for tick in range(0, 101, 20):
        y = top + plot_h - plot_h * tick / 100
        out.append(f'<line x1="{left}" y1="{y}" x2="{left + plot_w}" y2="{y}" stroke="{GREY_LIGHT}"/>')
        out.append(t(left - 8, y + 4, tick, "end", 11))
    out.append(t(22, top + plot_h / 2, "Share of digest cases where the agent was tried (%)", "middle", 12, "bold", rotate=-90))
    gw = plot_w / len(measures)
    for gi, (label, key) in enumerate(measures):
        for ri, (r, res) in enumerate(runs):
            k, n = frac(res["metrics"][key])
            bh = plot_h * k / n
            x = left + gi * gw + gw * (0.12 + 0.4 * ri)
            fill = GREY_DARK if ri == 0 else GREY_PALE
            out.append(f'<rect x="{x}" y="{top + plot_h - bh}" width="{gw * 0.34}" height="{bh}" fill="{fill}" stroke="{INK}"/>')
            out.append(t(x + gw * 0.17, top + plot_h - bh - 6, f"{k}/{n}", "middle", 12, "bold"))
        out.append(t(left + gi * gw + gw / 2, top + plot_h + 20, label, "middle", 12))
    ly = h - 62
    out.append(f'<rect x="{left}" y="{ly}" width="26" height="9" fill="{GREY_DARK}"/>')
    out.append(t(left + 32, ly + 9, f"run 1, before the F22 repair ({AI_RUNS[0]})", "start", 11))
    out.append(f'<rect x="{left}" y="{ly + 16}" width="26" height="9" fill="{GREY_PALE}" stroke="{INK}"/>')
    out.append(t(left + 32, ly + 25, f"run 2, after the F22 repair ({AI_RUNS[1]})", "start", 11))
    out.append(t(10, h - 20, f"Source: {srcs[0]}; {srcs[1]}.", "start", 10, fill="#444444"))
    out.append(t(10, h - 8, "Labels: cases / cases where a draft was attempted.", "start", 10, fill="#444444"))
    out.append("</svg>")
    (p.figures_dir / "fig_agent_draft_adopted.svg").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------------------------- main
def build(out: Path = DEFAULT_OUT) -> Pack:
    p = Pack(out)
    build_t1(p)
    build_t2(p)
    build_status_numbers(p)
    runs = build_t3(p)
    versions, cases = build_t4(p)
    t5_rows = build_t5(p)
    build_t6(p)
    build_t7(p)
    build_t8(p)
    build_t9(p)
    build_t10(p)
    build_t7c(p)
    build_t11(p)
    build_t12(p)
    build_t13(p)
    fig_mutation(p, t5_rows)
    fig_stress(p, versions, cases)
    fig_adoption(p, runs)
    p.finish()
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder (default report/material)")
    args = ap.parse_args(argv)
    p = build(args.out)
    bad = [c for c in p.checks if not c["agree"]]
    print(f"wrote {len(p.numbers)} numbers, {len(p.captions)} tables, 3 figures to {args.out}")
    for c in bad:
        print(f"DISAGREEMENT: {c['claim']}: {c['claim_source']} says {c['claimed']}, data says {c['from_data']} ({c['data_source']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
