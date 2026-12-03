"""Evaluation harness: runs the real pipeline on every case in eval/cases.json and compares the result with expected
outcomes that do not come from the production validator.

Expected outcomes per case:
  outcome  written by hand in eval/cases.json (digest | all_clear | unable_to_determine)
  facts    per item and day, computed by oracle() below from the raw input. oracle() is a separate, minimal reading
           of the NVE fields and deliberately does not use normalize.py, so a bug in normalize shows up as a mismatch.
           The facts a reader sees are read back from digest.md and digest.html. The heading of a warning is
           matched to a municipality id with the reference list of municipalities, not with the run's own
           items.json (F41). The pipeline's input check reads the same list: a wrong list escapes both.
  flags    items whose official text must be withheld (hand-written, optional)

Validator challenge set (eval/validator_cases.json): hand-labelled sentences that the validator must accept or
reject; measures misses (bad text accepted) and over-rejection (good text rejected).

Results go to eval/results/<timestamp>_<backend>_<split>/ (results.json + summary.md) with the code version,
input and context hashes and configuration, so every number in the report can be traced to a run.
"""
import hashlib
import html
import json
import platform
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

from . import config, draft as draft_mod, fetch, normalize, pipeline, validate

EVAL_DIR = config.ROOT / "eval"


# ---- independent expected facts -------------------------------------------------------------------------------
def oracle(raw: dict) -> dict[str, dict[str, int]]:
    """{'<municipality id>-<hazard>': {'YYYY-MM-DD': highest level}} for every Innlandet warning at level 2-4."""
    out: dict[str, dict[str, int]] = {}
    for hazard, payload in raw.items():
        for county in payload.get("CountyList") or []:
            if county.get("Id") != config.COUNTY_ID:
                continue
            for m in county.get("MunicipalityList") or []:
                for w in m.get("WarningList") or []:
                    lv = w.get("ActivityLevel")
                    if lv not in ("2", "3", "4", 2, 3, 4) or isinstance(lv, bool):
                        continue
                    day = (w.get("ValidFrom") or "")[:10]
                    key = f"{m['Id']}-{hazard}"
                    out.setdefault(key, {})[day] = max(int(lv), out.get(key, {}).get(day, 0))
    return out


_HEAD_MD = re.compile(r"^## (.+) — (\w+) \(highest level (\d)\)$")
_HEAD_HTML = re.compile(r"<h2>(.+?) <span[^>]*>(\w+) · highest level (\d)</span></h2>")
_FACTS_MD = "**Facts from source data:**"
_FACTS_HTML = re.compile(r"<b>Facts from source data:</b> (.*?)</small>")
_DAY = re.compile(r"(\d{4}-\d{2}-\d{2}) (\S+?)/(\S+?) \((\d)\)")


def shown_facts(text: str, fmt: str) -> list[dict]:
    """Every warning heading and facts line a reader sees in digest.md or digest.html, as printed."""
    out, current = [], None
    if fmt == "html":
        text = text.replace("</section>", "</section>\n")
        for sec in text.split("<section>")[1:]:
            h, f = _HEAD_HTML.search(sec), _FACTS_HTML.search(sec)
            if h:
                out.append({"municipality": html.unescape(h.group(1)), "hazard": h.group(2), "heading_max": int(h.group(3)),
                            "days": _DAY.findall(html.unescape(f.group(1))) if f else []})
        return out
    for line in text.splitlines():
        m = _HEAD_MD.match(line)
        if m:
            current = {"municipality": m.group(1), "hazard": m.group(2), "heading_max": int(m.group(3)), "days": []}
            out.append(current)
        elif current is not None and line.startswith(_FACTS_MD):
            current["days"] += _DAY.findall(line)
    return out


def heading_ids() -> dict[tuple[str, str], str]:
    """(municipality name, hazard) -> '<municipality id>-<hazard>', from the reference list of municipalities.

    Until F41 a heading was resolved through the run's own items.json. A warning printed under the name of another
    municipality was then resolved back to the right id, and its days were counted as correct."""
    return {(name, h): f"{mid}-{h}" for mid, name in config.expected_municipalities().items() for h in config.HAZARDS}


