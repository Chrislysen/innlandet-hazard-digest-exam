"""Orchestrates the stages, enforces the kill switch, writes an auditable run directory."""
import hashlib
import html
import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import config, fetch, normalize, draft as draft_mod, judge as judge_mod, validate as validate_mod

FOOTER_NB = "Kilde: NVE/Varsom, {src}. Varselet er veiledende. Ved fare for liv og helse, ring 110/112."
FOOTER_EN = "Source: NVE/Varsom, {src}. Advisory only. In an emergency call 110/112."
UNOFFICIAL_EN = "(Unofficial English summary; NVE's own English text can differ.)"
REVIEW_NOTE = "Summary text is machine-written and checked only for listed facts; a person must read it before publication."
OFFICIAL_LABELS = (("Warning", "main"), ("Situation", "warning"), ("Advice", "advice"),
                   ("Consequences", "consequence"), ("Level meaning", "level_meaning"))
WITHHELD = ("Official text withheld: it contains a link or instruction-like text that this harness does not "
            "reproduce. Read the original at https://www.varsom.no/flom-og-jordskred/ .")


class Halted(RuntimeError):
    pass


class DataQualityError(RuntimeError):
    pass


def baseline_days(stats: dict, expected: dict) -> list[str]:
    """Replay mode: days present for (nearly) every expected municipality and hazard. Days carried by only a few
    records (e.g. one archived warning) are not part of the baseline."""
    pairs = [(h, mid) for h, cov in stats["coverage"].items() for mid in expected if mid in cov]
    count: dict[str, int] = {}
    for h, mid in pairs:
        for d in stats["coverage"][h][mid]:
            count[d] = count.get(d, 0) + 1
    need = 0.9 * len(expected) * len(stats["coverage"])
    return sorted(d for d, n in count.items() if n >= need)


def wrong_names(pairs, expected: dict | None = None) -> list[str]:
    """The (municipality id, name) pairs that are not a pair of the reference list, worded for a message (F41).

    The name is what a reader sees as the heading of a warning; the id is what the levels are kept under. A name that
    belongs to another id, another spelling of the right name, and an id the list does not have are all refused: the
    list is the only thing here that says which name belongs to which id.

    An id the list does not have is refused whatever its name is, also when the feed gives it no name or null (name
    None here). The first version asked whether the list's name for the id differed from the given name; for an
    unknown id without a name both were None, so the entry passed."""
    expected = config.expected_municipalities() if expected is None else expected
    return [f"{mid} named {name!r}, " + (f"expected {expected[mid]!r}" if mid in expected else "id not in the list")
            for mid, name in pairs if mid not in expected or expected[mid] != name]


