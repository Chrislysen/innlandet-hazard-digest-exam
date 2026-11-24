"""Exhibition kiosk "Break the feed": a visitor picks a fault, and the kiosk runs it live through the last version of
the code that got it wrong and through today's code, then shows what each one wrote.

  python scripts/kiosk.py              # then open http://127.0.0.1:8765 full screen
  http://127.0.0.1:8765/?run=fault-drop-day,fault-truncated   # optional: run these cases on load (&prove=1 too)
  http://127.0.0.1:8765/replay         # storm Hans replay for a second screen (loops; space pauses, arrows step)
  http://127.0.0.1:8765/glass          # "Behind the glass": one stored window stepping through the pipeline
  http://127.0.0.1:8765/stage          # one 16:9 screen for recording: the phone app plus a pipeline rail
  python scripts/kiosk.py --real-feed  # /app/feed/ serves the exported app/feed (read-only) instead of the sandbox feed
  python scripts/kiosk.py --lan        # also reachable from a phone on the same network, read-only (docs/PHONE_CHECK.md)

Start it with the Python you run the tests with: "Prove the repair holds" runs the unit tests with the same
interpreter, and without shapely the map-data tests show as skipped.

Everything runs on this machine with the template backend: no network, no agent, no cost. The faults are the dev and
stress cases of eval/cases.json, built by evaluate.prepare() exactly as in an evaluation run; held-out cases are never
offered. Today's code runs in-process against a sandbox out/ and KILL file, so visitors can trip the kill switch
without touching the real out/ or KILL. Older versions are unpacked from git (git archive, no worktree) into a
temporary folder and run as a user would run them, as in scripts/stress_replay.py.
"""
import argparse
import http.server
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from hazard import app as hazard_app, config, evaluate, fetch, normalize, pipeline, validate  # noqa: E402
from hazard import api as hazard_api  # noqa: E402
import recheck_attempts  # noqa: E402
import stress_replay  # noqa: E402

PAGE = ROOT / "kiosk" / "index.html"
CONTROL = "real-2025-10-03"          # normal real data, no fault
FALLBACK_BEFORE = "v2-compulsory-2"  # shown for faults that no version ever got wrong
KEEP_RUNS = 20                       # sandbox run folders kept
VERSIONS = {name: (commit, what) for commit, name, what in stress_replay.VERSIONS if commit != "HEAD"}
LOCK = threading.RLock()             # config paths are module globals: one run at a time
TMP = Path(tempfile.mkdtemp(prefix="kiosk_"))
SANDBOX = TMP / "sandbox"


def _git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def catalogue() -> dict[str, dict]:
    """Every offered case, with the version shown as 'before the repair': the newest one that got it wrong in the
    stored replay (logs/stress/replay/matrix.json)."""
    rows = {r["id"]: r for r in json.loads((stress_replay.OUT / "matrix.json").read_text("utf-8"))["cases"]}
    cases = json.loads((ROOT / "eval" / "cases.json").read_text("utf-8"))["cases"]
    out = {}
    for c in [c for c in cases if c["id"] == CONTROL] + stress_replay.stress_cases():
        row = rows.get(c["id"])
        failed = [n for n in VERSIONS if row and not row["by_version"][n]["ok"]]
        out[c["id"]] = {"case": c, "before": failed[-1] if failed else FALLBACK_BEFORE, "failed_in": failed}
    return out


CASES = catalogue()


def describe(case: dict) -> list[str]:
    """What the fault changes, in plain words."""
    names = config.expected_municipalities()
    out = []
    for p in case.get("perturb") or []:
        who = f"{names.get(p.get('id'), p.get('id'))}" if p.get("id") else "every municipality"
        k = p["kind"]
        if k == "drop_municipality":
            out.append(f"remove {who} from the {' and '.join(p.get('hazards') or config.HAZARDS)} feed")
        elif k == "drop_day":
            out.append(f"remove every warning dated {p['date']}")
        elif k == "set_level":
            scope = ", ".join(x for x in (p.get("id") and who, p.get("hazard"), p.get("date")) if x)
            out.append(f"set the level of {scope or 'every warning'} to {json.dumps(p['value'])}")
        elif k == "set_text":
            out.append(f"replace {who} {p['hazard']} {p['field']} with: “{p['text']}”")
        elif k == "empty_counties":
            out.append("empty the county list in both feeds")
        elif k == "truncate_file":
            out.append(f"cut {p['hazard']}.json off halfway through")
        elif k == "missing_file":
            out.append(f"{p['hazard']}.json never arrives")
        elif k == "invalid_shape":
            out.append(f"replace {p['hazard']}.json with valid JSON of the wrong shape")
    return out or ["nothing: real archived data, unchanged"]


