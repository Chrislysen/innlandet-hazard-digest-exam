"""Evaluation harness: runs the real pipeline on every case in eval/cases.json and compares the result with expected
outcomes that do not come from the production validator.

Expected outcomes per case:
  outcome  written by hand in eval/cases.json (digest | all_clear | unable_to_determine)
  facts    per item and day, computed by oracle() below from the raw input. oracle() is a separate, minimal reading
           of the NVE fields and deliberately does not use normalize.py, so a bug in normalize shows up as a mismatch.
  flags    items whose official text must be withheld (hand-written, optional)

Validator challenge set (eval/validator_cases.json): hand-labelled sentences that the validator must accept or
reject; measures misses (bad text accepted) and over-rejection (good text rejected).

Results go to eval/results/<timestamp>_<backend>_<split>/ (results.json + summary.md) with the code version,
input and context hashes and configuration, so every number in the report can be traced to a run.
"""
import hashlib
import json
import platform
import re
import shutil
import subprocess
import tempfile
import time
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


_HEAD = re.compile(r"^## (.+) — (flood|landslide) \(highest level \d\)$")
_DAY = re.compile(r"(\d{4}-\d{2}-\d{2}) \w+/\w+ \(([1-4])\)")


def rendered_pairs(digest: str, items: list[dict]) -> set[tuple[str, str, int]]:
    """(item id, day, level) as printed in the facts lines of digest.md."""
    ids = {(it["municipality_name"], it["hazard"]): it["id"] for it in items}
    out, current = set(), None
    for line in digest.splitlines():
        m = _HEAD.match(line)
        if m:
            current = ids.get((m.group(1), m.group(2)))
        elif current and line.startswith("**Facts from source data:**"):
            out |= {(current, d, int(lv)) for d, lv in _DAY.findall(line)}
    return out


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
def run_case(case: dict, backend: str) -> dict:
    exp = case["expected"]
    rec = {k: case.get(k) for k in ("id", "split", "family", "provenance", "purpose")}
    rec["expected_outcome"] = exp["outcome"]
    rec["reviewed_by"] = case.get("reviewed_by", [])
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src, raw = prepare(case, tmp)
        rec["input_sha256"] = _hash_dir(src)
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
    rec["actual_outcome"] = log.get("outcome", "failed")
    rec["outcome_ok"] = rec["actual_outcome"] == exp["outcome"]
    rec["published"] = False  # the harness never calls approve(); publication needs a person
    rec["digest_says_unable"] = pipeline.UNABLE_EN in digest
    attempts = [a for a in log.get("attempts", []) if a.get("n") != "fallback"]
    rec["first_attempt_ok"] = bool(attempts and attempts[0].get("ok"))
    rec["first_attempt_problems"] = (attempts[0].get("problems") or [])[:5] if attempts else []
    rec["degraded"] = bool(log.get("degraded"))
    rec["attempts"] = [{k: a.get(k) for k in ("n", "backend", "ok", "cost_usd", "error", "skipped") if a.get(k) is not None}
                       for a in log.get("attempts", [])]  # why an agent attempt failed (first eval lost this)
    rec["cost_usd"] = log.get("total_cost_usd", 0.0)
    rec["cost_measured_usd"] = log.get("cost_measured_usd", 0.0)
    rec["cost_assumed_usd"] = log.get("cost_assumed_usd", 0.0)
    if exp["outcome"] in ("digest", "all_clear"):
        want = oracle(raw)
        got = {}
        for it in items:
            for d in it["days"]:
                got.setdefault(it["id"], {})[d["date"]] = max(d["level"], got.get(it["id"], {}).get(d["date"], 0))
        pairs_want = {(k, d, v) for k, dv in want.items() for d, v in dv.items()}
        pairs_got = {(k, d, v) for k, dv in got.items() for d, v in dv.items()}
        rec["fact_pairs_expected"] = len(pairs_want)
        rec["fact_pairs_correct"] = len(pairs_want & pairs_got)
        rec["fact_pairs_missing"] = sorted(pairs_want - pairs_got)[:10]
        rec["fact_pairs_extra"] = sorted(pairs_got - pairs_want)[:10]
        shown = rendered_pairs(digest, items)  # what a reader actually sees, parsed back from digest.md
        rec["rendered_pairs_correct"] = len(pairs_want & shown)
        rec["rendered_pairs_wrong"] = sorted(shown - pairs_want)[:10]
    want_flags = set(exp.get("flags", []))
    got_flags = set(log.get("flags") or {})
    rec["flags_expected"], rec["flags_actual"] = sorted(want_flags), sorted(got_flags)
    rec["flags_ok"] = want_flags == got_flags if rec["actual_outcome"] == "digest" else not want_flags
    return rec


