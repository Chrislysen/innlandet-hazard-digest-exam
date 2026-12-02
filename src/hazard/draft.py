"""Stage 3: draft plain-language NO+EN text. Two interchangeable backends.

template : deterministic, offline, free. Baseline + fallback.
claude   : headless Claude Code CLI, NO tools, hard budget cap, structured JSON output.
"""
import json
import math
import os
import re
import subprocess
import time
from datetime import date

from . import config
from .normalize import Item

SCHEMA = {
    "type": "object",
    "properties": {
        "entries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "municipality_id": {"type": "string"},
                    "hazard": {"type": "string", "enum": ["flood", "landslide"]},
                    "max_level": {"type": "integer", "minimum": 2, "maximum": 4},
                    "text_nb": {"type": "string"},
                    "text_en": {"type": "string"},
                },
                "required": ["id", "municipality_id", "hazard", "max_level", "text_nb", "text_en"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["entries"],
    "additionalProperties": False,
}


# permission scoping: no built-in tools, no MCP servers, no skills/settings, no session state
LOCKDOWN_FLAGS = ["--tools", "", "--strict-mcp-config", "--setting-sources", "",
                  "--disable-slash-commands", "--no-session-persistence"]


def claude_env() -> tuple[dict, str]:
    """Environment for the CLI. With ANTHROPIC_API_KEY in .env the calls are billed to that API account;
    otherwise to the logged-in Claude account. The model is always named (model_name()); HAZARD_CLAUDE_MODEL
    overrides config.CLAUDE_MODEL."""
    env = dict(os.environ)
    key = config.env_value("ANTHROPIC_API_KEY")
    if key:
        env["ANTHROPIC_API_KEY"] = key
    return env, "api_key" if key else "claude_login"


def model_name() -> str:
    """The model every CLI call asks for. Never left to the CLI's own default (F36)."""
    return config.env_value("HAZARD_CLAUDE_MODEL") or config.CLAUDE_MODEL


def model_flags() -> list[str]:
    return ["--model", model_name()]


def verify_lockdown() -> dict:
    """Ask the CLI what the agent can actually use. Must report no tools, MCP servers or skills."""
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", *LOCKDOWN_FLAGS,
           "--max-budget-usd", "0.05", *model_flags(), "--system-prompt", "Reply with one word."]
    proc = subprocess.run(cmd, input="hi", capture_output=True, text=True, encoding="utf-8", timeout=120,
                          env=claude_env()[0])
    for line in proc.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            return {"tools": ev.get("tools"), "mcp_servers": ev.get("mcp_servers"), "skills": ev.get("skills")}
    raise RuntimeError("no init event from claude CLI")


def date_runs(days) -> list[tuple[str, str]]:
    """Consecutive ISO dates grouped into (first, last) runs. A gap is never bridged."""
    runs = []
    for d in sorted(set(days)):
        if runs and (date.fromisoformat(d) - date.fromisoformat(runs[-1][1])).days == 1:
            runs[-1] = (runs[-1][0], d)
        else:
            runs.append((d, d))
    return runs


def day_levels(it: Item) -> dict[str, int]:
    """Highest level per day. The digest never states one level for days that had another."""
    out: dict[str, int] = {}
    for d in it.days:
        out[d["date"]] = max(out.get(d["date"], 0), d["level"])
    return out


def level_runs(it: Item) -> list[tuple[str, str, int]]:
    """(first, last, level) for consecutive days at the same level. A gap or a level change starts a new run."""
    runs: list[tuple[str, str, int]] = []
    for d, lv in sorted(day_levels(it).items()):
        if runs and runs[-1][2] == lv and (date.fromisoformat(d) - date.fromisoformat(runs[-1][1])).days == 1:
            runs[-1] = (runs[-1][0], d, lv)
        else:
            runs.append((d, d, lv))
    return runs


def draft_template(items: list[Item], feedback: str | None = None, budget: float | None = None,
                   deadline: float | None = None) -> dict:
    entries = []
    for it in items:
        nb_h, en_h = config.HAZARD_NAMES[it.hazard]
        entries.append({
            "id": it.id, "municipality_id": it.municipality_id, "hazard": it.hazard, "max_level": it.max_level,
            "text_nb": f"{it.municipality_name}: NVE varsler fare for {nb_h}. Se nivået for hver dag over, og følg "
                       "rådene i den offisielle teksten.",
            "text_en": f"{it.municipality_name}: NVE has issued a {en_h} warning. See the level for each day above "
                       "and follow the advice in the official text.",
        })
    return {"entries": entries, "backend": "template", "cost_usd": 0.0}