def check_data_quality(stats: dict, today: date | None = None, window: list[str] | None = None) -> list[str]:
    """Incomplete, unassessed or stale warning data must never be reported as 'all clear'.

    Requires, for EVERY hazard, every expected Innlandet municipality id and an assessed warning level (1-4) for each
    expected day. Live mode: today and the next DAYS_AHEAD days. Replay mode (today=None): the baseline days of the
    snapshot. Returns the covered days so the digest can state exactly what it covers.

    Also requires that every Innlandet municipality in the feed has an id of the reference list and carries the name
    the list gives that id (F41): a warning must never be printed under the name of another municipality, and an id
    the list does not know is refused with or without a name.
    """
    expected = config.expected_municipalities()
    problems = []
    if today is not None:
        days = [(today + timedelta(days=k)).isoformat() for k in range(config.DAYS_AHEAD + 1)]
    elif window is not None:  # replay of a capture that recorded its requested window
        first = date.fromisoformat(window[0])
        days = [(first + timedelta(days=k)).isoformat() for k in range((date.fromisoformat(window[1]) - first).days + 1)]
    else:
        days = baseline_days(stats, expected)
        runs = draft_mod.date_runs(days)
        if len(runs) > 1:  # a day missing in the middle must not silently drop out of the digest
            problems.append(f"forecast days are not consecutive: {_span(days)}")
    if not days:
        problems.append("no forecast day is covered for all municipalities")
    for hazard, cov in stats["coverage"].items():
        missing = sorted(set(expected) - set(cov))
        if missing:
            names = ", ".join(f"{expected[m]} ({m})" for m in missing[:5])
            problems.append(f"{hazard}: {len(missing)} expected municipalities missing from the feed: {names}")
        wrong = wrong_names(((mid, n) for mid, given in sorted(stats["names"][hazard].items()) for n in given), expected)
        if wrong:
            problems.append(f"{hazard}: municipality id and name do not match the reference list ({len(wrong)}): "
                            + "; ".join(wrong[:5]))
        gaps = {mid: [d for d in days if d not in cov[mid]] for mid in expected if mid in cov}
        gaps = {mid: g for mid, g in gaps.items() if g}
        if gaps:
            first = next(iter(gaps))
            problems.append(f"{hazard}: {len(gaps)} municipalities lack an assessed warning level for "
                            f"{sorted({d for g in gaps.values() for d in g})} (e.g. {expected[first]})")
    if problems:
        raise DataQualityError("; ".join(problems) + " (incomplete data is not 'all clear')")
    return days


def _streak() -> int:
    try:
        return int(config.FAILURE_STREAK_FILE.read_text())
    except (OSError, ValueError):
        return 0


def _set_streak(n: int):
    config.OUT_DIR.mkdir(parents=True, exist_ok=True)
    config.FAILURE_STREAK_FILE.write_text(str(n))


def check_kill_switch():
    if config.KILL_FILE.exists():
        raise Halted(f"kill switch engaged ({config.KILL_FILE.name} exists). Fix the cause, then delete it.")


def source_window(source_dir: Path | None) -> list[str] | None:
    """Requested date window recorded by scripts/capture_archive.py, if the replay input has one."""
    f = Path(source_dir) / "source.json" if source_dir else None
    if f is None or not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8")).get("window")


def fixture_label(source_dir: Path | None) -> str | None:
    if source_dir is None:
        return None
    f = Path(source_dir) / "label.txt"
    return f.read_text(encoding="utf-8").strip() if f.exists() else "OFFLINE INPUT (not live data)."


def facts_line(it) -> str:
    hz_nb, hz_en = config.HAZARD_NAMES[it.hazard]
    days = " · ".join(f"{d} {config.LEVEL_COLORS[lv][0]}/{config.LEVEL_COLORS[lv][1]} ({lv})"
                      for d, lv in sorted(draft_mod.day_levels(it).items()))
    return f"{hz_nb} / {hz_en} · per dag / by day: {days}"


def _is_replay(items, today: date) -> bool:
    return bool(items) and all(d["date"] < today.isoformat() for i in items for d in i.days)


def _span(days):
    """'2026-10-28 – 2026-10-30' only for consecutive days; gaps are listed separately, never bridged."""
    return ", ".join(a if a == b else f"{a} – {b}" for a, b in draft_mod.date_runs(days))


