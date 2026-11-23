"""Advisory meaning judge: a second, tool-less model call compares each summary with NVE's own text and flags what
may not match, for the person at the approval step to read.

ADVISORY ONLY. It never approves, rejects, edits or publishes, and it writes one new file (judge.json) that is not part
of the hashes `approve` verifies. A flag is a pointer for a reader, not a finding; an answer that cannot be read is a
"judge_error", never "supported". The call goes through draft.run_cli (the same locked-down CLI path as drafting).
"""
import hashlib
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import config, draft
from .normalize import Item

CATEGORIES = ("contradicts_source", "not_in_source", "advice_changed_or_missing", "severity_changed", "other")
VERDICTS = ("supported", "flag")
DEFAULT_BATCH = 5        # (item, summary) pairs per call
GRANT_USD = 0.015        # budget granted to one call; a call without a usable cost report counts as this much
CALL_TIMEOUT_S = 180
MAX_TEXT = 400           # characters kept of a flagged sentence or a reason
FIELDS = ("text_nb", "text_en")

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"results": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "verdict": {"type": "string", "enum": list(VERDICTS)},
            "flags": {"type": "array", "items": {
                "type": "object",
                "properties": {"sentence": {"type": "string"}, "category": {"type": "string", "enum": list(CATEGORIES)},
                               "reason": {"type": "string"}},
                "required": ["sentence", "category", "reason"], "additionalProperties": False}},
        },
        "required": ["id", "verdict", "flags"], "additionalProperties": False}}},
    "required": ["results"], "additionalProperties": False,
}


@dataclass
class Unit:
    key: str      # caller's name for the pair, e.g. "3446-flood.text_nb"; never shown to the model
    item: Item
    text: str     # the summary
    lang: str     # "nb" | "en"


# The pipeline's `python -m hazard judge` keeps using v1 until the students decide between v1 and v2 (ST4, see
# logs/stress/ST4_protocol.md, amendment); v2 differs by one rule and is used only by scripts/judge_benchmark.py --variant v2.
PROMPT_V1 = config.CONTEXT_DIR / "judge_prompt.md"


def load_prompt(path: Path | None = None) -> str:
    return (path or PROMPT_V1).read_text(encoding="utf-8").strip()


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def source_texts(item: Item) -> list[str]:
    """NVE's own texts as the drafting stage saw them (capped); the complete official text if there are none."""
    texts = [t for t in item.texts if t] or [o[k] for o in item.official for k in ("main", "warning", "advice") if o.get(k)]
    return [t[:config.MAX_SOURCE_TEXT_CHARS] for t in texts]


def build_prompt(units: list[Unit]) -> tuple[str, dict[str, str]]:
    """The prompt and {opaque id: unit key}. Each distinct source is sent once. Ids carry no information about the pair."""
    sources: dict[str, list[str]] = {}
    refs: dict[tuple, str] = {}
    pairs, id_map = [], {}
    for n, u in enumerate(units, 1):
        src = tuple(source_texts(u.item))
        if src not in refs:
            refs[src] = f"S{len(refs) + 1}"
            sources[refs[src]] = list(src)
        pid = f"p{n}"
        id_map[pid] = u.key
        pairs.append({"id": pid, "language": u.lang, "municipality": u.item.municipality_name, "hazard": u.item.hazard,
                      "source_ref": refs[src], "summary": u.text})
    return f"<pairs>\n{draft._dump({'sources': sources, 'pairs': pairs})}\n</pairs>", id_map


def judge_error(msg: str) -> dict:
    return {"verdict": "judge_error", "flags": [], "error": str(msg)[:300]}


def _entry(r: dict) -> dict:
    v = r.get("verdict")
    v = v.strip().lower() if isinstance(v, str) else None
    if v not in VERDICTS:
        return judge_error(f"invalid verdict {r.get('verdict')!r}")
    raw = [] if r.get("flags") is None else r.get("flags")
    if not isinstance(raw, list):
        return judge_error("flags is not a list")
    flags = []
    for f in raw:
        if not isinstance(f, dict) or not isinstance(f.get("sentence"), str):
            return judge_error("malformed flag")
        cat = f.get("category")
        reason = f.get("reason")
        flags.append({"sentence": f["sentence"][:MAX_TEXT], "category": cat if cat in CATEGORIES else "other",
                      "reason": reason[:MAX_TEXT] if isinstance(reason, str) and reason.strip() else "(no reason given)"})
    if v == "flag" and not flags:
        return judge_error("verdict flag without a flagged sentence")
    out = {"verdict": v, "flags": flags, "error": None}
    if v == "supported" and flags:  # contradictory: the flags are shown, never dropped
        out.update(verdict="flag", note="answer said supported but listed flags")
    return out