def load_context() -> str:
    """All context files the agent is meant to receive, in a fixed order."""
    parts = []
    for name, title in ("system_prompt.md", "RULES"), ("style_guide.md", "STYLE GUIDE"), ("glossary.md", "GLOSSARY"):
        text = (config.CONTEXT_DIR / name).read_text(encoding="utf-8").strip()
        parts.append(f"## {title}\n{text}")
    return "\n\n".join(parts)


class DraftError(RuntimeError):
    """A failed agent call. cost_usd is the spend the CLI reported (None when nothing usable was reported);
    assumed_usd is budget granted to calls that reported nothing usable, counted as spent; calls holds the
    per-call records made so far."""

    def __init__(self, msg: str, cost_usd: float | None = None, assumed_usd: float = 0.0,
                 calls: list[dict] | None = None):
        super().__init__(msg)
        self.cost_usd = cost_usd
        self.assumed_usd = assumed_usd
        self.calls = calls or []


def usable_cost(value) -> float | None:
    """A reported cost we can count, or None. Missing, negative, NaN or infinite values are never read as free."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def _parse_cli(out: str) -> dict | None:
    try:
        env = json.loads(out)
    except ValueError:
        return None
    if isinstance(env, list):  # some CLI versions emit an event array
        env = next((x for x in env if isinstance(x, dict) and x.get("type") == "result"), None)
    return env if isinstance(env, dict) else None


def model_payload(items: list[Item]) -> dict | list:
    """What the agent reads. Official texts repeat across municipalities (storm Hans: 550 text occurrences, 27
    distinct), so each distinct text is sent once under "texts" and items point to theirs, in order, via "text_refs".
    Used only when it is shorter; expand_payload() must give back every item's texts exactly."""
    plain = [i.to_model_dict() for i in items]
    texts: dict[str, str] = {}
    refs: dict[str, str] = {}
    out_items = []
    for d in plain:
        d = dict(d)
        keys = []
        for t in d.pop("texts"):
            if t not in refs:
                refs[t] = f"T{len(refs) + 1}"
                texts[refs[t]] = t
            keys.append(refs[t])
        d["text_refs"] = keys
        out_items.append(d)
    compact = {"texts": texts, "items": out_items}
    return compact if len(_dump(compact)) < len(_dump(plain)) else plain


def expand_payload(payload) -> list[dict]:
    if isinstance(payload, list):
        return payload
    return [{**{k: v for k, v in d.items() if k != "text_refs"}, "texts": [payload["texts"][r] for r in d["text_refs"]]}
            for d in payload["items"]]


def _dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def build_prompt(items: list[Item], feedback: str | None) -> str:
    prompt = f"<items>\n{_dump(model_payload(items))}\n</items>"
    if feedback:
        prompt += f"\n\nYour previous draft failed automatic checks. Fix exactly these problems:\n{feedback}"
    return prompt


def new_record(ids: list[str], prompt: str, budget: float) -> dict:
    return {"ids": ids, "granted_usd": round(budget, 4), "model_requested": [model_name()],
            "billing": claude_env()[1], "prompt": prompt, "cost_usd": None}


def run_cli(prompt: str, system: str, schema: dict, budget: float, timeout_s: float, rec: dict, key: str = "entries") -> dict:
    """The one locked-down CLI call (used by the draft stage and the advisory judge). Fills rec; returns the structured
    answer, a dict holding a list under `key`; raises DraftError carrying rec on any failure.
    rec["cost_usd"] is None when the CLI reported no usable cost."""
    cmd = [
        "claude", "-p", "--output-format", "json", *LOCKDOWN_FLAGS,
        "--max-budget-usd", str(round(budget, 4)),  # the CLI's own estimate-based cap, not a billing guarantee
        *model_flags(), "--system-prompt", system, "--json-schema", json.dumps(schema),
    ]
    t0 = time.monotonic()
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=timeout_s,
                              env=claude_env()[0])
    except subprocess.TimeoutExpired:
        rec.update(timeout=True, latency_s=round(time.monotonic() - t0, 2), error=f"timed out after {timeout_s:.0f} s")
        raise DraftError(f"claude CLI timed out after {timeout_s:.0f} s", calls=[rec])
    rec.update(exit_code=proc.returncode, latency_s=round(time.monotonic() - t0, 2))
    env = _parse_cli(proc.stdout.strip())
    if env is None:
        rec["error"] = (proc.stderr or proc.stdout).strip()[:500]
        raise DraftError(f"claude CLI failed ({proc.returncode}): {rec['error']}", calls=[rec])
    rec.update(envelope=env, subtype=env.get("subtype"), is_error=bool(env.get("is_error")), usage=env.get("usage"),
               models_observed=sorted((env.get("modelUsage") or {}).keys()) or None,
               cost_usd=usable_cost(env.get("total_cost_usd")), cost_reported_raw=env.get("total_cost_usd"))
    if proc.returncode != 0 or env.get("is_error"):  # e.g. its own budget limit; keep the reported cost
        rec["error"] = str(env.get("result"))[:300]
        raise DraftError(f"claude returned an error ({env.get('subtype') or proc.returncode}): {rec['error']}",
                         calls=[rec])
    if rec["cost_usd"] is not None and rec["cost_usd"] > budget + 1e-9:
        rec["error"] = f"reported cost ${rec['cost_usd']} exceeds the granted ${budget}"
        rec["overrun"] = True
        raise DraftError(rec["error"], calls=[rec])
    data = env.get("structured_output")
    if data is None:
        try:
            data = json.loads(env["result"])
        except (KeyError, TypeError, ValueError) as e:
            rec["error"] = f"no structured output: {e}"[:300]
            raise DraftError(rec["error"], calls=[rec])
    if not isinstance(data, dict) or not isinstance(data.get(key), list):
        rec["error"] = f"structured output has no {key} list"
        raise DraftError(rec["error"], calls=[rec])
    return data