def unpack(name: str) -> Path:
    commit = VERSIONS[name][0]
    d = TMP / name
    if not d.exists():
        tar = subprocess.run(["git", "archive", "--format=tar", commit], cwd=ROOT, capture_output=True, check=True)
        with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
            t.extractall(d, filter="data")
    return d


@contextmanager
def sandboxed(root: Path = SANDBOX):
    with LOCK:
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, config.RAW_DIR)
        config.OUT_DIR = root / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".failure_streak"
        config.KILL_FILE = root / "KILL"
        config.RAW_DIR = root / "raw"
        try:
            yield
        finally:
            config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, config.RAW_DIR = old


def kill_state() -> dict:
    with sandboxed():
        kill = config.KILL_FILE.exists()
        return {"streak": pipeline._streak(), "max": config.MAX_CONSECUTIVE_FAILURES, "kill": kill,
                "kill_text": config.KILL_FILE.read_text("utf-8").strip() if kill else None}


def _clean(text: str) -> str:
    """Temporary paths are noise on a kiosk screen (they also appear backslash-escaped inside error reprs)."""
    for p in (str(TMP), tempfile.gettempdir()):
        text = text.replace(p.replace("\\", "\\\\"), "<tmp>").replace(p, "<tmp>")
    return text


def run_before(name: str, src: Path, case: dict) -> dict:
    wt = unpack(name)
    r = stress_replay.run_version(VERSIONS[name][0], wt, {"x": src})["x"]
    got = stress_replay.classify(r["digest"], r["rc"])
    leaked = stress_replay.leaked(r["digest"], case)
    want = case["expected"]["outcome"]
    if leaked:
        verdict = "leaked"
    elif got == want:
        verdict = "ok"
    elif r["digest"] is None:
        verdict = "silent"
    else:
        verdict = "false_all_clear" if got == "all_clear" else "looks_normal"
    return {"version": name, "commit": VERSIONS[name][0], "what": VERSIONS[name][1], "rc": r["rc"],
            "stdout": _clean(r["stdout"].replace(str(wt), ".")), "digest": r["digest"], "outcome": got,
            "leaked": leaked, "verdict": verdict}


def input_stage(src: Path) -> int:
    """Which input stage stopped a run: 0 if the files cannot be loaded (fetch), else 1 (normalise + data guard)."""
    try:
        fetch.load_dir(src)
    except Exception:
        return 0
    return 1


def run_today(src: Path, case: dict) -> dict:
    t0 = time.perf_counter()
    with sandboxed():
        seen = set(config.OUT_DIR.glob("run_*"))
        try:
            pipeline.run("template", src)
        except pipeline.Halted as e:
            return {"outcome": "halted", "error": str(e), "stages": [{"state": "skip"}] * 6, "as_expected": False,
                    "ms": round((time.perf_counter() - t0) * 1000)}
        except Exception:
            pass  # the run's own log says what happened
        ms = round((time.perf_counter() - t0) * 1000)
        run_dir = sorted(set(config.OUT_DIR.glob("run_*")) - seen)[-1]
        for old in sorted(config.OUT_DIR.glob("run_*"))[:-KEEP_RUNS]:
            shutil.rmtree(old, ignore_errors=True)
    log = json.loads((run_dir / "log.json").read_text("utf-8"))
    items = json.loads((run_dir / "items.json").read_text("utf-8")) if (run_dir / "items.json").exists() else []
    page = (run_dir / "digest.html").read_text("utf-8") if (run_dir / "digest.html").exists() else None
    outcome, flags = log.get("outcome", "failed"), log.get("flags") or {}
    names = {i["id"]: f"{i['municipality_name']} {i['hazard']}" for i in items}
    files = ", ".join(sorted(p.name for p in src.glob("*.json") if p.name != "source.json")) or "no files"
    if outcome == "unable_to_determine":
        at = input_stage(src)
        stages = ([{"state": "pass", "note": f"{files} loaded"}] * at
                  + [{"state": "caught", "note": _clean(log.get("error", ""))}]
                  + [{"state": "skip"}] * (4 - at)
                  + [{"state": "notice", "note": "shows UNABLE TO DETERMINE, never an all-clear"}])
    elif outcome in ("digest", "all_clear"):
        first = (log.get("attempts") or [{}])[0]
        check = "every listed fact matches the data" if first.get("ok") else "repaired on attempt 2"
        if flags:
            check += "; official text withheld for " + ", ".join(names.get(i, i) for i in flags)
        days = log.get("covered_days") or []
        stages = [{"state": "pass", "note": f"{files} loaded"},
                  {"state": "pass", "note": f"{len(items)} warnings; every municipality assessed for "
                                            f"{len(days)} days ({days[0]} to {days[-1]})" if days else "ok"},
                  {"state": "pass", "note": "template text (the kiosk never calls the AI)"},
                  {"state": "flag" if flags else "pass", "note": check},
                  {"state": "wait", "note": "waits for a person; the kiosk never approves"},
                  {"state": "skip", "note": "nothing reaches the phone before approval"}]
    else:
        stages = [{"state": "pass"}] * 2 + [{"state": "caught", "note": _clean(log.get("error", ""))}] + \
                 [{"state": "skip"}] * 3
    want = case["expected"]
    as_expected = outcome == want["outcome"] and (set(flags) == set(want.get("flags", [])) if outcome == "digest"
                                                  else not want.get("flags"))
    return {"outcome": outcome, "error": _clean(log.get("error") or ""), "flags": {names.get(k, k): v for k, v in
            flags.items()}, "stages": stages, "page": page, "as_expected": as_expected, "ms": ms,
            "run": run_dir.name}