def render(items, draft: dict, today: date, label: str | None = None, flags: dict | None = None,
           covered_days: list[str] | None = None) -> str:
    flags = flags or {}
    span = _span(covered_days) if covered_days else "the covered period"
    L = [f"# Innlandet hazard digest — {today.isoformat()}", ""]
    if label:
        L += [f"> **{label}**", ""]
    if _is_replay(items, today):
        L += ["> **ARCHIVED REPLAY:** every warning below is dated before today. This is not a current warning.", ""]
    if not items:
        L += [f"Ingen flom- eller jordskredvarsler på gult nivå eller høyere i Innlandet for {span}.",
              f"No flood or landslide warnings at yellow level or above in Innlandet for {span}.", ""]
    else:
        by_id = {e["id"]: e for e in draft["entries"]}
        for it in items:
            e = by_id[it.id]
            L += [f"## {it.municipality_name} — {it.hazard} (highest level {it.max_level})",
                  f"**Facts from source data:** {facts_line(it)}", "",
                  e["text_nb"], "", f"{e['text_en']} {UNOFFICIAL_EN}", ""]
            if flags.get(it.id):
                L += [f"**{WITHHELD}**", ""]
                continue
            for o in it.official:
                L += [f"**Official NVE text (Norwegian, complete; only whitespace normalised)** — valid {', '.join(o['dates'])}:"]
                for label_, key in OFFICIAL_LABELS:
                    if o[key]:
                        L += [f"- *{label_}:* {o[key]}"]
                L += [""]
    L += ["---", REVIEW_NOTE, FOOTER_NB.format(src=config.SOURCE_URL), FOOTER_EN.format(src=config.SOURCE_URL),
          *sorted({config.ATTRIBUTION[i.hazard] for i in items}),
          f"Generated by backend: {draft.get('backend', 'none')}. Status: PENDING HUMAN APPROVAL."]
    return "\n".join(L) + "\n"


_BADGE = {2: ("#f2c94c", "#000"), 3: ("#f2994a", "#000"), 4: ("#eb5757", "#fff")}


def render_html(items, draft: dict, today: date, label: str | None = None, flags: dict | None = None,
                covered_days: list[str] | None = None) -> str:
    flags = flags or {}
    esc = html.escape
    span = _span(covered_days) if covered_days else "the covered period"
    banners = []
    if label:
        banners.append(f'<p class="warn"><b>{esc(label)}</b></p>')
    if _is_replay(items, today):
        banners.append('<p class="warn"><b>ARCHIVED REPLAY:</b> every warning below is dated before today. '
                       "This is not a current warning.</p>")
    cards = []
    by_id = {e["id"]: e for e in draft["entries"]}
    for it in items:
        e = by_id[it.id]
        bg, fg = _BADGE[it.max_level]
        if flags.get(it.id):
            official = f'<p class="warn"><b>{esc(WITHHELD)}</b></p>'
        else:
            rows = "".join(f"<p><i>Valid {esc(', '.join(o['dates']))}:</i></p>"  # advice can change between days
                           + "".join(f"<p><b>{esc(k_)}:</b> {esc(o[k])}</p>" for k_, k in OFFICIAL_LABELS if o[k])
                           for o in it.official)
            official = (f"<details><summary>Official NVE text (Norwegian, complete; only whitespace normalised)</summary>{rows}"
                        "</details>") if rows else ""
        cards.append(
            f'<section><h2>{esc(it.municipality_name)} <span class="b" style="background:{bg};color:{fg}">'
            f'{esc(it.hazard)} · highest level {it.max_level}</span></h2>'
            f"<p><small><b>Facts from source data:</b> {esc(facts_line(it))}</small></p>"
            f'<p lang="nb">{esc(e["text_nb"])}</p>'
            f'<p lang="en">{esc(e["text_en"])} <small>{esc(UNOFFICIAL_EN)}</small></p>{official}</section>')
    body = "".join(cards) or (f"<p>Ingen flom- eller jordskredvarsler på gult nivå eller høyere i Innlandet for {esc(span)}.</p>"
                              f"<p>No flood or landslide warnings at yellow level or above in Innlandet for {esc(span)}.</p>")
    attribution = "<br>".join(esc(a) for a in sorted({config.ATTRIBUTION[i.hazard] for i in items}))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Innlandet hazard digest {today.isoformat()}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem}}