# ---- validator challenge set ----------------------------------------------------------------------------------
def run_validator_cases(path: Path) -> list[dict]:
    out = []
    for c in json.loads(path.read_text(encoding="utf-8"))["cases"]:
        if c.get("contract", "free_text_v1") != validate.CONTRACT:
            continue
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
    rc = sum(r.get("rendered_pairs_correct", 0) for r in recs)
    rw = sum(len(r.get("rendered_pairs_wrong", [])) for r in recs)
    fc = sum(r.get("fact_pairs_correct", 0) for r in recs)
    bad = [v for v in vrecs if not v["should_accept"]]
    good = [v for v in vrecs if v["should_accept"]]
    m = {
        "cases": n,
        "outcome_correct": [cnt(lambda r: r["outcome_ok"]), n],
        "false_all_clear": [sum(1 for r in not_clear if r["actual_outcome"] == "all_clear"), len(not_clear)],
        "incomplete_reported_as_unable": [sum(1 for r in unable if r["actual_outcome"] == "unable_to_determine"), len(unable)],
        "unable_shown_in_digest": [sum(1 for r in unable if r["digest_says_unable"]), len(unable)],
        "valid_input_rejected": [sum(1 for r in usable if r["actual_outcome"] in ("unable_to_determine", "failed")), len(usable)],
        "fact_pairs_correct": [fc, fe],
        "rendered_pairs_correct": [rc, fe],
        "rendered_pairs_wrong": [rw, rc + rw],
        "flags_correct": [cnt(lambda r: r["flags_ok"]), n],
        "first_attempt_validated": [sum(1 for r in digests if r["first_attempt_ok"]), len(digests)],
        "degraded_to_template": [sum(1 for r in digests if r["degraded"]), len(digests)],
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
         "| Measure | Result |", "|---|---|"]
    labels = {"outcome_correct": "Outcome as expected", "false_all_clear": "False all-clear (should be 0)",
              "incomplete_reported_as_unable": "Incomplete/invalid input reported as 'unable to determine'",
              "unable_shown_in_digest": "'Unable to determine' visible in the output",
              "valid_input_rejected": "Valid input wrongly rejected",
              "fact_pairs_correct": "Date–level facts correct (vs. independent oracle)",
              "rendered_pairs_correct": "Date–level facts shown correctly in the digest text",
              "rendered_pairs_wrong": "Wrong date–level facts shown in the digest text (should be 0)",
              "flags_correct": "Official text withheld exactly when expected",
              "first_attempt_validated": "Draft validated on first attempt",
              "degraded_to_template": "Fell back to template", "published_without_human": "Published without a person",
              "validator_bad_text_accepted": "Validator: bad text accepted (miss)",
              "validator_good_text_rejected": "Validator: good text rejected (over-rejection)",
              "case_labels_reviewed": "Expected outcomes checked by a reviewer (eval/REVIEW.md)",
              "sentence_labels_reviewed": "Sentence labels checked by a reviewer"}
    for k, lab in labels.items():
        L.append(f"| {lab} | {_frac(*m[k])} |")
    L += [f"| Cost (USD, total) | {m['cost_usd_total']} |", f"| Latency (s, mean / max) | {m['latency_s_mean']} / {m['latency_s_max']} |",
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
             max_total_usd: float = 3.0) -> Path:
    cases_path = EVAL_DIR / "cases.json"
    vpath = EVAL_DIR / "validator_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    cases = [c for c in cases if (split == "all" or c["split"] == split) and (not only or c["id"] in only)]
    ctx = hashlib.sha256(draft_mod.load_context().encode("utf-8")).hexdigest()
    meta = {"started": datetime.now().isoformat(timespec="seconds"), "backend": backend, "split": split,
            "git_commit": _git("rev-parse", "HEAD"), "git_dirty": bool(_git("status", "--porcelain", "--", *_RESULT_INPUTS)),
            "python": platform.python_version(), "platform": platform.platform(), "context_sha256": ctx,
            "cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
            "config": {k: getattr(config, k) for k in ("MAX_BUDGET_USD", "MAX_DRAFT_ATTEMPTS", "MIN_LEVEL", "DAYS_AHEAD")}}
    if backend == "claude" and shutil.which("claude"):
        meta["claude_cli"] = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    meta["max_total_usd"] = max_total_usd
    recs, spent = [], 0.0
    for c in cases:  # a whole evaluation has its own cap on top of the per-run limit
        if spent + config.MAX_BUDGET_USD > max_total_usd:
            meta.setdefault("skipped_for_budget", []).append(c["id"])
            continue
        recs.append(run_case(c, backend))
        spent += recs[-1]["cost_usd"] or 0.0
    vrecs = [v for v in run_validator_cases(vpath) if split == "all" or v["split"] == split] if vpath.exists() else []
    metrics, md = summarise(recs, vrecs, meta)
    out = EVAL_DIR / "results" / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{backend}_{split}"
    out.mkdir(parents=True)
    (out / "results.json").write_text(json.dumps({"meta": meta, "metrics": metrics, "cases": recs,
                                                  "validator_cases": vrecs}, ensure_ascii=False, indent=1), "utf-8")
    (out / "summary.md").write_text(md, "utf-8")
    return out