def parse_results(results, ids: list[str]) -> dict[str, dict]:
    """One entry per expected id. A missing, repeated or unreadable answer is a judge_error, never 'supported'."""
    seen: dict[str, list[dict]] = {}
    for r in results if isinstance(results, list) else []:
        if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"] in ids:
            seen.setdefault(r["id"], []).append(r)
    return {i: (_entry(seen[i][0]) if len(seen.get(i, [])) == 1
                else judge_error("missing from the answer" if i not in seen else "answered more than once")) for i in ids}


def lenient(rec: dict) -> dict | None:
    """Last resort when the CLI gave no structured output: JSON in the text answer, possibly in a code fence or after a
    sentence. Only a dict with a results list is accepted; anything else stays an error."""
    text = (rec.get("envelope") or {}).get("result")
    if not isinstance(text, str):
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    for cand in (text, text[text.find("{"):text.rfind("}") + 1]):
        try:
            data = json.loads(cand)
        except ValueError:
            continue
        if isinstance(data, dict) and isinstance(data.get("results"), list):
            return data
    return None


def judge_batch(units: list[Unit], grant: float = GRANT_USD, timeout_s: float = CALL_TIMEOUT_S,
                prompt_file: Path | None = None) -> tuple[dict[str, dict], dict]:
    """One model call for these units. Returns ({unit key: entry}, call record); never raises on a failed call: every
    unit then gets a judge_error. record["cost_usd"] is None when the CLI reported no usable cost."""
    prompt, id_map = build_prompt(units)
    system = load_prompt(prompt_file)
    rec = draft.new_record(list(id_map), prompt, grant)
    rec.update(keys=[u.key for u in units], id_map=id_map, prompt_sha256=sha256(prompt), system_sha256=sha256(system))
    try:
        data = draft.run_cli(prompt, system, JUDGE_SCHEMA, grant, timeout_s, rec, key="results")
    except draft.DraftError as e:
        ok = rec.get("envelope") and rec.get("exit_code") == 0 and not (rec.get("is_error") or rec.get("overrun"))
        data = lenient(rec) if ok else None
        if data is None:
            rec["failed"] = True
            return {u.key: judge_error(e) for u in units}, rec
        rec.pop("error", None)
        rec["lenient_parse"] = True
    got = parse_results(data["results"], list(id_map))
    return {id_map[i]: v for i, v in got.items()}, rec


def affordable(spent: float, grant: float, cap: float | None) -> bool:
    """Hard stop: another call is allowed only if what is spent (measured + assumed) plus its grant stays within the cap."""
    return cap is None or spent + grant <= cap + 1e-9


def judge_units(units: list[Unit], batch_size: int = DEFAULT_BATCH, max_total_usd: float | None = None,
                grant: float = GRANT_USD, timeout_s: float = CALL_TIMEOUT_S, deadline: float | None = None,
                prompt_file: Path | None = None) -> dict:
    """Judge every unit in batches. Units that could not be judged (cap or deadline reached, failed call) are
    judge_errors. A call without a usable cost report is counted at its full grant."""
    verdicts, calls, measured, assumed, stopped = {}, [], 0.0, 0.0, None
    for k in range(0, len(units), max(1, batch_size)):
        chunk = units[k:k + max(1, batch_size)]
        left = None if deadline is None else deadline - time.monotonic()
        if stopped is None and not affordable(measured + assumed, grant, max_total_usd):
            stopped = f"total cap ${max_total_usd} reached (spent ${round(measured + assumed, 4)}, next grant ${grant})"
        if stopped is None and left is not None and left < 5:
            stopped = "deadline reached"
        if stopped:
            verdicts.update({u.key: judge_error(f"not judged: {stopped}") for u in chunk})
            continue
        got, rec = judge_batch(chunk, grant, min(timeout_s, left) if left is not None else timeout_s, prompt_file)
        rec["batch"] = len(calls) + 1
        calls.append(rec)
        verdicts.update(got)
        if rec["cost_usd"] is None:
            assumed += grant
        else:
            measured += rec["cost_usd"]
    return {"verdicts": verdicts, "calls": calls, "cost_usd": round(measured, 6), "cost_assumed_usd": round(assumed, 4),
            "stopped": stopped}