section{{border:1px solid #ccc;border-radius:8px;padding:.5rem 1rem;margin:1rem 0}}
.b{{font-size:.7em;padding:.15em .6em;border-radius:1em;vertical-align:middle}}
.warn{{background:#fff3d6;padding:.4rem .8rem;border-radius:6px}}
p[lang=en]{{color:#444}}footer{{color:#666;font-size:.85em}}</style>
<h1>Innlandet hazard digest — {today.isoformat()}</h1>{"".join(banners)}{body}
<footer><p>{esc(REVIEW_NOTE)}</p><p>{esc(FOOTER_NB.format(src=config.SOURCE_URL))}<br>{esc(FOOTER_EN.format(src=config.SOURCE_URL))}
<br>{attribution}</p>
<p>Backend: {esc(str(draft.get("backend")))}. Status: pending human approval.</p></footer></html>"""


UNABLE_NB = ("KAN IKKE AVGJØRES. Varseldata fra NVE er ufullstendige eller ugyldige, så det er ikke mulig å si om det "
             "finnes varsler. Dette er IKKE en melding om at alt er normalt. Sjekk varsom.no.")
UNABLE_EN = ("UNABLE TO DETERMINE. The NVE warning data is incomplete or invalid, so it is not possible to say whether "
             "warnings exist. This is NOT an all-clear. Check varsom.no.")


def render_unable(reason: str, today: date, label: str | None = None) -> tuple[str, str]:
    """Shown instead of a digest when the input cannot be trusted. Visibly different from an all-clear."""
    md = "\n".join([f"# Innlandet hazard digest — {today.isoformat()}", ""] + ([f"> **{label}**", ""] if label else [])
                   + [f"**{UNABLE_NB}**", "", f"**{UNABLE_EN}**", "", f"Reason: {reason}", "", "---",
                      FOOTER_NB.format(src=config.SOURCE_URL), FOOTER_EN.format(src=config.SOURCE_URL),
                      "Status: NOT PUBLISHABLE (unable to determine)."]) + "\n"
    esc = html.escape
    page = (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>Innlandet hazard digest {today.isoformat()}</title>"
            f"<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem}}"
            f".unable{{background:#e8e8e8;border:2px dashed #555;padding:.6rem 1rem;border-radius:8px}}</style>"
            f"<h1>Innlandet hazard digest — {today.isoformat()}</h1>"
            + (f"<p><b>{esc(label)}</b></p>" if label else "")
            + f'<div class="unable"><p lang="nb"><b>{esc(UNABLE_NB)}</b></p><p lang="en"><b>{esc(UNABLE_EN)}</b></p></div>'
            f"<p><small>Reason: {esc(reason)}</small></p><footer><p>{esc(FOOTER_NB.format(src=config.SOURCE_URL))}<br>"
            f"{esc(FOOTER_EN.format(src=config.SOURCE_URL))}</p><p>Status: not publishable (unable to determine).</p>"
            f"</footer></html>")
    return md, page


def run(backend: str = "template", source_dir: Path | None = None, today: date | None = None) -> Path:
    check_kill_switch()
    live = source_dir is None
    today = today or date.today()
    run_dir = config.OUT_DIR / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log = {"started": datetime.now().isoformat(timespec="seconds"), "backend_requested": backend,
           "mode": "live" if live else "replay", "attempts": [], "total_cost_usd": 0.0,
           "source": "live" if live else _rel(source_dir), "label": fixture_label(source_dir)}
    stage = "input"  # failures before drafting mean the data cannot be trusted: "unable to determine"
    try:
        raw = fetch.fetch_all(today) if live else fetch.load_dir(source_dir)             # stage 1
        items, stats = normalize.normalize(raw)                                          # stage 2
        log["stats"] = stats
        window = source_window(source_dir)
        days = check_data_quality(stats, today if live else None, window)
        log["covered_days"] = days
        stage = "draft"
        flags = {i.id: f for i in items if (f := validate_mod.official_flags(i))}
        log["flags"] = flags
        (run_dir / "items.json").write_text(
            json.dumps([i.to_dict() for i in items], ensure_ascii=False, indent=1), "utf-8")
        if not items:                                                                    # nothing to say: skip the LLM
            draft = {"entries": [], "backend": "none (all clear)", "cost_usd": 0.0}
            result = validate_mod.validate(items, draft)
        else:
            draft, result = None, None
            feedback, measured, assumed = None, 0.0, 0.0
            deadline = time.monotonic() + config.DRAFT_DEADLINE_S
            for attempt in range(1, config.MAX_DRAFT_ATTEMPTS + 1):                      # stage 3 + 4 with one repair
                remaining = round(config.MAX_BUDGET_USD - measured - assumed, 4)
                if backend != "template" and remaining < config.MIN_ATTEMPT_BUDGET_USD:
                    log["attempts"].append({"n": attempt, "backend": backend, "skipped": "run budget exhausted"})
                    break
                try:
                    cand = draft_mod.BACKENDS[backend](items, feedback, remaining, deadline=deadline)
                except Exception as e:  # agent/CLI failure
                    if isinstance(e, draft_mod.DraftError):
                        known, unknown, calls = e.cost_usd or 0.0, e.assumed_usd, e.calls
                    else:  # not even a typed error: treat everything we granted as spent
                        known, unknown, calls = 0.0, remaining, []
                    measured += known
                    assumed += unknown
                    log["attempts"].append({"n": attempt, "backend": backend, "error": str(e)[:300],
                                            "cost_usd": round(known, 6), "cost_assumed_usd": round(unknown, 4),
                                            "calls": len(calls)})
                    _save_attempt(run_dir, attempt, {"backend": backend, "error": str(e), "feedback": feedback,
                                                     "granted_usd": remaining, "call_log": calls})
                    break
                measured += cand.get("cost_usd", 0.0)
                assumed += cand.get("cost_assumed_usd", 0.0)
                res = validate_mod.validate(items, cand)
                log["attempts"].append({"n": attempt, "backend": backend, "ok": res.ok,
                                        "problems": res.problems, "cost_usd": cand.get("cost_usd", 0),
                                        **{k: cand[k] for k in ("cost_assumed_usd", "billing", "model", "calls")
                                           if k in cand}})
                _save_attempt(run_dir, attempt, {"backend": backend, "feedback": feedback, "granted_usd": remaining,
                                                 "entries": cand.get("entries"), "ok": res.ok, "problems": res.problems,
                                                 "call_log": cand.get("call_log", [])})
                if res.ok:
                    draft, result = cand, res
                    break
                feedback = res.feedback()
            log.update(cost_measured_usd=round(measured, 4), cost_assumed_usd=round(assumed, 4),
                       total_cost_usd=round(measured + assumed, 4))
            if draft is None and backend != "template":                                  # graceful degradation
                cand = draft_mod.draft_template(items)
                res = validate_mod.validate(items, cand)
                log["attempts"].append({"n": "fallback", "backend": "template", "ok": res.ok, "problems": res.problems})
                log["degraded"] = True
                if res.ok:
                    draft, result = cand, res
            if draft is None:
                raise RuntimeError("no valid draft produced (see log.json)")
        label = fixture_label(source_dir)
        md = render(items, draft, today, label, flags, days)
        page = render_html(items, draft, today, label, flags, days)
        final_problems = validate_mod.check_rendered(md) + validate_mod.check_rendered(page)
        if final_problems:
            raise RuntimeError("final output failed the output gate: " + "; ".join(final_problems[:3]))
        (run_dir / "digest.md").write_text(md, "utf-8")
        (run_dir / "digest.html").write_text(page, "utf-8")
        (run_dir / "draft.json").write_text(json.dumps({"backend": draft.get("backend"), "entries": draft["entries"]},
                                                       ensure_ascii=False, indent=1), "utf-8")
        log["digest_sha256"] = {n: _sha256(run_dir / n) for n in ("digest.md", "digest.html")}
        log["data_sha256"] = {n: _sha256(run_dir / n) for n in ("items.json", "draft.json")}  # what the app reads
        log["replay"] = _is_replay(items, today)
        log.update(ok=result.ok, validated_entries=result.checked, status="pending_approval",
                   outcome="digest" if items else "all_clear")
        _set_streak(0)
        return run_dir
    except Exception as e:
        if stage == "input":
            md, page = render_unable(str(e)[:500], today, fixture_label(source_dir))
            (run_dir / "digest.md").write_text(md, "utf-8")
            (run_dir / "digest.html").write_text(page, "utf-8")
        log.update(ok=False, error=str(e)[:500], status="failed",
                   outcome="unable_to_determine" if stage == "input" else "failed")
        n = _streak() + 1
        _set_streak(n)
        if n >= config.MAX_CONSECUTIVE_FAILURES:
            config.KILL_FILE.write_text(f"auto-engaged after {n} consecutive failed runs: {e}\n", encoding="utf-8")
        raise
    finally:
        (run_dir / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), "utf-8")


def _save_attempt(run_dir: Path, n: int, record: dict):
    """Every candidate draft, validator result and agent call (prompt, CLI envelope, error) survives the run."""
    d = run_dir / "attempts"
    d.mkdir(exist_ok=True)
    (d / f"attempt_{n}.json").write_text(json.dumps(record, ensure_ascii=False, indent=1, default=str), "utf-8")


def _rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(config.ROOT).as_posix()
    except ValueError:
        return str(path)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


RUN_FILES = ("digest.md", "digest.html", "items.json", "draft.json")


def verify_run(run_dir: Path, log: dict | None = None):
    """One integrity check for approval and for the app export: every file a reader or the app uses must be exactly
    what passed validation. Detects later edits to these files; it is not protection against a process that can
    rewrite log.json as well.

    A run made before the input check compared names with ids can hold a warning under the name of another
    municipality and still match its own hashes (F41). So the names in items.json, which are the headings of the
    digest, are compared with the reference list here as well: such a run is neither approved nor exported."""
    log = log or json.loads((run_dir / "log.json").read_text("utf-8"))
    recorded = {**(log.get("digest_sha256") or {}), **(log.get("data_sha256") or {})}
    for name in RUN_FILES:
        if not (run_dir / name).exists() or recorded.get(name) != _sha256(run_dir / name):
            raise Halted(f"{run_dir.name}/{name} differs from the version that passed validation; "
                         "re-run the pipeline instead of editing")
    items = json.loads((run_dir / "items.json").read_text("utf-8"))
    wrong = wrong_names((it.get("municipality_id"), it.get("municipality_name")) for it in items)
    if wrong:
        raise Halted(f"{run_dir.name}: municipality id and name do not match the reference list ({'; '.join(wrong[:5])}); "
                     "a heading of this digest names the wrong municipality, re-run the pipeline")


def approve(run_dir: Path, allow_flagged: bool = False) -> Path:
    log = json.loads((run_dir / "log.json").read_text("utf-8"))
    if not log.get("ok") or log.get("status") != "pending_approval":
        raise Halted("run is not approvable (failed validation or already handled)")
    if log.get("flags") and not allow_flagged:
        raise Halted(f"run has flagged official text for {sorted(log['flags'])}; read the source, then use --allow-flagged")
    if note := judge_mod.note_for(run_dir):  # advisory only: never gates, never part of the hashes
        print(note)
    verify_run(run_dir, log)
    pub = config.OUT_DIR / "published"
    pub.mkdir(parents=True, exist_ok=True)
    target = pub / f"{run_dir.name}.md"
    text = (run_dir / "digest.md").read_text("utf-8").replace("PENDING HUMAN APPROVAL", "APPROVED BY HUMAN")
    target.write_text(text, "utf-8")
    log["status"] = "approved"
    log["approved_at"] = datetime.now().isoformat(timespec="seconds")
    (run_dir / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), "utf-8")
    return target