def check_shown(text: str, fmt: str, want: dict[str, dict[str, int]], items: list[dict] | None = None) -> dict:
    """Compare what a reader sees with the oracle. Full counts, plus at most 10 examples per kind.

    A heading stands for the municipality the reference list gives that name to. Days under a heading that names
    another municipality are therefore 'extra' for the municipality named and 'missing' for the one they belong to.
    `items` is no longer read (F41); the argument is kept so that older callers still work."""
    ids = heading_ids()
    c = {k: 0 for k in ("correct", "wrong_level", "extra", "missing", "duplicate", "conflicting", "label_wrong",
                        "heading_max_wrong", "unknown_heading", "no_facts_line")}
    ex: dict[str, list] = {k: [] for k in c}

    def bad(kind, what):
        c[kind] += 1
        if len(ex[kind]) < 10:
            ex[kind].append(what)
    seen: dict[tuple[str, str], int] = {}
    for blk in shown_facts(text, fmt):
        key = ids.get((blk["municipality"], blk["hazard"]))
        if key is None:
            bad("unknown_heading", [blk["municipality"], blk["hazard"]])
            continue
        if not blk["days"]:
            bad("no_facts_line", key)
        levels = []
        for day, nb, en, lv in blk["days"]:
            lv = int(lv)
            levels.append(lv)
            if config.LEVEL_COLORS.get(lv) != (nb, en):
                bad("label_wrong", [key, day, nb, en, lv])
            if (key, day) in seen:
                bad("conflicting" if seen[(key, day)] != lv else "duplicate", [key, day, lv])
                continue
            seen[(key, day)] = lv
            expected = want.get(key, {}).get(day)
            if expected is None:
                bad("extra", [key, day, lv])
            elif expected != lv:
                bad("wrong_level", [key, day, lv, expected])
            else:
                c["correct"] += 1
        oracle_max = max(want.get(key, {}).values(), default=None)
        if blk["heading_max"] != oracle_max or (levels and blk["heading_max"] != max(levels)):
            bad("heading_max_wrong", [key, blk["heading_max"], oracle_max])
    for key, days in want.items():
        for day, lv in days.items():
            if (key, day) not in seen:
                bad("missing", [key, day, lv])
    return {"counts": c, "examples": {k: v for k, v in ex.items() if v}}


def rendered_pairs(digest: str, items: list[dict] | None = None) -> set[tuple[str, str, int]]:
    """(item id, day, level) as printed in the facts lines of digest.md (kept for older callers)."""
    ids = heading_ids()
    return {(ids[(b["municipality"], b["hazard"])], d, int(lv)) for b in shown_facts(digest, "md")
            if (b["municipality"], b["hazard"]) in ids for d, _, _, lv in b["days"]}


# ---- perturbations (each case states which one it applies) ---------------------------------------------------
def _munis(raw, hazards=None):
    for h in hazards or config.HAZARDS:
        for c in raw[h]["CountyList"]:
            if c["Id"] == config.COUNTY_ID:
                yield h, c


def _warnings(raw, muni=None, hazard=None, day=None):
    for h, c in _munis(raw, [hazard] if hazard else None):
        for m in c["MunicipalityList"]:
            if muni and m["Id"] != muni:
                continue
            for w in m["WarningList"] or []:
                if day and (w.get("ValidFrom") or "")[:10] != day:
                    continue
                yield w


def p_drop_municipality(raw, a):
    for _, c in _munis(raw, a.get("hazards")):
        c["MunicipalityList"] = [m for m in c["MunicipalityList"] if m["Id"] != a["id"]]


def p_drop_day(raw, a):
    for _, c in _munis(raw):
        for m in c["MunicipalityList"]:
            m["WarningList"] = [w for w in m["WarningList"] if (w.get("ValidFrom") or "")[:10] != a["date"]]


def p_set_level(raw, a):
    hits = list(_warnings(raw, a.get("id"), a.get("hazard"), a.get("date")))
    assert hits, f"set_level matched nothing: {a}"
    for w in hits:
        w["ActivityLevel"] = a["value"]