# ---------- run folder ----------
def summarize(entries: list[dict]) -> dict:
    n = {v: sum(e["verdict"] == v for e in entries) for v in (*VERDICTS, "judge_error")}
    return {"units": len(entries), **n}


def judge_run(run_dir: Path, batch_size: int = DEFAULT_BATCH, max_total_usd: float | None = None,
              grant: float = GRANT_USD, rerun: bool = False, prompt_file: Path | None = None) -> dict | None:
    """Judge the summaries of a validated run and write judge.json next to its files. Reads items.json and draft.json
    (verified against the hashes of log.json first), changes nothing else, and is never read by approve's checks."""
    from . import pipeline  # late: pipeline does not import this module
    run_dir = Path(run_dir)
    pipeline.verify_run(run_dir)
    target = run_dir / "judge.json"
    if target.exists() and not rerun:
        raise pipeline.Halted(f"{target.name} already exists in {run_dir.name}; use --rerun to judge again (costs money)")
    items = {d["id"]: Item(**d) for d in json.loads((run_dir / "items.json").read_text("utf-8"))}
    dr = json.loads((run_dir / "draft.json").read_text("utf-8"))
    if str(dr.get("backend")) in ("template", "none (all clear)") or not dr.get("entries"):
        return None  # fixed wording or nothing to say: no model-written text to judge
    units = [Unit(f"{e['id']}.{f}", items[e["id"]], e[f], f[-2:]) for e in dr["entries"] if e.get("id") in items
             for f in FIELDS if isinstance(e.get(f), str)]
    res = judge_units(units, batch_size, max_total_usd, grant, prompt_file=prompt_file)
    entries = [{"item": u.key.rsplit(".", 1)[0], "field": u.key.rsplit(".", 1)[1], **res["verdicts"][u.key]} for u in units]
    log = json.loads((run_dir / "log.json").read_text("utf-8"))
    doc = {"advisory": "Advisory only: these flags are pointers for the person who approves; the judge can be wrong in both "
                       "directions and nothing is approved, rejected or changed by it.",
           "judged_files_sha256": log.get("data_sha256"), "model": config.env_value("HAZARD_CLAUDE_MODEL") or "cli default",
           "models_observed": sorted({m for c in res["calls"] for m in c.get("models_observed") or []}),
           "batch_size": batch_size, "grant_usd": grant, "summary": summarize(entries), "entries": entries,
           "cost_usd": res["cost_usd"], "cost_assumed_usd": res["cost_assumed_usd"], "stopped": res["stopped"],
           "calls": res["calls"]}
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    return doc


def format_report(doc: dict) -> str:
    """Short list for the reviewer."""
    s = doc["summary"]
    L = [f"advisory judge ({doc['model']}): {s['units']} texts, {s['flag']} flagged, {s['judge_error']} judge errors; "
         f"cost ${doc['cost_usd']} measured + ${doc['cost_assumed_usd']} assumed. Advisory only: the approval stays yours."]
    for e in doc["entries"]:
        if e["verdict"] == "flag":
            for f in e["flags"]:
                L.append(f"  FLAG  {e['item']} {e['field']} [{f['category']}] \"{f['sentence']}\" -- {f['reason']}")
        elif e["verdict"] == "judge_error":
            L.append(f"  ERROR {e['item']} {e['field']}: {e['error']} (not judged; read it yourself)")
    return "\n".join(L)


def note_for(run_dir: Path) -> str | None:
    """The one line `approve` prints when judge.json exists."""
    f = Path(run_dir) / "judge.json"
    if not f.exists():
        return None
    try:
        entries = json.loads(f.read_text("utf-8"))["entries"]
        flags = sum(e["verdict"] == "flag" for e in entries)
        errors = sum(e["verdict"] == "judge_error" for e in entries)
    except (OSError, ValueError, KeyError, TypeError):
        return "advisory judge: judge.json is unreadable (see judge.json)"
    return f"advisory judge: {flags} flags" + (f", {errors} judge errors" if errors else "") + " (see judge.json)"