def _call_claude(items: list[Item], feedback: str | None, budget: float, timeout_s: float = 300) -> tuple[list[dict], dict]:
    """One CLI call. Returns (entries, record); raises DraftError carrying the record on any failure.
    record["cost_usd"] is None when the CLI reported no usable cost."""
    prompt = build_prompt(items, feedback)
    rec = new_record([i.id for i in items], prompt, budget)
    return run_cli(prompt, load_context(), SCHEMA, budget, timeout_s, rec)["entries"], rec


_ENTRY_NO = re.compile(r"^entry #(\d+)")


def _feedback_for(feedback: str | None, ids: set[str], all_ids: set[str], offset: int, size: int) -> str | None:
    """The validator lines for this chunk: lines about its items ("- 3446-flood.text_nb: ..."), lines about entry
    numbers that fall in it (renumbered to the chunk), and lines about no item at all (structural, sent to every chunk)."""
    if not feedback:
        return None
    keep = []
    for line in feedback.splitlines():
        body = line.lstrip("- ")
        head = body.split(":", 1)[0].split(".", 1)[0]
        m = _ENTRY_NO.match(body)
        if head in ids:
            keep.append(line)
        elif m:
            n = int(m.group(1))
            if offset <= n < offset + size:
                keep.append("- " + _ENTRY_NO.sub(f"entry #{n - offset}", body, count=1))
        elif head not in all_ids:
            keep.append(line)
    return "\n".join(keep) or None


def draft_claude(items: list[Item], feedback: str | None = None, budget: float | None = None,
                 deadline: float | None = None) -> dict:
    """Large windows go in chunks of config.MAX_ITEMS_PER_CALL items (F16); the budget is shared, and what a chunk
    does not spend carries over to the next. A call without a usable cost report is counted at its full grant.
    deadline is a time.monotonic() value for the whole drafting stage."""
    budget = config.MAX_BUDGET_USD if budget is None else budget
    size = config.MAX_ITEMS_PER_CALL
    parts = [items[k:k + size] for k in range(0, len(items), size)] or [[]]
    all_ids = {i.id for i in items}
    entries, known, assumed, calls = [], 0.0, 0.0, []
    for n, part in enumerate(parts):
        where = f"chunk {n + 1}/{len(parts)}"
        share = round((budget - known - assumed) / (len(parts) - n), 4)
        if share < config.MIN_ATTEMPT_BUDGET_USD:
            raise DraftError(f"{where}: budget left per chunk (${share}) is below the minimum", known, assumed, calls)
        left = None if deadline is None else deadline - time.monotonic()
        if left is not None and left < 5:
            raise DraftError(f"{where}: drafting deadline reached", known, assumed, calls)
        try:
            got, rec = _call_claude(part, _feedback_for(feedback, {i.id for i in part}, all_ids, n * size, size),
                                    share, min(config.CALL_TIMEOUT_S, left) if left is not None else config.CALL_TIMEOUT_S)
        except DraftError as e:
            for r in e.calls:
                r["chunk"] = n + 1
            calls += e.calls
            cost = e.calls[-1].get("cost_usd") if e.calls else None
            if cost is None:
                assumed += share
            else:
                known += cost
            raise DraftError(f"{where}: {e}", known, round(assumed, 4), calls) from e
        rec["chunk"] = n + 1
        calls.append(rec)
        got_ids = [g.get("id") for g in got if isinstance(g, dict)]
        rec["ids_returned"] = got_ids
        if rec["cost_usd"] is None:
            assumed += share  # reported nothing usable: never treated as free
        else:
            known += rec["cost_usd"]
        entries += got
    return {"entries": entries, "backend": "claude", "cost_usd": round(known, 6), "cost_assumed_usd": round(assumed, 4),
            "calls": len(parts), "call_log": calls, "billing": claude_env()[1],
            "model": model_name()}


BACKENDS = {"template": draft_template, "claude": draft_claude}