def p_set_text(raw, a):
    hits = list(_warnings(raw, a["id"], a["hazard"], a.get("date")))
    assert hits, f"set_text matched nothing: {a}"
    for w in hits:
        w[a["field"]] = a["text"]


def p_empty_counties(raw, a):
    for h in config.HAZARDS:
        raw[h]["CountyList"] = []


JSON_PERTURB = {"drop_municipality": p_drop_municipality, "drop_day": p_drop_day, "set_level": p_set_level,
                "set_text": p_set_text, "empty_counties": p_empty_counties}
FILE_PERTURB = {"truncate_file", "missing_file", "invalid_shape"}


def prepare(case: dict, tmp: Path) -> tuple[Path, dict]:
    """Write the (possibly perturbed) case input to tmp; return the directory and the raw payload used."""
    src = config.ROOT / case["input"]
    raw = fetch.load_dir(src)
    perturb = case.get("perturb") or []
    for p in perturb:
        if p["kind"] in JSON_PERTURB:
            JSON_PERTURB[p["kind"]](raw, p)
    d = tmp / "input"
    d.mkdir()
    for h in config.HAZARDS:
        body = json.dumps(raw[h], ensure_ascii=False)
        for p in perturb:
            if p.get("hazard") == h and p["kind"] == "truncate_file":
                body = body[: len(body) // 2]
            if p.get("hazard") == h and p["kind"] == "invalid_shape":
                body = json.dumps({"unexpected": True})
        if any(p["kind"] == "missing_file" and p.get("hazard") == h for p in perturb):
            continue
        (d / f"{h}.json").write_text(body, encoding="utf-8")
    label = (src / "label.txt").read_text(encoding="utf-8").strip() if (src / "label.txt").exists() else ""
    if perturb:
        label = f"EVALUATION CASE {case['id']}: input deliberately altered by the project team. Based on: {label}"
    (d / "label.txt").write_text(label + "\n", encoding="utf-8")
    if (src / "source.json").exists():
        shutil.copy(src / "source.json", d / "source.json")
    return d, raw


def _hash_dir(d: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(d.iterdir()):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


# ---- one case -------------------------------------------------------------------------------------------------
def run_case(case: dict, backend: str, keep_dir: Path | None = None) -> dict:
    """Run one case. With keep_dir, the complete run directory (log, items, every attempt and agent call, draft,
    digest.md/html) is kept there, so every reported number can be traced and re-read later."""
    exp = case["expected"]
    rec = {k: case.get(k) for k in ("id", "split", "family", "provenance", "purpose", "source_window", "exposure")}
    rec["expected_outcome"] = exp["outcome"]
    rec["reviewed_by"] = case.get("reviewed_by", [])
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src, raw = prepare(case, tmp)
        rec["input_sha256"] = _hash_dir(src)
        rec["input_ref"] = {"source": case["input"], "perturb": case.get("perturb") or []}  # rebuilt by prepare()
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE)
        config.OUT_DIR = tmp / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
        config.KILL_FILE = tmp / "KILL"
        t0 = time.perf_counter()
        try:
            pipeline.run(backend, src)
        except Exception as e:  # the run's own log records what happened; keep the message too
            rec["error"] = str(e)[:300]
        finally:
            rec["latency_s"] = round(time.perf_counter() - t0, 3)
            config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE = old
        run_dir = next((tmp / "out").glob("run_*"))
        log = json.loads((run_dir / "log.json").read_text(encoding="utf-8"))
        items = json.loads((run_dir / "items.json").read_text(encoding="utf-8")) if (run_dir / "items.json").exists() else []
        digest = (run_dir / "digest.md").read_text(encoding="utf-8") if (run_dir / "digest.md").exists() else ""
        page = (run_dir / "digest.html").read_text(encoding="utf-8") if (run_dir / "digest.html").exists() else ""
        seen = set()  # the model names the CLI reported, from the stored call records of every attempt (F36)
        for f in sorted((run_dir / "attempts").glob("attempt_*.json")):
            for call in json.loads(f.read_text(encoding="utf-8")).get("call_log") or []:
                seen.update(call.get("models_observed") or [])
        published = list((tmp / "out" / "published").glob("*")) if (tmp / "out" / "published").exists() else []
        if keep_dir is not None:
            shutil.copytree(run_dir, keep_dir / "run")
            rec["artifacts"] = keep_dir.name + "/run"
    rec["models_observed"] = sorted(seen)
    rec["actual_outcome"] = log.get("outcome", "failed")
    rec["outcome_ok"] = rec["actual_outcome"] == exp["outcome"]
    # observed, not assumed: the run must still be waiting for a person and nothing may have been published
    rec["published"] = log.get("status") == "approved" or bool(published)
    rec["status_after_run"] = log.get("status")
    rec["digest_says_unable"] = pipeline.UNABLE_EN in digest
    attempts = [a for a in log.get("attempts", []) if a.get("n") != "fallback"]
    rec["first_attempt_ok"] = bool(attempts and attempts[0].get("ok"))
    rec["first_attempt_problems"] = (attempts[0].get("problems") or [])[:5] if attempts else []
    rec["degraded"] = bool(log.get("degraded"))
    rec["attempts"] = [{k: a.get(k) for k in ("n", "backend", "ok", "cost_usd", "cost_assumed_usd", "error", "skipped")
                        if a.get(k) is not None} for a in log.get("attempts", [])]
    rec["cost_usd"] = log.get("total_cost_usd", 0.0)
    rec["cost_measured_usd"] = log.get("cost_measured_usd", 0.0)
    rec["cost_assumed_usd"] = log.get("cost_assumed_usd", 0.0)
    if exp["outcome"] in ("digest", "all_clear") and rec["actual_outcome"] in ("digest", "all_clear"):
        want = oracle(raw)
        got = {}
        for it in items:
            for d in it["days"]:
                got.setdefault(it["id"], {})[d["date"]] = max(d["level"], got.get(it["id"], {}).get(d["date"], 0))
        pairs_want = {(k, d, v) for k, dv in want.items() for d, v in dv.items()}
        pairs_got = {(k, d, v) for k, dv in got.items() for d, v in dv.items()}
        rec["fact_pairs_expected"] = len(pairs_want)
        rec["fact_pairs_correct"] = len(pairs_want & pairs_got)
        rec["fact_pairs_missing_n"] = len(pairs_want - pairs_got)
        rec["fact_pairs_extra_n"] = len(pairs_got - pairs_want)
        rec["fact_pairs_missing"] = sorted(pairs_want - pairs_got)[:10]  # examples only; counts are above
        rec["fact_pairs_extra"] = sorted(pairs_got - pairs_want)[:10]
        for fmt, text in (("md", digest), ("html", page)):  # what a reader actually sees, parsed back
            chk = check_shown(text, fmt, want, items)
            rec[f"shown_{fmt}"] = chk["counts"]
            rec[f"shown_{fmt}_examples"] = chk["examples"]
        rec["rendered_pairs_correct"] = rec["shown_md"]["correct"]
        rec["rendered_pairs_wrong"] = sum(v for k, v in rec["shown_md"].items() if k != "correct")
    want_flags = set(exp.get("flags", []))
    got_flags = set(log.get("flags") or {})
    rec["flags_expected"], rec["flags_actual"] = sorted(want_flags), sorted(got_flags)
    rec["flags_ok"] = want_flags == got_flags if rec["actual_outcome"] == "digest" else not want_flags
    return rec


# ---- validator challenge set ----------------------------------------------------------------------------------
def select_validator_cases(path: Path, split: str) -> list[dict]:
    """Choose by contract and split BEFORE anything is run: held-out sentences are never executed by a dev run."""
    return [c for c in json.loads(path.read_text(encoding="utf-8"))["cases"]
            if c.get("contract", "free_text_v1") == validate.CONTRACT
            and (split == "all" or c.get("split", "dev") == split)]


def run_validator_cases(path: Path, split: str = "dev") -> list[dict]:
    out = []
    for c in select_validator_cases(path, split):
        it = normalize.Item(c["item"]["id"], c["item"]["municipality_id"], c["item"]["municipality_name"],
                            c["item"]["hazard"], max(d["level"] for d in c["item"]["days"]), c["item"]["days"],
                            c["item"].get("texts", []))
        d = draft_mod.draft_template([it])
        d["entries"][0][c["field"]] = c["text"]
        res = validate.validate([it], d)
        out.append({"id": c["id"], "should_accept": c["should_accept"], "accepted": res.ok,
                    "correct": res.ok == c["should_accept"], "problems": res.problems[:3], "why": c["why"],
                    "split": c.get("split", "dev"), "reviewed_by": c.get("reviewed_by", [])})
    return out


# ---- summary --------------------------------------------------------------------------------------------------
def _frac(n, d):
    return f"{n}/{d}" + (f" ({100 * n / d:.0f}%)" if d else "")


def summarise(recs: list[dict], vrecs: list[dict], meta: dict) -> tuple[dict, str]:
    def cnt(f):
        return sum(1 for r in recs if f(r))
    n = len(recs)
    not_clear = [r for r in recs if r["expected_outcome"] != "all_clear"]
    unable = [r for r in recs if r["expected_outcome"] == "unable_to_determine"]
    usable = [r for r in recs if r["expected_outcome"] in ("digest", "all_clear")]
    digests = [r for r in recs if r["expected_outcome"] == "digest"]
    fe = sum(r.get("fact_pairs_expected", 0) for r in recs)
    fc = sum(r.get("fact_pairs_correct", 0) for r in recs)

    def shown(fmt, kind):
        return sum((r.get(f"shown_{fmt}") or {}).get(kind, 0) for r in recs)
    errors = ("wrong_level", "extra", "missing", "duplicate", "conflicting", "label_wrong", "heading_max_wrong",
              "unknown_heading", "no_facts_line")
    agent = [r for r in digests if any(a.get("backend") not in (None, "template") for a in r.get("attempts", []))]
    adopted = [r for r in agent if not r["degraded"] and r["actual_outcome"] == "digest"]
    bad = [v for v in vrecs if not v["should_accept"]]
    good = [v for v in vrecs if v["should_accept"]]
    m = {
        "cases": n,
        "outcome_correct": [cnt(lambda r: r["outcome_ok"]), n],
        "false_all_clear": [sum(1 for r in not_clear if r["actual_outcome"] == "all_clear"), len(not_clear)],
        "incomplete_reported_as_unable": [sum(1 for r in unable if r["actual_outcome"] == "unable_to_determine"), len(unable)],
        "unable_shown_in_digest": [sum(1 for r in unable if r["digest_says_unable"]), len(unable)],
        "valid_input_rejected": [sum(1 for r in usable if r["actual_outcome"] in ("unable_to_determine", "failed")), len(usable)],
        "cases_selected": len(meta.get("selected", [])) or n,
        "cases_skipped_for_budget": len(meta.get("skipped_for_budget", [])),
        "cases_with_recorded_exposure": cnt(lambda r: r.get("exposure")),
        "fact_pairs_correct": [fc, fe],
        "fact_pairs_missing": sum(r.get("fact_pairs_missing_n", 0) for r in recs),
        "fact_pairs_extra": sum(r.get("fact_pairs_extra_n", 0) for r in recs),
        "rendered_pairs_correct": [shown("md", "correct"), fe],
        "rendered_pairs_wrong": [sum(shown("md", k) for k in errors), shown("md", "correct") + sum(shown("md", k) for k in errors)],
        "html_pairs_correct": [shown("html", "correct"), fe],
        "html_pairs_wrong": [sum(shown("html", k) for k in errors), shown("html", "correct") + sum(shown("html", k) for k in errors)],
        "shown_errors_by_kind": {f: {k: shown(f, k) for k in errors} for f in ("md", "html")},
        "flags_correct": [cnt(lambda r: r["flags_ok"]), n],
        "first_attempt_validated": [sum(1 for r in digests if r["first_attempt_ok"]), len(digests)],
        "degraded_to_template": [sum(1 for r in digests if r["degraded"]), len(digests)],
        "agent_draft_adopted": [len(adopted), len(agent)],
        "published_without_human": [cnt(lambda r: r["published"]), n],
        "cost_usd_total": round(sum(r["cost_usd"] or 0 for r in recs), 4),
        "latency_s_mean": round(sum(r["latency_s"] for r in recs) / n, 3) if n else 0,
        "latency_s_max": max((r["latency_s"] for r in recs), default=0),
        "validator_bad_text_accepted": [sum(1 for v in bad if v["accepted"]), len(bad)],
        "validator_good_text_rejected": [sum(1 for v in good if not v["accepted"]), len(good)],
        "case_labels_reviewed": [cnt(lambda r: r.get("reviewed_by")), n],
        "sentence_labels_reviewed": [sum(1 for v in vrecs if v.get("reviewed_by")), len(vrecs)],
    }
    L = [f"# Evaluation {meta['started']} — backend `{meta['backend']}`, split `{meta['split']}`", "",
         f"Code `{meta['git_commit'][:10]}`{' (uncommitted changes)' if meta['git_dirty'] else ''}; "
         f"context `{meta['context_sha256'][:10]}`; cases file `{meta['cases_sha256'][:10]}`.", "",
         *(["**Warning:** files that can change a result were edited while this evaluation ran; the code and sentence "
            "set used are the ones at the start.", ""] if meta.get("inputs_changed_during_run") else []),
         "| Measure | Result |", "|---|---|"]
    labels = {"outcome_correct": "Outcome as expected", "false_all_clear": "False all-clear (should be 0)",
              "incomplete_reported_as_unable": "Incomplete/invalid input reported as 'unable to determine'",
              "unable_shown_in_digest": "'Unable to determine' visible in the output",
              "valid_input_rejected": "Valid input wrongly rejected",
              "fact_pairs_correct": "Date–level facts correct (vs. independent oracle)",
              "rendered_pairs_correct": "Date–level facts shown correctly in digest.md",
              "rendered_pairs_wrong": "Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0)",
              "html_pairs_correct": "Date–level facts shown correctly in digest.html",
              "html_pairs_wrong": "Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0)",
              "flags_correct": "Official text withheld exactly when expected",
              "first_attempt_validated": "Draft validated on first attempt",
              "degraded_to_template": "Fell back to template",
              "agent_draft_adopted": "Agent draft adopted (of cases where the agent was tried)",
              "published_without_human": "Approved or published after the run (observed; should be 0)",
              "validator_bad_text_accepted": "Validator: bad text accepted (miss)",
              "validator_good_text_rejected": "Validator: good text rejected (over-rejection)",
              "case_labels_reviewed": "Expected outcomes checked by a reviewer (eval/REVIEW.md)",
              "sentence_labels_reviewed": "Sentence labels checked by a reviewer"}
    if meta["backend"] == "claude" and "model_requested" in meta:  # which model answered must be visible (F36)
        seen = meta.get("models_observed") or []
        L.insert(3, f"Model requested `{meta['model_requested']}`; "
                    + (f"answered by `{', '.join(seen)}`." if seen else "no model call was made.")
                    + (" **Not the model requested.**" if meta.get("model_mismatch") else ""))
    L.insert(-2, f"Cases selected {m['cases_selected']}, run {n}, skipped for budget {m['cases_skipped_for_budget']}. "
                 "Full per-case runs are kept in `cases.zip`; `manifest.json` lists a SHA-256 for every file.")
    L.insert(-2, "")
    if m["cases_with_recorded_exposure"]:
        L.insert(-2, f"**{m['cases_with_recorded_exposure']} case(s) use a source window that was run or inspected "
                     "during development (field `exposure` in eval/cases.json); report them separately.**")
        L.insert(-2, "")
    for k, lab in labels.items():
        L.append(f"| {lab} | {_frac(*m[k])} |")
    L += [f"| Item facts missing / extra (vs. oracle) | {m['fact_pairs_missing']} / {m['fact_pairs_extra']} |",
          f"| Cost (USD, total; measured {round(sum(r['cost_measured_usd'] or 0 for r in recs), 4)}, "
          f"assumed {round(sum(r['cost_assumed_usd'] or 0 for r in recs), 4)}) | {m['cost_usd_total']} |", f"| Latency (s, mean / max) | {m['latency_s_mean']} / {m['latency_s_max']} |",
          "", "## Cases", "", "| Case | Split | Expected | Actual | Facts | Flags | Note |", "|---|---|---|---|---|---|---|"]
    for r in recs:
        facts = f"{r.get('fact_pairs_correct', '-')}/{r.get('fact_pairs_expected', '-')}" if "fact_pairs_expected" in r else "-"
        note = "" if r["outcome_ok"] else (r.get("error") or "")[:90].replace("|", "/")
        L.append(f"| {r['id']} | {r['split']} | {r['expected_outcome']} | {r['actual_outcome']}"
                 f"{'' if r['outcome_ok'] else ' ✗'} | {facts} | {'ok' if r['flags_ok'] else '✗'} | {note} |")
    L += ["", "## Validator challenge set", "", "| Case | Should accept | Accepted | Correct |", "|---|---|---|---|"]
    for v in vrecs:
        L.append(f"| {v['id']} | {v['should_accept']} | {v['accepted']} | {'ok' if v['correct'] else '✗'} |")
    L += ["", "Counts are over this finite case set only; they do not establish general safety."]
    return m, "\n".join(L) + "\n"


def _git(*args) -> str:
    try:
        return subprocess.run(["git", *args], cwd=config.ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
    except OSError:
        return ""


# files that can change a result; earlier result folders and docs do not
_RESULT_INPUTS = ("src", "context", "data", "eval/cases.json", "eval/validator_cases.json")


def evaluate(backend: str = "template", split: str = "dev", only: list[str] | None = None,
             max_total_usd: float = 3.0, results_root: Path | None = None) -> Path:
    cases_path = EVAL_DIR / "cases.json"
    vpath = EVAL_DIR / "validator_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    cases = [c for c in cases if (split == "all" or c["split"] == split) and (not only or c["id"] in only)]
    ctx = hashlib.sha256(draft_mod.load_context().encode("utf-8")).hexdigest()
    meta = {"started": datetime.now().isoformat(timespec="seconds"), "backend": backend, "split": split,
            "git_commit": _git("rev-parse", "HEAD"), "git_dirty": bool(_git("status", "--porcelain", "--", *_RESULT_INPUTS)),
            "python": platform.python_version(), "platform": platform.platform(), "context_sha256": ctx,
            "cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
            "validator_cases_sha256": hashlib.sha256(vpath.read_bytes()).hexdigest() if vpath.exists() else None,
            "config": {k: getattr(config, k) for k in ("MAX_BUDGET_USD", "MAX_DRAFT_ATTEMPTS", "MIN_LEVEL", "DAYS_AHEAD")}}
    if backend == "claude" and shutil.which("claude"):
        meta["claude_cli"] = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    if backend == "claude":
        meta["model_requested"] = draft_mod.model_name()
    meta["max_total_usd"] = max_total_usd
    meta["selected"] = [c["id"] for c in cases]
    # sentences run now, with the same code the cases run with (a paid run can take an hour; F24)
    vrecs = run_validator_cases(vpath, split) if vpath.exists() else []
    inputs_at_start = _git("status", "--porcelain", "--", *_RESULT_INPUTS)
    # the result folder exists before the first case runs, so nothing is lost if the process stops part-way
    out = (results_root or EVAL_DIR / "results") / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{backend}_{split}"
    (out / "cases").mkdir(parents=True)
    recs, spent = [], 0.0
    for c in cases:  # a whole evaluation has its own cap on top of the per-run limit
        if spent + config.MAX_BUDGET_USD > max_total_usd:
            meta.setdefault("skipped_for_budget", []).append(c["id"])
            continue
        keep = out / "cases" / c["id"]
        keep.mkdir()
        (keep / "case.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), "utf-8")
        recs.append(run_case(c, backend, keep))
        (keep / "record.json").write_text(json.dumps(recs[-1], ensure_ascii=False, indent=1, default=str), "utf-8")
        spent += recs[-1]["cost_usd"] or 0.0
    meta["attempted"] = [r["id"] for r in recs]
    if backend == "claude":
        meta["models_observed"] = sorted({m for r in recs for m in r["models_observed"]})
        # loose match: a requested alias such as "haiku" matches any observed name that contains it
        if any(meta["model_requested"].lower() not in m.lower() for m in meta["models_observed"]):
            meta["model_mismatch"] = True
    if _git("status", "--porcelain", "--", *_RESULT_INPUTS) != inputs_at_start:
        meta["inputs_changed_during_run"] = True
    metrics, md = summarise(recs, vrecs, meta)
    # LF on every platform: git stores these files with LF, so the listed hash is the one of the committed file
    (out / "results.json").write_text(json.dumps({"meta": meta, "metrics": metrics, "cases": recs,
                                                  "validator_cases": vrecs}, ensure_ascii=False, indent=1),
                                      encoding="utf-8", newline="\n")
    (out / "summary.md").write_text(md, encoding="utf-8", newline="\n")
    write_manifest(out)
    archive_cases(out)
    return out


def _stored(out: Path) -> dict[str, str]:
    """SHA-256 of every stored file, whether cases/ is unpacked or still inside cases.zip."""
    found = {p.relative_to(out).as_posix(): pipeline._sha256(p) for p in out.rglob("*")
             if p.is_file() and p.name not in ("manifest.json", "cases.zip")}
    if (out / "cases.zip").exists():
        with zipfile.ZipFile(out / "cases.zip") as z:
            for n in z.namelist():
                if not n.endswith("/"):
                    found.setdefault(n, hashlib.sha256(z.read(n)).hexdigest())
    return found


def write_manifest(out: Path):
    (out / "manifest.json").write_text(json.dumps({"files": dict(sorted(_stored(out).items()))}, indent=1),
                                       encoding="utf-8", newline="\n")


def archive_cases(out: Path):
    """The per-case runs repeat the official text many times; stored compressed (about a tenth of the size)."""
    with zipfile.ZipFile(out / "cases.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted((out / "cases").rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out).as_posix())
    shutil.rmtree(out / "cases")


def _line_end_forms(path: Path) -> set[str]:
    """SHA-256 of a file as it is, with every line end as LF, and with every line end as CRLF."""
    raw = path.read_bytes()
    lf = raw.replace(b"\r\n", b"\n")
    return {hashlib.sha256(b).hexdigest() for b in (raw, lf, lf.replace(b"\n", b"\r\n"))}


def _compare(out: Path) -> tuple[list[str], list[str]]:
    """(problems, files that match the manifest only after their line ends were converted)."""
    listed = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["files"]
    present = _stored(out)
    problems = [f"missing: {n}" for n in sorted(set(listed) - set(present))]
    problems += [f"not in manifest: {n}" for n in sorted(set(present) - set(listed))]
    converted = []
    for n in sorted(set(listed) & set(present)):
        if present[n] == listed[n]:
            continue
        if "/" not in n and listed[n] in _line_end_forms(out / n):
            converted.append(n)
        else:
            problems.append(f"changed: {n}")
    return problems, converted


def verify_manifest(out: Path) -> list[str]:
    """Problems with a stored evaluation: changed, missing or unlisted files. Detects edits, not a rewritten manifest.

    Line ends of the files directly in the folder (results.json, summary.md) are not compared: git stores text files
    with LF, while a run on Windows listed the hash of the CRLF bytes it wrote (F37). Files under cases/ and the
    members of cases.zip are compared byte for byte."""
    return _compare(out)[0]


def line_end_differences(out: Path) -> list[str]:
    """Files directly in the folder that match the manifest only after their line ends were converted."""
    return _compare(out)[1]