def run(cid: str) -> dict:
    entry = CASES[cid]
    with LOCK, tempfile.TemporaryDirectory(dir=TMP) as tmp:
        src, _ = evaluate.prepare(entry["case"], Path(tmp))
        before = run_before(entry["before"], src, entry["case"])
        today = run_today(src, entry["case"])
    return {"id": cid, "before": before, "today": today, **kill_state()}


def reset() -> dict:
    """The person at the stand plays the operator: delete KILL and clear the failure streak (sandbox only)."""
    with sandboxed():
        config.KILL_FILE.unlink(missing_ok=True)
        config.FAILURE_STREAK_FILE.unlink(missing_ok=True)
    return kill_state()


_TEST = re.compile(r"^(\w+) \([\w.]+\)")
_RESULT = re.compile(r" \.\.\. (ok|skipped|FAIL|ERROR)\b")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")  # Python 3.14 colours unittest output when FORCE_COLOR is set


def prove(emit):
    """Every fault through the evaluation harness (evaluate.run_case), then the full unit-test suite."""
    t0 = time.perf_counter()
    good = 0
    faults = [cid for cid in CASES if cid != CONTROL]
    with LOCK:
        for cid in faults:
            rec = evaluate.run_case(CASES[cid]["case"], "template")
            ok = bool(rec["outcome_ok"] and rec["flags_ok"])
            good += ok
            emit({"type": "case", "id": cid, "expected": rec["expected_outcome"], "got": rec["actual_outcome"],
                  "ok": ok})
    emit({"type": "cases_done", "ok": good, "total": len(faults)})
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1",
           "PYTHON_COLORS": "0"}
    env.pop("FORCE_COLOR", None)
    p = subprocess.Popen([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    ran, summary, pending = None, None, None
    for line in p.stdout:  # -v prints "test_x (module.Class.test_x) ... ok", sometimes over two lines
        line = _ANSI.sub("", line).rstrip()
        m = _TEST.match(line)
        if m:
            pending = m.group(1)
        r = _RESULT.search(line)
        if r and pending:
            status = {"ok": "ok", "skipped": "skipped"}.get(r.group(1), "fail")
            emit({"type": "test", "name": pending, "status": status})
            pending = None
        if line.startswith("Ran "):
            ran = line
        if re.fullmatch(r"(OK|FAILED).*", line):
            summary = line
    p.wait()
    emit({"type": "done", "cases_ok": good, "cases": len(faults), "ran": ran, "summary": summary,
          "tests_ok": p.returncode == 0, "seconds": round(time.perf_counter() - t0, 1)})


# --- Storm Hans replay (/replay): a looping big-screen replay of 6-13 August 2023 -----------------------------------
# Built once from archived data in the repository: the two archived NVE windows run live through today's pipeline
# (template backend, in their own sandbox, so the kiosk's failure streak is untouched), Mjøsa daily means from
# app/data/mjosa.json, municipality outlines from app/data/municipalities.geojson, AI drafts from two stored paid runs
# (read, never re-run), and the drop-last-day fault run live through the version before the repair and today's code.
REPLAY_PAGE = ROOT / "kiosk" / "replay.html"
HANS_WINDOWS = ("2023-08-07", "2023-08-10")  # data/cases/real/<date>: 3 days each, dev split
HANS_DAYS = [f"2023-08-{d:02d}" for d in range(6, 14)]
AI_RUNS = ("20261028_211729_claude_dev", "20261028_222423_claude_dev")
FEATURE = "3403"  # Hamar: the Mjøsa gauge (2.101.0) is at Hamar
HANS_FAULT = "stress-drop-last-day"
_REPLAY: dict = {}


def _map(width: int = 900, tol: float = 1.3) -> dict:
    """Municipality outlines as SVG paths (equirectangular, x scaled by cos(latitude), radial-distance thinning)."""
    feats = json.loads((ROOT / "app" / "data" / "municipalities.geojson").read_text("utf-8"))["features"]
    pts = [p for f in feats for poly in f["geometry"]["coordinates"] for ring in poly for p in ring]
    lats = [p[1] for p in pts]
    k = math.cos(math.radians((min(lats) + max(lats)) / 2))
    x0, x1 = min(p[0] for p in pts) * k, max(p[0] for p in pts) * k
    y1 = max(lats)
    s = width / (x1 - x0)

    def proj(p):
        return (p[0] * k - x0) * s, (y1 - p[1]) * s
    out = {}
    for f in feats:
        d = []
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                keep = [proj(ring[0])]
                for p in map(proj, ring[1:]):
                    if math.dist(p, keep[-1]) >= tol:
                        keep.append(p)
                if len(keep) >= 3:
                    d.append("M" + " ".join(f"{x:.1f},{y:.1f}" for x, y in keep) + "Z")
        cx, cy = proj(f["properties"]["center"])
        out[f["properties"]["id"]] = {"name": f["properties"]["name"], "d": "".join(d), "c": [round(cx), round(cy)]}
    return {"w": width, "h": round((y1 - min(lats)) * s), "m": out}


def _ai_run(run_id: str, window: str) -> dict:
    """What the AI wrote for this window in a stored paid run, and what the checker said (read from the zip)."""
    z = zipfile.ZipFile(ROOT / "eval" / "results" / run_id / "cases.zip")
    base = f"cases/real-{window}/run/"
    log, draft = json.loads(z.read(base + "log.json")), json.loads(z.read(base + "draft.json"))
    attempts = []
    for a in log.get("attempts") or []:
        if a.get("n") == "fallback":
            continue
        f = json.loads(z.read(f"{base}attempts/attempt_{a['n']}.json"))
        probs = f.get("problems") or []
        mine = {e["id"]: e for e in f.get("entries") or [] if e["id"].startswith(FEATURE)}
        hit = next((p for p in probs if p.startswith(FEATURE)), None)
        shown = mine.get(hit.split(".")[0].split(":")[0]) if hit else next(iter(mine.values()), None)
        attempts.append({"n": a["n"], "ok": bool(a.get("ok")), "problems": len(probs),
                         "error": (a.get("error") or "").removesuffix(": None") or None,
                         "example": probs[0] if probs else None, "hamar_problem": hit,
                         "hamar": {"id": shown["id"], "en": shown["text_en"], "nb": shown["text_nb"]} if shown else None})
    used = draft.get("backend")
    final = {e["id"]: e["text_en"] for e in draft["entries"] if e["id"].startswith(FEATURE)}
    return {"run": run_id, "attempts": attempts, "used": "AI draft" if used != "template" else "template fallback",
            "cost": round(log.get("total_cost_usd") or 0, 4), "status": log.get("status"), "final": final}


def _today(src: Path, root: Path) -> tuple[dict, list, dict, float]:
    """Run today's pipeline on src (template backend) in a sandbox of its own; return log, items, draft, ms."""
    shutil.rmtree(root, ignore_errors=True)
    t0 = time.perf_counter()
    with sandboxed(root):
        try:
            pipeline.run("template", src)
        except Exception:
            pass  # the run's own log says what happened
        run_dir = sorted(config.OUT_DIR.glob("run_*"))[-1]
    ms = round((time.perf_counter() - t0) * 1000)
    read = lambda n, d: json.loads((run_dir / n).read_text("utf-8")) if (run_dir / n).exists() else d  # noqa: E731
    return read("log.json", {}), read("items.json", []), read("draft.json", {}), ms


def replay_data() -> dict:
    with LOCK:
        if _REPLAY:
            return _REPLAY
        root = TMP / "replay"
        runs, levels = {}, {}
        for w in HANS_WINDOWS:
            src = ROOT / "data" / "cases" / "real" / w
            log, items, draft, ms = _today(src, root)
            for i in items:
                for d in i["days"]:
                    levels.setdefault(d["date"], {}).setdefault(i["municipality_id"], {})[i["hazard"]] = d["level"]
            texts = {e["id"]: e for e in draft.get("entries") or []}
            hamar = {}
            for i in items:
                if i["municipality_id"] == FEATURE:
                    e = texts.get(i["id"], {})
                    hamar[i["hazard"]] = {"days": i["days"], "title": i["texts"][0] if i["texts"] else "",
                                          "texts": i["texts"], "en": e.get("text_en"), "nb": e.get("text_nb")}
            st = log.get("stats") or {}
            runs[w] = {"source": f"data/cases/real/{w}", "label": log.get("label"), "outcome": log.get("outcome"),
                       "status": log.get("status"), "days": log.get("covered_days") or [], "ms": ms,
                       "warnings_seen": st.get("warnings_seen"), "entries": len(items),
                       "municipalities": len({i["municipality_id"] for i in items}), "hamar": hamar,
                       "ai": [_ai_run(r, w) for r in AI_RUNS]}
        mj = json.loads((ROOT / "app" / "data" / "mjosa.json").read_text("utf-8"))
        days = []
        for day in HANS_DAYS:
            lv = levels.get(day, {})
            counts = {h: {str(n): sum(1 for m in lv.values() if m.get(h) == n) for n in (2, 3, 4)}
                      for h in config.HAZARDS}
            days.append({"date": day, "window": next((w for w in runs if day in runs[w]["days"]), None),
                         "levels": lv, "counts": counts, "mjosa": mj["daily_mean_nn2000"].get(day)})
        # the injected fault: 9 Aug cut out of the 7 Aug feed, run through the version before the repair and today
        entry = CASES[HANS_FAULT]
        with tempfile.TemporaryDirectory(dir=TMP) as tmp:
            src, _ = evaluate.prepare(entry["case"], Path(tmp))
            before = run_before(entry["before"], src, entry["case"])
            flog, *_ = _today(src, root)
        md = before["digest"] or ""
        lines = [ln for ln in md.splitlines() if ln.startswith(("Hamar: flood warning", "Hamar: flood"))]
        fault = {"id": HANS_FAULT, "purpose": entry["case"]["purpose"], "broken": describe(entry["case"]),
                 "failed_in": entry["failed_in"],
                 "before": {"version": before["version"], "commit": before["commit"], "what": before["what"],
                            "outcome": before["outcome"], "verdict": before["verdict"],
                            "hamar": lines[0].split(" (Unofficial")[0] if lines else None},
                 "today": {"outcome": flog.get("outcome"), "status": flog.get("status"),
                           "error": _clean(flog.get("error") or "")}}
        shutil.rmtree(root, ignore_errors=True)
        _REPLAY.update({"days": days, "runs": runs, "fault": fault, "map": _map(), "feature": FEATURE,
                        "mjosa": {"station": mj["station"], "saved": mj["latest"]["nn2000"],
                                  "saved_at": mj["latest"]["time"], "peak": mj["hans_2023_peak"],
                                  "stats": mj["statistical_levels_nn2000"], "around": mj["municipalities"],
                                  "note": mj["note"]},
                        "credits": json.loads((ROOT / "app" / "data" / "sources.json").read_text("utf-8"))
                        ["municipality_outlines"]["credit"],
                        "today": _git("describe", "--always", "--dirty")})
        return _REPLAY


# --- Behind the glass (/glass): one stored window stepping through the pipeline ------------------------------------------
# Read from the cases.zip of the two stored paid runs, never re-run. Only development cases are served: every request
# checks the case's own split, and a case that is not "dev" (or has no case.json) is refused. The one thing computed
# here is today's checker (validate.validate) applied to the stored text, so the page can show it beside the stored
# verdict (F22).
GLASS_PAGE = ROOT / "kiosk" / "glass.html"
STAGE_PAGE = ROOT / "kiosk" / "stage.html"
THEME = ROOT / "kiosk" / "theme.css"  # shared look, written by another file; served empty if missing
RESULTS = ROOT / "eval" / "results"
GLASS_RUNS = AI_RUNS
GLASS_STORIES = [  # default first: attempt 1 rejected for a reason that holds today, attempt 2 passed
    {"id": "window", "title": "One window through the pipeline", "run": AI_RUNS[1], "case": "real-2024-05-28"},
    {"id": "f22", "title": "When the checker was wrong (F22)", "run": AI_RUNS[0], "case": "real-2025-10-03"}]
SHOW_REJECTED, SHOW_ACCEPTED, SHOW_REPAIRED = 5, 3, 3
_PROBLEM_OF = re.compile(r"^([\w-]+)(?:\.text_(?:nb|en))?: ")
_FACTS = re.compile(r"^## (.+?) — (flood|landslide) \(highest level \d\)\n\*\*Facts from source data:\*\* (.+)$", re.M)
_ATTEMPT = re.compile(r"^cases/([\w.-]+)/run/attempts/attempt_(\d+)\.json$")
_GLASS: dict = {}


class GlassError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _glass_zip(run: str) -> zipfile.ZipFile:
    path = RESULTS / run / "cases.zip" if run in GLASS_RUNS else None
    if not path or not path.exists():
        raise GlassError(404, "unknown run")
    return zipfile.ZipFile(path)


def _dev_meta(z: zipfile.ZipFile, cid: str) -> dict:
    """The case.json of a development case; anything else is refused before any other file is opened."""
    if not re.fullmatch(r"[\w.-]+", cid or ""):
        raise GlassError(400, "bad case id")
    try:
        meta = json.loads(z.read(f"cases/{cid}/case.json"))
    except KeyError:
        raise GlassError(404, "unknown case") from None
    if meta.get("split") != "dev":
        raise GlassError(403, "refused: only development cases are served")
    return meta


def _by_entry(problems: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for p in problems:
        m = _PROBLEM_OF.match(p)
        if m:
            out.setdefault(m.group(1), []).append(p)
    return out


def _glass_attempt(a: dict, n: int, items: list, by_id: dict, prev_rejected: list[str]) -> dict:
    entries = [e for e in a.get("entries") or [] if isinstance(e, dict) and "id" in e]
    ents = {e["id"]: e for e in entries}
    stored = _by_entry(a.get("problems") or [])
    now = validate.validate(items, {"entries": entries}) if entries else None
    now_by = _by_entry(now.problems) if now else {}
    order = [e["id"] for e in entries] + [i for i in stored if i not in ents]
    rejected = [i for i in order if i in stored]
    repaired = [i for i in prev_rejected if i in ents and i not in stored]
    pick = rejected[:SHOW_REJECTED]
    pick += repaired[:SHOW_REPAIRED] if prev_rejected else [i for i in order if i not in stored][:SHOW_ACCEPTED]
    rows = []
    for i in sorted(pick, key=lambda i: (i not in stored, order.index(i))):  # rejected entries first
        e, it = ents.get(i), by_id.get(i, {})
        rows.append({"id": i, "municipality": it.get("municipality_name"), "hazard": it.get("hazard"),
                     "nb": e and e.get("text_nb"), "en": e and e.get("text_en"), "problems": stored.get(i, []),
                     "now": now_by.get(i, []) if now else None,
                     "status": "rejected" if i in stored else "repaired" if i in prev_rejected else "accepted"})
    calls = [{"chunk": c.get("chunk"), "entries": len(c.get("ids") or []), "model": (c.get("models_observed") or
             c.get("model_requested") or [None])[0], "cost_usd": c.get("cost_usd"), "latency_s": c.get("latency_s"),
             "exit_code": c.get("exit_code"), "subtype": c.get("subtype"), "is_error": c.get("is_error")}
             for c in a.get("call_log") or []]
    return {"n": n, "ok": a.get("ok"), "error": a.get("error"), "feedback": a.get("feedback"), "granted_usd": a.get("granted_usd"),
            "entries": len(entries), "rejected": len(rejected), "problems": a.get("problems") or [],
            "rows": rows, "shown": len(rows), "calls": calls,
            "cost_usd": round(sum(c["cost_usd"] or 0 for c in calls), 6),
            "latency_s": round(sum(c["latency_s"] or 0 for c in calls), 2),
            "now": None if now is None else {"ok": now.ok, "problems": len(now.problems), "rejected": len(
                [i for i in order if i in now_by])}, "rejected_ids": rejected}


def glass_case(run: str, cid: str) -> dict:
    key = (run, cid)
    if key in _GLASS:
        return _GLASS[key]
    with _glass_zip(run) as z:
        meta = _dev_meta(z, cid)
        base = f"cases/{cid}/"
        names = set(z.namelist())
        rd = lambda n, d=None: json.loads(z.read(base + n)) if base + n in names else d  # noqa: E731
        raw, log, draft, record = rd("run/items.json", []), rd("run/log.json", {}), rd("run/draft.json", {}), rd("record.json", {})
        md = z.read(base + "run/digest.md").decode("utf-8") if base + "run/digest.md" in names else ""
        attempt_files = sorted((int(m.group(2)), m.group(0)) for n in names if (m := _ATTEMPT.match(n)) and m.group(1) == cid)
        stored_attempts = [(n, json.loads(z.read(f))) for n, f in attempt_files]
    items = [recheck_attempts.item_from_dict(d) for d in raw]
    by_id = {d["id"]: d for d in raw}
    facts = {(m.group(1), m.group(2)): m.group(3) for m in _FACTS.finditer(md)}
    attempts, prev = [], []
    for n, a in stored_attempts:
        att = _glass_attempt(a, n, items, by_id, prev)
        prev = att["rejected_ids"]
        attempts.append(att)
    shown = {r["id"] for a in attempts for r in a["rows"]} or {d["id"] for d in raw[:SHOW_ACCEPTED]}
    rows = [{"id": d["id"], "municipality": d["municipality_name"], "hazard": d["hazard"], "max_level": d["max_level"],
             "days": d["days"], "headline": d["texts"][0] if d.get("texts") else None,
             "facts": facts.get((d["municipality_name"], d["hazard"]))} for d in raw if d["id"] in shown]
    final = next((x for x in log.get("attempts") or [] if x.get("ok")), None)
    out = {"run": run, "case": cid, "purpose": meta.get("purpose"),
           "source": {"zip": f"eval/results/{run}/cases.zip", "folder": f"cases/{cid}/run/"},
           "label": log.get("label"), "days": log.get("covered_days") or [],
           "window": {"items": len(raw), "municipalities": len({d["municipality_id"] for d in raw}),
                      "hazards": sorted({d["hazard"] for d in raw}), "shown": len(rows)},
           "items": rows, "attempts": attempts,
           "outcome": ("fallback" if final and final.get("n") == "fallback" else final and final.get("n")),
           "draft_backend": draft.get("backend"), "status": log.get("status"), "run_outcome": log.get("outcome"),
           "published": record.get("published"), "total_cost_usd": log.get("total_cost_usd"),
           "checker": _git("describe", "--always", "--dirty") or "working copy"}
    _GLASS[key] = out
    return out


def glass_index() -> dict:
    runs = []
    for run in GLASS_RUNS:
        cases = []
        try:
            z = _glass_zip(run)
        except GlassError:
            continue
        with z:
            names = set(z.namelist())
            for n in sorted(names):
                m = re.fullmatch(r"cases/([\w.-]+)/case\.json", n)
                if not m or json.loads(z.read(n)).get("split") != "dev":
                    continue
                cid = m.group(1)
                n_att = sum(1 for x in names if (a := _ATTEMPT.match(x)) and a.group(1) == cid)
                if n_att:  # a case the agent never drafted has nothing to step through
                    items = json.loads(z.read(f"cases/{cid}/run/items.json"))
                    log = json.loads(z.read(f"cases/{cid}/run/log.json"))
                    final = next((x for x in log.get("attempts") or [] if x.get("ok")), None)
                    cases.append({"id": cid, "items": len(items), "attempts": n_att,
                                  "outcome": "fallback" if final and final.get("n") == "fallback" else final and final.get("n")})
        runs.append({"run": run, "cases": cases})
    return {"runs": runs, "stories": GLASS_STORIES}


# --- Stage (/stage) and the phone app under /app/ --------------------------------------------------------------------
# The app's feed is built in a sandbox of its own: the eight scenarios run with the template backend and are approved
# there (never in the real out/), then exported to a temporary feed folder that /app/feed/ serves.
#
# With --real-feed (REAL_FEED) nothing is built: /app/feed/ serves hazard_app.FEED_DIR (app/feed/, written by
# `python -m hazard app export`) read-only. The server never approves, exports or writes there.
STAGE_ROOT = TMP / "stage"
_STAGE: list = []
REAL_FEED = False
FEED_COMMANDS = ["python -m hazard app run --backend claude   (or: --backend template)",
                 "python -m hazard approve out/run_...   (once per run, after reading its digest)",
                 "python -m hazard app export"]
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8", ".geojson": "application/geo+json", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json",
        ".png": "image/png", ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8"}


def stage_feed() -> Path:
    with LOCK:
        if _STAGE:
            return _STAGE[0]
        shutil.rmtree(STAGE_ROOT, ignore_errors=True)
        with sandboxed(STAGE_ROOT):
            old = hazard_app.FEED_DIR
            hazard_app.FEED_DIR = STAGE_ROOT / "feed"
            try:
                for _, run_dir, _ in hazard_app.run_scenarios("template"):
                    if run_dir:
                        try:
                            pipeline.approve(run_dir, allow_flagged=True)
                        except pipeline.Halted:
                            pass  # an all-clear or failed run stays as it is
                hazard_app.export()
            finally:
                hazard_app.FEED_DIR = old
        _STAGE.append(STAGE_ROOT / "feed")
        return _STAGE[0]


def feed_root() -> Path:
    """The folder /app/feed/ serves: the repository's exported feed with --real-feed, else the sandbox feed."""
    return hazard_app.FEED_DIR if REAL_FEED else stage_feed()


def feed_info() -> dict:
    """Which feed is in use and when it was generated (for the label on /stage). Reads only."""
    root = feed_root()
    folder = "temporary sandbox" if not REAL_FEED else \
        str(root.relative_to(ROOT)).replace("\\", "/") if root.is_relative_to(ROOT) else str(root)
    out = {"mode": "real" if REAL_FEED else "sandbox", "folder": folder, "available": False, "generation": None,
           "exported": None}
    try:
        cur = json.loads((root / "current.json").read_text("utf-8"))
        if not isinstance(cur, dict) or not isinstance(cur.get("base"), str):
            raise ValueError("current.json has no base")
    except FileNotFoundError:
        out["error"] = f"no exported feed yet: {folder}/current.json does not exist"
    except (OSError, ValueError) as e:
        out["error"] = f"current.json cannot be read: {str(e)[:120]}"
    else:
        out.update(available=True, generation=cur.get("generation"), exported=cur.get("exported"))
    if not out["available"]:
        out["commands"] = FEED_COMMANDS
    return out


def app_file(rel: str) -> Path | None:
    rel = unquote(rel).lstrip("/") or "index.html"
    if rel == "feed" or rel.startswith("feed/"):
        base, rel = feed_root(), rel[5:]
    else:
        base = hazard_app.APP_DIR
    p = (base / rel).resolve()
    return p if p.is_relative_to(base.resolve()) and p.is_file() else None


def state() -> dict:
    faults = []
    for cid, e in CASES.items():
        c = e["case"]
        src = ROOT / c["input"] / "label.txt"
        faults.append({"id": cid, "control": cid == CONTROL, "family": c["family"], "purpose": c["purpose"],
                       "expected": c["expected"]["outcome"], "withhold": bool(c["expected"].get("flags")),
                       "broken": describe(c), "failed_in": e["failed_in"],
                       "before": {"version": e["before"], "commit": VERSIONS[e["before"]][0],
                                  "what": VERSIONS[e["before"]][1]},
                       "based_on": src.read_text("utf-8").strip() if src.exists() else c["input"]})
    return {"faults": faults, "today": _git("describe", "--always", "--dirty"), **kill_state(),
            "versions": [{"name": n, "commit": c, "what": w} for n, (c, w) in VERSIONS.items()]}


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, body: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", code)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/state":
            self._json(state())
        elif path in ("/replay", "/replay.html"):
            self._send(REPLAY_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/replay":
            self._json(replay_data())
        elif path in ("/glass", "/glass.html"):
            self._send(GLASS_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path in ("/stage", "/stage.html"):
            self._send(STAGE_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/feed":
            self._json(feed_info())
        elif path == "/theme.css":
            self._send(THEME.read_bytes() if THEME.exists() else b"", "text/css; charset=utf-8")
        elif path == "/api/glass":
            self._json(glass_index())
        elif path == "/api/glass/case":
            q = parse_qs(urlsplit(self.path).query)
            try:
                self._json(glass_case((q.get("run") or [""])[0], (q.get("id") or [""])[0]))
            except GlassError as e:
                self._json({"error": str(e)}, e.code)
        elif path.startswith("/app/api/"):  # the read-only lookups in api.py; reachable from the local network like the rest of /app/
            answer = hazard_api.handle(path[len("/app/api/"):], urlsplit(self.path).query)
            if answer is None:
                self._json({"ok": False, "error": "not_found"}, 404)
            else:
                self._json(answer[1], answer[0])
        elif path == "/app":
            self.send_response(302)
            self.send_header("Location", "/app/")
            self.end_headers()
        elif path.startswith("/app/"):
            f = app_file(path[5:])
            if f:
                self._send(f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))
            else:
                self._json({"error": "not found"}, 404)
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        # Running a fault, resetting the sandbox and the proof run are for the person at this computer. With --lan the site is
        # reachable from other devices on the network; they can read every page, and nothing else.
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return self._json({"error": "read-only from other devices"}, 403)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/run":
            if body.get("id") not in CASES:
                return self._json({"error": "unknown case"}, 400)
            self._json(run(body["id"]))
        elif self.path == "/api/reset":
            self._json(reset())
        elif self.path == "/api/prove":  # newline-delimited JSON, streamed as results arrive
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

            def emit(obj):
                self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
                self.wfile.flush()
            prove(emit)
        else:
            self._json({"error": "not found"}, 404)

    def log_message(self, fmt, *args):
        pass


def lan_address() -> str:
    """This computer's address on the local network (no packet is sent: a UDP socket is only pointed outwards)."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # an address reserved for documentation; nothing is transmitted
        return s.getsockname()[0]
    except OSError:
        return "this-computer"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--real-feed", action="store_true",
                    help="serve the exported app/feed/ on /app/feed/ (read-only) instead of the sandbox demo feed")
    ap.add_argument("--lan", action="store_true",
                    help="also answer other devices on this network (to open the app on a phone); they get read-only access")
    args = ap.parse_args()
    global REAL_FEED
    REAL_FEED = args.real_feed
    for name in sorted({e["before"] for e in CASES.values()}):
        print(f"unpacking {name} ({VERSIONS[name][0]}) from git ...")
        unpack(name)
    threading.Thread(target=replay_data, daemon=True).start()  # build the storm Hans replay in the background
    if REAL_FEED:  # nothing is built, approved or written: the stage reads what `app export` left in app/feed/
        info = feed_info()
        print(f"real feed: {hazard_app.FEED_DIR} (read-only); "
              + (f"exported {info['exported']}" if info["available"] else "no current.json yet, /stage shows the commands"))
    else:
        threading.Thread(target=stage_feed, daemon=True).start()  # the demo feed for the phone app on /stage
    try:
        with http.server.ThreadingHTTPServer(("0.0.0.0" if args.lan else "127.0.0.1", args.port), Handler) as httpd:
            print(f"kiosk on http://127.0.0.1:{args.port}  (sandbox {SANDBOX}; Ctrl+C to stop)")
            if args.lan:
                print(f"on a phone on the same network: http://{lan_address()}:{args.port}/app/  (read-only from there; "
                      "docs/PHONE_CHECK.md has the list of things to try)")
            print(f"storm Hans replay on http://127.0.0.1:{args.port}/replay")
            print(f"behind the glass on http://127.0.0.1:{args.port}/glass, stage on http://127.0.0.1:{args.port}/stage")
            httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
