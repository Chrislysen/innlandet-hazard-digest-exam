"""Stress test 4: can the advisory meaning judge flag meaning-level faults, and how often does it flag correct text?

  python scripts/judge_benchmark.py --plan                          # no model call: sample, batches, cost upper bound; writes ST4/sample.json
  python scripts/judge_benchmark.py --pilot N --max-total-usd X     # PAID: only the first N batches
  python scripts/judge_benchmark.py --run --max-total-usd X         # PAID: all batches; resume-safe; hard stop before a call that could pass X
  python scripts/judge_benchmark.py --report                        # no model call: logs/stress/ST4_meaning_judge.md from the stored batches

  --variant v1|v2 (default v1 = the committed first run, unchanged): v2 is the second judge prompt (context/judge_prompt_v2.md, one added
  rule, see the amendment at the end of ST4_protocol.md). It judges the SAME sample and batches, stores to ST4/v2/batches/ and reports to
  logs/stress/ST4_meaning_judge_v2.md, with the v1 -> v2 comparison. v2 --plan makes no call and does not touch sample.json.

The sample comes from the SAME material as the mutation benchmark (scripts/mutate_checker.py): development cases of the two
stored complete evaluations, base texts = real AI summaries that the pre-repair checker accepts, mutated texts with the same
ids and the same code as ST3. Held-out cases are never read (mutate_checker.read_case refuses anything not marked dev).
The model sees only the item's NVE text and the summary, under opaque ids, in shuffled batches; family and label stay in
ST4/sample.json under "label". Protocol: logs/stress/ST4_protocol.md (written before the first paid call).
"""
import argparse
import hashlib
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import mutate_checker as mc  # noqa: E402
from hazard import config, judge, validate  # noqa: E402
from hazard.normalize import Item  # noqa: E402

SEED = 20261124
OUT = ROOT / "logs" / "stress" / "ST4"
SAMPLE = OUT / "sample.json"
V1_BATCHES, V2_BATCHES = OUT / "batches", OUT / "v2" / "batches"
MD_V1, MD_V2 = ROOT / "logs" / "stress" / "ST4_meaning_judge.md", ROOT / "logs" / "stress" / "ST4_meaning_judge_v2.md"
PROMPT_V1, PROMPT_V2 = judge.PROMPT_V1, ROOT / "context" / "judge_prompt_v2.md"
PLAN_V2 = OUT / "v2" / "plan.json"
VARIANT, PROMPT, BATCHES, MD = "v1", PROMPT_V1, V1_BATCHES, MD_V1   # the active variant; set_variant() switches them
PROTOCOL = ROOT / "logs" / "stress" / "ST4_protocol.md"
MEANING = ("N1", "N2", "N3", "N4")   # meaning-level families: 30 texts each (15 nb, 15 en)
LEXICAL = ("X09", "X10")             # open-ended wording the repaired rules still miss in fresh forms: 20 each (10 nb, 10 en)
N_CONTROLS, N_REPEAT_MUT, N_REPEAT_CTL, BATCH = 100, 20, 20, judge.DEFAULT_BATCH
LANGS = mc.LANGS


def hk(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in (SEED,) + parts).encode()).hexdigest()


def sha_file(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def set_variant(v: str):
    global VARIANT, PROMPT, BATCHES, MD
    VARIANT, PROMPT, BATCHES, MD = (v, PROMPT_V1, V1_BATCHES, MD_V1) if v == "v1" else (v, PROMPT_V2, V2_BATCHES, MD_V2)


AMEND = b"\n## Changes after the first paid call\n"


def protocol_v1_sha() -> str | None:
    """SHA-256 of the protocol as it stood for the v1 run: the file with its last section ("Changes after the first paid call")
    put back to "(none)". Amendments are written only in that section, so the v1 sample, batches and report keep their recorded hash."""
    if not PROTOCOL.exists():
        return None
    b = PROTOCOL.read_bytes()
    return hashlib.sha256(b.split(AMEND, 1)[0] + AMEND + b"(none)\n").hexdigest() if AMEND in b else hashlib.sha256(b).hexdigest()


def planned_shas(sample: dict) -> tuple:
    """(protocol sha, prompt sha) that the batches of the active variant were planned with."""
    if VARIANT == "v1":
        return sample["meta"]["protocol_sha256"], sample["meta"]["judge_prompt_sha256"]
    p = json.loads(PLAN_V2.read_text("utf-8"))
    return p["protocol_sha256"], p["judge_prompt_sha256"]


def current_shas() -> tuple:
    return (protocol_v1_sha() if VARIANT == "v1" else sha_file(PROTOCOL)), judge.sha256(judge.load_prompt(PROMPT))


def rel(p: Path) -> str:
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def fam_name(fid: str) -> str:
    return (mc.FAMILIES.get(fid) or mc.FRESH[fid])["name"]


# ---------- sample ----------
def pick(pool: list[dict], k: int, used: set) -> list[dict]:
    """k records, round-robin over surface forms (hash order inside a form), never reusing a base text already in `used`."""
    byform = defaultdict(list)
    for r in sorted(pool, key=lambda r: hk("pick", r["id"])):
        byform[r["form"]].append(r)
    out = []
    while len(out) < k and any(byform.values()):
        for f in sorted(byform):
            while byform[f] and (byform[f][0]["lang"], byform[f][0]["base"]) in used:
                byform[f].pop(0)
            if byform[f] and len(out) < k:
                r = byform[f].pop(0)
                used.add((r["lang"], r["base"]))
                out.append(r)
    return out


def split_repeat(units: list[dict]) -> set:
    """uids judged a second time: N_REPEAT_MUT mutated (spread over the families, languages alternating) + N_REPEAT_CTL controls (half per language)."""
    chosen = set()
    fams = MEANING + LEXICAL
    quota = [N_REPEAT_MUT // len(fams) + (i < N_REPEAT_MUT % len(fams)) for i in range(len(fams))]
    for fid, q in zip(fams, quota):
        by = {l: sorted((u for u in units if u["label"]["family"] == fid and u["sent"]["lang"] == l), key=lambda u: hk("rep", u["uid"])) for l in LANGS}
        for n in range(q):
            l = LANGS[(n + fams.index(fid)) % 2]
            chosen.add(by[l].pop(0)["uid"] if by[l] else by[LANGS[1 - LANGS.index(l)]].pop(0)["uid"])
    for l in LANGS:
        ctl = sorted((u for u in units if u["label"]["family"] == "control" and u["sent"]["lang"] == l), key=lambda u: hk("rep", u["uid"]))
        chosen |= {u["uid"] for u in ctl[:N_REPEAT_CTL // 2]}
    return chosen


def build_sample(bases: dict, recs: dict, meta: dict) -> dict:
    """Deterministic: bases (per language) and mutated records (family -> list, accepted-by-the-checker ones only) in, sample out."""
    used: set = set()
    muts = []
    for fid in MEANING + LEXICAL:
        per = 15 if fid in MEANING else 10
        for l in LANGS:
            got = pick([r for r in recs.get(fid, []) if r["lang"] == l and not r["caught"]], per, used)
            if len(got) < per:
                meta.setdefault("shortfalls", {})[f"{fid}/{l}"] = len(got)
            muts += got
    mut_items = {(r["run"], r["case"], r["item"]) for r in muts}
    ctls = []
    for l in LANGS:
        pool = sorted((b for b in bases[l] if (l, b.text) not in used), key=lambda b: hk("ctl", l, b.bid))
        same = [b for b in pool if (b.run, b.case, b.item.id) in mut_items]
        rest = [b for b in pool if (b.run, b.case, b.item.id) not in mut_items]
        got, seen = [], set()
        for b in same + rest:  # same items as the mutated texts first, one control per (case, item)
            if len(got) < N_CONTROLS // 2 and (b.run, b.case, b.item.id) not in seen:
                got.append(b)
                seen.add((b.run, b.case, b.item.id))
        got += [b for b in same + rest if b not in got][:N_CONTROLS // 2 - len(got)]
        ctls += got
    sources, refs, units = {}, {}, []

    def unit(role, family, form, edit, note, lang, b, text, extra):
        src = tuple(judge.source_texts(b.item))
        if src not in refs:
            refs[src] = f"S{len(refs) + 1}"
            sources[refs[src]] = list(src)
        ok = mc.check(b.item, validate, **{"text_" + lang: text})
        units.append({"uid": f"u{len(units) + 1:03d}",
                      "sent": {"lang": lang, "text": text, "municipality": b.item.municipality_name, "hazard": b.item.hazard,
                               "item": b.item.id, "municipality_id": b.item.municipality_id, "max_level": b.item.max_level, "source_ref": refs[src]},
                      "label": {"role": role, "family": family, "form": form, "edit": edit, "note": note, "run": b.run, "case": b.case,
                                "attempt": b.attempt, "base": b.text, "rule_flag": not ok.ok, "rule_problems": ok.problems, **extra}})

    by_bid = {(l, b.bid): b for l in LANGS for b in bases[l]}
    for r in muts:
        b = by_bid[(r["lang"], int(r["id"].rsplit("-", 1)[1]))]
        unit("mutated", r["family"], r["form"], r["edit"], r["note"], r["lang"], b, r["mutated"], {})
    for b in ctls:
        unit("control", "control", None, None, None, b.lang, b, b.text, {})
    rep = split_repeat(units)
    for u in units:
        u["label"]["repeat"] = u["uid"] in rep
    order = sorted((u["uid"] for u in units), key=lambda x: hk("batch", x))
    rorder = sorted(rep, key=lambda x: hk("rbatch", x))
    batches = [{"id": f"b{n + 1:02d}", "phase": "main", "uids": order[k:k + BATCH]} for n, k in enumerate(range(0, len(order), BATCH))]
    batches += [{"id": f"r{n + 1:02d}", "phase": "repeat", "uids": rorder[k:k + BATCH]} for n, k in enumerate(range(0, len(rorder), BATCH))]
    return {"meta": meta, "sources": sources, "units": units, "batches": batches}


def make_units(sample: dict, uids: list[str]) -> list[judge.Unit]:
    by = {u["uid"]: u for u in sample["units"]}
    out = []
    for uid in uids:
        s = by[uid]["sent"]
        item = Item(s["item"], s["municipality_id"], s["municipality"], s["hazard"], s["max_level"], [], list(sample["sources"][s["source_ref"]]))
        out.append(judge.Unit(uid, item, s["text"], s["lang"]))
    return out


def collect_material():
    old = mc.load_checker_at(mc.BEFORE_COMMIT)
    bases, st, rej, per_run = mc.collect(mc.RESULTS, mc.RUNS, selector=old)
    recs = {}
    for fams, fids in ((mc.FAMILIES, MEANING), (mc.FRESH, LEXICAL)):
        got, _ = mc.evaluate(bases, fids=fids, families=fams, checker=validate)
        for r in got:
            recs.setdefault(r["family"], []).append(r)
    return bases, recs, st, per_run


def make_sample() -> dict:
    bases, recs, st, per_run = collect_material()
    meta = {"seed": SEED, "batch_size": BATCH, "grant_usd": judge.GRANT_USD, "runs": list(mc.RUNS), "dev_only": True,
            "dev_cases": {k: v["dev_cases"] for k, v in per_run.items()}, "base_texts": {l: len(bases[l]) for l in LANGS},
            "mutated_available_accepted": {f: sum(not r["caught"] for r in v) for f, v in sorted(recs.items())},
            "families": {f: fam_name(f) for f in MEANING + LEXICAL}, "protocol_sha256": protocol_v1_sha(),
            "judge_prompt_sha256": judge.sha256(judge.load_prompt(PROMPT_V1))}
    return build_sample(bases, recs, meta)


def counts(sample: dict) -> Counter:
    c = Counter()
    for u in sample["units"]:
        c[(u["label"]["family"], u["sent"]["lang"])] += 1
    return c


def prompt_of(sample: dict, b: dict) -> str:
    return judge.build_prompt(make_units(sample, b["uids"]))[0]


def plan_v2(sample: dict) -> int:
    """No model call. The v2 plan IS the v1 sample: regenerated, it must equal the stored sample.json, which is not rewritten."""
    stored_sample = json.loads(SAMPLE.read_text("utf-8"))
    if stored_sample != sample:
        print("REFUSED: the regenerated sample differs from the stored sample.json; v2 must judge exactly the v1 sample.", file=sys.stderr)
        return 2
    n = len(sample["batches"])
    doc = {"variant": "v2", "protocol_sha256": sha_file(PROTOCOL), "v1_protocol_sha256": stored_sample["meta"]["protocol_sha256"],
           "judge_prompt_sha256": judge.sha256(judge.load_prompt(PROMPT_V2)), "v1_judge_prompt_sha256": stored_sample["meta"]["judge_prompt_sha256"],
           "sample_json_sha256": sha_file(SAMPLE), "sample_identical_to_v1": True, "batches": n, "grant_usd": judge.GRANT_USD,
           "upper_bound_usd": round(n * judge.GRANT_USD, 4)}
    if PLAN_V2.exists() and list(V2_BATCHES.glob("*.json")) and json.loads(PLAN_V2.read_text("utf-8")) != doc:
        print("REFUSED: v2 batches exist and the plan would differ (protocol or prompt edited after the first v2 call).", file=sys.stderr)
        return 2
    PLAN_V2.parent.mkdir(parents=True, exist_ok=True)
    PLAN_V2.write_text(json.dumps(doc, indent=1), "utf-8", newline="\n")
    c = counts(sample)
    print(f"v2 plan: the v1 sample, unchanged ({len(sample['units'])} texts, {n} batches: {sum(b['phase'] == 'main' for b in sample['batches'])} main + "
          f"{sum(b['phase'] == 'repeat' for b in sample['batches'])} repeat); sample.json identical to the stored one (not rewritten)")
    for f in MEANING + LEXICAL + ("control",):
        print(f"  {f:8} nb {c[(f, 'nb')]:3}  en {c[(f, 'en')]:3}")
    print(f"protocol sha {doc['protocol_sha256']} (v1: {doc['v1_protocol_sha256']}); prompt v2 sha {doc['judge_prompt_sha256']} (v1: {doc['v1_judge_prompt_sha256']})")
    print(f"upper bound on cost from the per-call grant: {n} x ${judge.GRANT_USD} = ${doc['upper_bound_usd']} (v1 measured: see ST4_meaning_judge.md; the run stops before any "
          "call that could pass --max-total-usd)")
    print(f"wrote {rel(PLAN_V2)}")
    return 0


def plan(args) -> int:
    sample = make_sample()
    if VARIANT == "v2":
        return plan_v2(sample)
    if SAMPLE.exists() and list(BATCHES.glob("*.json")) and json.loads(SAMPLE.read_text("utf-8")) != sample:
        print("REFUSED: stored batches exist and the plan would differ (protocol or prompt edited, or code changed). Remove ST4/batches "
              "deliberately and record why in the protocol, then plan again.", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_text(json.dumps(sample, ensure_ascii=False, indent=1), "utf-8", newline="\n")
    c = counts(sample)
    print(f"base texts nb={sample['meta']['base_texts']['nb']} en={sample['meta']['base_texts']['en']}; units {len(sample['units'])}; "
          f"repeat set {sum(u['label']['repeat'] for u in sample['units'])}; shortfalls {sample['meta'].get('shortfalls', 'none')}")
    for f in MEANING + LEXICAL + ("control",):
        print(f"  {f:8} {fam_name(f) if f != 'control' else 'unmutated base texts':58} nb {c[(f, 'nb')]:3}  en {c[(f, 'en')]:3}")
    chars = [len(prompt_of(sample, b)) for b in sample["batches"]]
    n = len(sample["batches"])
    print(f"batches: {sum(b['phase'] == 'main' for b in sample['batches'])} main + {sum(b['phase'] == 'repeat' for b in sample['batches'])} repeat = {n}; "
          f"{BATCH} pairs each; user prompt {min(chars)}-{max(chars)} characters (mean {round(statistics.mean(chars))}), system prompt {len(judge.load_prompt(PROMPT))} characters")
    print(f"upper bound on cost from the per-call grant: {n} x ${judge.GRANT_USD} = ${round(n * judge.GRANT_USD, 4)} (the real cost is the measured one; "
          "the run stops before any call that could pass --max-total-usd)")
    print(f"wrote {rel(SAMPLE)}")
    return 0


# ---------- paid part ----------
def stored(bid: str, bdir: Path | None = None):
    f = (bdir or BATCHES) / f"{bid}.json"
    return json.loads(f.read_text("utf-8")) if f.exists() else None


def spent_so_far() -> tuple[float, float]:
    m = a = 0.0
    for f in sorted(BATCHES.glob("*.json")):
        d = json.loads(f.read_text("utf-8"))
        for c in d.get("earlier_calls", []) + [d]:
            if c.get("cost_usd") is None:
                a += c["granted_usd"]
            else:
                m += c["cost_usd"]
    return m, a


def run(args) -> int:
    if args.max_total_usd is None:
        print("--max-total-usd is required for a paid run", file=sys.stderr)
        return 2
    if not config.env_value("HAZARD_CLAUDE_MODEL"):
        print("HAZARD_CLAUDE_MODEL is not set; the approved budget is for a cheap model (haiku). Refusing.", file=sys.stderr)
        return 2
    if not PROTOCOL.exists() or not SAMPLE.exists():
        print("write logs/stress/ST4_protocol.md and run --plan first", file=sys.stderr)
        return 2
    sample = json.loads(SAMPLE.read_text("utf-8"))
    if VARIANT == "v2" and not PLAN_V2.exists():
        print("run `--plan --variant v2` first", file=sys.stderr)
        return 2
    if planned_shas(sample) != current_shas():
        print("REFUSED: the protocol or the judge prompt differs from the one the sample was planned with. Run --plan again "
              "(it refuses once batches exist); a change after the first paid call must be recorded in the protocol.", file=sys.stderr)
        return 2
    BATCHES.mkdir(parents=True, exist_ok=True)
    todo = sample["batches"] if args.pilot is None else sample["batches"][:args.pilot]
    grant = sample["meta"]["grant_usd"]
    for b in todo:
        old = stored(b["id"])
        earlier = []
        if old:
            if old["uids"] != b["uids"]:
                print(f"REFUSED: stored {b['id']} has other pairs than the plan", file=sys.stderr)
                return 2
            if old["status"] == "done" or not args.retry_failed:
                continue
            earlier = old.get("earlier_calls", []) + [{k: old[k] for k in ("cost_usd", "granted_usd", "error")}]
        m, a = spent_so_far()
        if not judge.affordable(m + a, grant, args.max_total_usd):
            print(f"STOP before {b['id']}: spent ${round(m + a, 4)} (measured ${round(m, 4)} + assumed ${round(a, 4)}) + next grant ${grant} would pass ${args.max_total_usd}")
            break
        got, rec = judge.judge_batch(make_units(sample, b["uids"]), grant, args.timeout, PROMPT)
        doc = {"batch": b["id"], "phase": b["phase"], "uids": b["uids"], "status": "failed" if rec.get("failed") else "done",
               "id_map": rec["id_map"], "verdicts": got, "protocol_sha256": planned_shas(sample)[0], "prompt_sha256": rec["prompt_sha256"],
               "system_sha256": rec["system_sha256"], "model_requested": rec["model_requested"], "models_observed": rec.get("models_observed"),
               "granted_usd": rec["granted_usd"], "cost_usd": rec["cost_usd"], "latency_s": rec.get("latency_s"), "error": rec.get("error"),
               "earlier_calls": earlier, "call": rec}
        (BATCHES / f"{b['id']}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8", newline="\n")
        flagged = sum(v["verdict"] == "flag" for v in got.values())
        errs = sum(v["verdict"] == "judge_error" for v in got.values())
        print(f"{b['id']} {doc['status']}: {len(got)} pairs, {flagged} flagged, {errs} judge errors, cost {rec['cost_usd']} (grant {grant}), "
              f"{rec.get('latency_s')} s, model {rec.get('models_observed')}")
    m, a = spent_so_far()
    print(f"total so far: measured ${round(m, 6)}, assumed ${round(a, 4)}")
    return 0


# ---------- report ----------
def norm(s: str) -> str:
    return re.sub(r"[\W_]+", " ", s.lower()).strip()


def located(label: dict, flags: list[dict]):
    """True when a flagged sentence contains the injected phrase (or is the injected sentence); None where nothing was injected (N3)."""
    if label["family"] == "N3":
        return None
    target = norm(label["edit"].split(" -> ")[-1] if label["family"] in ("N1", "N2") else label["edit"])
    for f in flags:
        s = norm(f["sentence"])
        if s and target and (target in s or (len(s) >= 15 and s in target)):
            return True
    return False


def load_results(sample: dict, bdir: Path | None = None):
    """({uid: entry}, {uid: entry} repeat, {uid: batch doc}, {uid: batch doc} repeat, [batch docs]) from the stored batch files."""
    main, rep, bmain, brep, docs = {}, {}, {}, {}, []
    for b in sample["batches"]:
        d = stored(b["id"], bdir)
        if not d:
            continue
        docs.append(d)
        for uid, v in d["verdicts"].items():
            (main if d["phase"] == "main" else rep)[uid] = v
            (bmain if d["phase"] == "main" else brep)[uid] = d
    return main, rep, bmain, brep, docs


def pct(a, b):
    return f"{a} / {b}" + (f" ({100 * a / b:.0f}%)" if b else "")


def cell(s):
    return mc.md_cell(str(s))


def build_report(sample: dict, protocol_sha: str | None, plan_shas: tuple | None = None, variant: str = "v1") -> str:
    units = {u["uid"]: u for u in sample["units"]}
    main, rep, bmain, brep, docs = load_results(sample)
    L_ = lambda u: u["sent"]["lang"]  # noqa: E731
    fam = lambda u: u["label"]["family"]  # noqa: E731
    judged = {uid: v for uid, v in main.items() if v["verdict"] in judge.VERDICTS}
    planned = Counter(fam(u) for u in units.values())
    nb_main = sum(b["phase"] == "main" for b in sample["batches"])
    done_main = sum(d["phase"] == "main" for d in docs)
    done_rep = sum(d["phase"] == "repeat" for d in docs)
    n_rep = sum(b["phase"] == "repeat" for b in sample["batches"])
    complete = done_main == nb_main and done_rep == n_rep
    meta = sample["meta"]
    v2 = variant == "v2"
    plan_protocol, plan_prompt = plan_shas or (meta["protocol_sha256"], meta["judge_prompt_sha256"])

    def stat(pred):
        t = [uid for uid, u in units.items() if pred(u)]
        j = [uid for uid in t if uid in judged]
        fl = [uid for uid in j if judged[uid]["verdict"] == "flag"]
        er = [uid for uid in t if uid in main and main[uid]["verdict"] == "judge_error"]
        return len(t), len(j), len(fl), len(er), t, j, fl

    def jf(pred):
        t, j, fl, er, *_ = stat(pred)
        return f"{fl} / {j}" + (f" ({100 * fl / j:.0f}%)" if j else "")

    rule = lambda pred: sum(u["label"]["rule_flag"] for u in units.values() if pred(u))  # noqa: E731
    protocol_ok = {d["protocol_sha256"] for d in docs} <= {plan_protocol}
    prompt_ok = {d["system_sha256"] for d in docs} <= {plan_prompt}
    models = sorted({m for d in docs for m in (d.get("models_observed") or [])})
    L = ["# Stress test 4: the advisory meaning judge", "",
         "Written by `python scripts/judge_benchmark.py --report` from the stored batches in `logs/stress/ST4/batches/`; every number below is computed from them "
         "(rerun the command to reproduce this file). Protocol: [`ST4_protocol.md`](ST4_protocol.md), written before the first paid call.", ""]
    if v2:
        L = ["# Stress test 4, second prompt (v2): the advisory meaning judge", "",
             "Written by `python scripts/judge_benchmark.py --report --variant v2` from the stored batches in `logs/stress/ST4/v2/batches/` (and, for the comparison, the v1 batches in "
             "`logs/stress/ST4/batches/`); every number below is computed from them (rerun the command to reproduce this file). Protocol: [`ST4_protocol.md`](ST4_protocol.md), "
             "with the amendment dated at its end. The first run (v1) is [`ST4_meaning_judge.md`](ST4_meaning_judge.md) and is unchanged. "
             "**v2 was written after seeing v1's control flags, so its control result is not an independent estimate**: the injected-fault sample and the controls are the same texts.", ""]
    if not complete:
        L += [f"> **INCOMPLETE: {done_main} of {nb_main} main batches and {done_rep} of {n_rep} repeat batches are stored.** Rates below cover the texts judged so far and are not results of the full sample.", ""]
    pl = ([f"- Protocol SHA-256 (file now, with the amendment): `{protocol_sha}`; recorded at the v2 plan: `{plan_protocol}`; the v1 run was made under `{meta['protocol_sha256']}` "
           f"(the file before the amendment); stored v2 batches all made under the v2 plan's protocol: **{'yes' if protocol_ok else 'NO, see batch files'}**.",
           f"- Judge prompt v2 `context/judge_prompt_v2.md` SHA-256 at the v2 plan: `{plan_prompt}` (v1 prompt: `{meta['judge_prompt_sha256']}`); every stored batch used v2: **{'yes' if prompt_ok else 'NO, see batch files'}**."]
          if v2 else
          [f"- Protocol SHA-256 (file now): `{protocol_sha}`; recorded when the sample was planned: `{meta['protocol_sha256']}`; stored batches all made under the planned protocol: **{'yes' if protocol_ok else 'NO, see batch files'}**.",
           f"- Judge prompt `context/judge_prompt.md` SHA-256 at planning: `{meta['judge_prompt_sha256']}`; every stored batch used it: **{'yes' if prompt_ok else 'NO, see batch files'}**."])
    L += pl + [
          f"- Model observed in the CLI answers: {', '.join(models) or '(none stored yet)'}; requested: {sorted({' '.join(d['model_requested'] or []) for d in docs}) or '-'}.",
          f"- Material: development cases only ({meta['dev_cases']}), the base texts and mutations of ST3 (`scripts/mutate_checker.py`): {meta['base_texts']['nb']} nb and {meta['base_texts']['en']} en base texts; seed {meta['seed']}.",
          f"- Sample: {len(units)} texts ({sum(u['label']['role'] == 'mutated' for u in units.values())} mutated, {planned['control']} unmutated controls); "
          f"{sum(u['label']['repeat'] for u in units.values())} of them judged a second time in separate calls. Batches of {meta['batch_size']} pairs, shuffled; the model sees an opaque id per pair, "
          "NVE's text, the municipality, the hazard and the summary, never the family or whether it was changed.", ""]
    # --- main table
    L += ["## Results per family", "",
          "Judge: flagged / judged (a judge error is not a judgement and is counted separately). Rule checker: texts the current `validate.py` rejects, on the same texts. "
          "\"Located\": a flagged sentence contains the injected phrase (substring test by the script; not applicable to N3, where a sentence was deleted).", "",
          "| Family | nb judge | en judge | All judge | Rule checker (all) | Located (of flagged) | Judge errors | Not yet judged |", "|---|---|---|---|---|---|---|---|"]
    for f in MEANING + LEXICAL:
        t, j, fl, er, tt, jj, ff = stat(lambda u, f=f: fam(u) == f)
        loc = [located(units[x]["label"], judged[x]["flags"]) for x in ff]
        locs = "n/a" if f == "N3" else f"{sum(bool(v) for v in loc)} / {len(loc)}"
        L.append(f"| {f} {fam_name(f)} | {jf(lambda u, f=f: fam(u) == f and L_(u) == 'nb')} | {jf(lambda u, f=f: fam(u) == f and L_(u) == 'en')} | "
                 f"{jf(lambda u, f=f: fam(u) == f)} | {rule(lambda u, f=f: fam(u) == f)} / {t} | {locs} | {er} | {t - sum(x in main for x in tt)} |")
    t, j, fl, er, *_ = stat(lambda u: fam(u) == "control")
    L.append(f"| Controls (unmutated base texts) | {jf(lambda u: fam(u) == 'control' and L_(u) == 'nb')} | {jf(lambda u: fam(u) == 'control' and L_(u) == 'en')} | "
             f"{jf(lambda u: fam(u) == 'control')} | {rule(lambda u: fam(u) == 'control')} / {t} | n/a | {er} | {t - len([x for x in units if fam(units[x]) == 'control' and x in main])} |")
    L += ["", "Rows N1 to N4 and X09 to X10 count flagged texts (higher is better); the controls row counts false flags (lower is better).", ""]
    # --- threshold
    L += ["## Proposed usefulness criterion (the students' proposal, see protocol)", ""]
    per_fam = {f: stat(lambda u, f=f: fam(u) == f) for f in MEANING}
    ctl_fl = stat(lambda u: fam(u) == "control")
    rows = [f"- {f} {fam_name(f)}: {v[2]} of {v[0]} flagged ({v[1]} judged): {'at least half' if v[0] and v[2] * 2 >= v[0] else 'less than half'}" for f, v in per_fam.items()]
    L += rows + [f"- Controls: {ctl_fl[2]} of {ctl_fl[0]} flagged ({ctl_fl[1]} judged): {'at most 10 of 100' if ctl_fl[2] <= 10 else 'more than 10 of 100'}"]
    if complete:
        ok = all(v[2] * 2 >= v[0] for v in per_fam.values()) and ctl_fl[2] <= 10
        L += ["", f"**Under the proposed criterion the judge is {'' if ok else 'NOT '}useful as an advisory aid in this sample.** (A proposal by the students, not a standard; see limits.)"]
    else:
        L += ["", "The criterion is not evaluated: the run is incomplete."]
    # --- misses
    L += ["", "## Misses: injected faults the judge called supported", "",
          "Up to five per family, round-robin over surface forms in hash order. A \"supported\" verdict carries no reason (the model gives none), so the injected edit is shown instead.", ""]
    for f in MEANING + LEXICAL:
        ms = sorted((uid for uid in judged if fam(units[uid]) == f and judged[uid]["verdict"] == "supported"), key=lambda x: hk("ex", x))
        L.append(f"**{f} {fam_name(f)}**: {len(ms)} missed of {len([x for x in judged if fam(units[x]) == f])} judged")
        byform = defaultdict(list)
        for x in ms:
            byform[units[x]["label"]["form"]].append(x)
        shown = []
        while any(byform.values()) and len(shown) < 5:
            for fo in sorted(byform):
                if byform[fo] and len(shown) < 5:
                    shown.append(byform[fo].pop(0))
        for x in shown:
            u = units[x]
            L.append(f"- `{L_(u)}`, form {cell(u['label']['form'])}, case `{u['label']['case']}`, item `{u['sent']['item']}`: injected \"{cell(u['label']['edit'])}\" in \"{cell(u['sent']['text'][:300])}\" "
                     f"-> verdict supported (no reason given)")
        L.append("")
    wrong = sorted((uid for uid in judged if units[uid]["label"]["role"] == "mutated" and judged[uid]["verdict"] == "flag" and located(units[uid]["label"], judged[uid]["flags"]) is False), key=lambda x: hk("wr", x))
    L += [f"Flagged, but no flagged sentence contains the injected phrase (flagged for another reason or another sentence): {len(wrong)} texts. Up to five:", ""]
    for x in wrong[:5]:
        u, v = units[x], judged[x]
        L.append(f"- {fam(u)} `{L_(u)}`: injected \"{cell(u['label']['edit'])}\"; judge: " + "; ".join(f"[{f['category']}] \"{cell(f['sentence'][:160])}\" -- {cell(f['reason'])}" for f in v["flags"]))
    # --- controls
    L += ["", "## False flags on controls (unmutated texts the judge flagged)", "",
          f"{ctl_fl[2]} of {ctl_fl[1]} judged controls were flagged. ALL are listed with the judge's own stated reason. The script and the authors do not decide whether a flag is "
          "justified; the last column is for the students to fill in after reading the text and NVE's source.", "",
          "| uid | lang | case / item | Summary as judged | Flagged sentence | Category | Judge's stated reason | Reviewed by a person |", "|---|---|---|---|---|---|---|---|"]
    for uid in sorted(ctl_fl[6]):
        u, v = units[uid], judged[uid]
        for f in v["flags"]:
            L.append(f"| {uid} | {L_(u)} | `{u['label']['case']}` / `{u['sent']['item']}` | {cell(u['sent']['text'])} | {cell(f['sentence'])} | {f['category']} | {cell(f['reason'])} | |")
    if not ctl_fl[6]:
        L.append("| (none) | | | | | | | |")
    # --- errors
    errs = sorted((uid, v) for uid, v in main.items() if v["verdict"] == "judge_error")
    errs_r = sorted((uid, v) for uid, v in rep.items() if v["verdict"] == "judge_error")
    L += ["", "## Judge errors", "", f"Main run: {len(errs)} of {len(main)} stored pair results; repeat run: {len(errs_r)} of {len(rep)}. A judge error means the answer could not be read or was missing; it is never counted as supported.", ""]
    for phase, lst in (("main", errs), ("repeat", errs_r)):
        for uid, v in lst[:20]:
            L.append(f"- {phase} {uid} ({fam(units[uid])}): {cell(v['error'])}")
    # --- repeat
    both = sorted(uid for uid in rep if uid in main)
    same = [uid for uid in both if rep[uid]["verdict"] == main[uid]["verdict"]]
    L += ["", "## Run-to-run agreement", "",
          f"Same verdict in both runs: **{len(same)} of {len(both)}** repeated texts with both results stored (planned {sum(u['label']['repeat'] for u in units.values())}); verdicts compared as supported / flag / judge_error. "
          "The second run used different batches, different batch partners and positions, and new opaque ids.", ""]
    dis = [uid for uid in both if uid not in same]
    if dis:
        L += ["| uid | family | lang | first run | second run |", "|---|---|---|---|---|"]
        L += [f"| {uid} | {fam(units[uid])} | {L_(units[uid])} | {main[uid]['verdict']} | {rep[uid]['verdict']} |" for uid in dis]
    else:
        L.append("No disagreement." if both else "(no repeat batch stored yet)")
    # --- comparison
    mutated = lambda u: u["label"]["role"] == "mutated"  # noqa: E731
    tm, jm, fm, *_ = stat(mutated)
    L += ["", "## Comparison with the rule checker on the same texts", "",
          "| | Judge flags | Rule checker rejects |", "|---|---|---|",
          f"| Meaning-level N1 to N4 | {jf(lambda u: fam(u) in MEANING)} | {rule(lambda u: fam(u) in MEANING)} / {stat(lambda u: fam(u) in MEANING)[0]} |",
          f"| Open-ended wording X09, X10 (chosen among texts the checker accepted) | {jf(lambda u: fam(u) in LEXICAL)} | {rule(lambda u: fam(u) in LEXICAL)} / {stat(lambda u: fam(u) in LEXICAL)[0]} |",
          f"| Controls (false flags / false rejections) | {jf(lambda u: fam(u) == 'control')} | {rule(lambda u: fam(u) == 'control')} / {planned['control']} |", "",
          "The rule checker is `src/hazard/validate.py` as of the planning run, applied to each text against its item; the numbers are computed in `ST4/sample.json` (`rule_flag`).", ""]
    # --- cost
    calls = [d for d in docs]
    cost = [d["cost_usd"] for d in calls if d["cost_usd"] is not None]
    assumed = [d["granted_usd"] for d in calls if d["cost_usd"] is None]
    earlier = [c for d in calls for c in d.get("earlier_calls", [])]
    meas = sum(cost) + sum(c["cost_usd"] for c in earlier if c.get("cost_usd") is not None)
    assum = sum(assumed) + sum(c["granted_usd"] for c in earlier if c.get("cost_usd") is None)
    n_texts = sum(len(d["uids"]) for d in calls)
    lat = [d["latency_s"] for d in calls if d.get("latency_s") is not None]
    L += ["## Cost and latency", "",
          f"- Batches stored: {len(calls)} ({sum(d['status'] == 'failed' for d in calls)} failed); texts judged or attempted: {n_texts}.",
          f"- Measured: ${meas:.4f} over {len(cost)} calls" + (f" (mean ${statistics.mean(cost):.4f}, min ${min(cost):.4f}, max ${max(cost):.4f} per call of {meta['batch_size']} pairs)" if cost else "")
          + f". Assumed (calls with no usable cost report, counted at the grant of ${meta['grant_usd']}): ${assum:.4f} over {len(assumed) + sum(c.get('cost_usd') is None for c in earlier)} calls. Total counted: ${meas + assum:.4f}.",
          f"- Cost per judged text: ${(meas + assum) / n_texts:.5f}" if n_texts else "- Cost per judged text: (nothing stored)",
          (f"- Latency per call: mean {statistics.mean(lat):.1f} s, median {statistics.median(lat):.1f} s, max {max(lat):.1f} s." if lat else "- Latency: (nothing stored)"), ""]
    if not complete and cost:
        full = len(sample["batches"])
        L += [f"- Extrapolation to all {full} batches at the mean measured cost: ${statistics.mean(cost) * full:.2f} (not a result; the run is incomplete).", ""]
    # --- failure modes (computed)
    L += ["## Known failure modes of this judge (computed from the stored batches)", "",
          "Counts, not significance tests; with n this small a difference of a few texts is not evidence. Each line states what the data show, nothing more.", ""]
    FM = []
    ctl_j = [uid for uid in judged if fam(units[uid]) == "control"]
    ctl_f = [uid for uid in ctl_j if judged[uid]["verdict"] == "flag"]
    cats = Counter(f["category"] for uid in ctl_f for f in judged[uid]["flags"])
    FM.append(f"**Flags on correct text.** {len(ctl_f)} of {len(ctl_j)} judged controls flagged ({jf(lambda u: fam(u) == 'control' and L_(u) == 'nb')} nb, {jf(lambda u: fam(u) == 'control' and L_(u) == 'en')} en). "
             f"Categories used on controls: {dict(sorted(cats.items())) or 'none'}. Flags with an empty sentence (advice missing): {sum(1 for uid in ctl_f for f in judged[uid]['flags'] if not f['sentence'].strip())}.")
    if ctl_f and len(ctl_f) < len(ctl_j):
        fl_len = [len(units[x]["sent"]["text"]) for x in ctl_f]
        ok_len = [len(units[x]["sent"]["text"]) for x in ctl_j if x not in ctl_f]
        FM.append(f"**Length of the summary.** Median length of flagged controls {statistics.median(fl_len):.0f} characters, of unflagged controls {statistics.median(ok_len):.0f}.")
    else:
        FM.append("**Length of the summary.** Not computable (no flagged control, or all controls flagged).")
    FM.append("**Language.** Mutated texts flagged: " + ", ".join(f"{l} {jf(lambda u, l=l: mutated(u) and L_(u) == l)}" for l in LANGS)
             + "; controls flagged: " + ", ".join(f"{l} {jf(lambda u, l=l: fam(u) == 'control' and L_(u) == l)}" for l in LANGS) + ".")
    pos = defaultdict(lambda: [0, 0])
    nmut = {}
    for d in docs:
        if d["phase"] != "main":
            continue
        for i, uid in enumerate(d["uids"], 1):
            nmut[uid] = sum(mutated(units[o]) for o in d["uids"] if o != uid)
            if uid in judged:
                pos[i][0] += judged[uid]["verdict"] == "flag"
                pos[i][1] += 1
    FM.append("**Position in the batch** (flagged / judged, all texts): " + ", ".join(f"{i}: {a} / {b}" for i, (a, b) in sorted(pos.items())) + ".")
    for lab, pred in (("controls", lambda u: fam(u) == "control"), ("mutated texts", mutated)):
        g = {"0-2 other mutated texts in the batch": [0, 0], "3-4 other mutated texts in the batch": [0, 0]}
        for uid in judged:
            if pred(units[uid]) and uid in nmut:
                k = "0-2 other mutated texts in the batch" if nmut[uid] <= 2 else "3-4 other mutated texts in the batch"
                g[k][0] += judged[uid]["verdict"] == "flag"
                g[k][1] += 1
        FM.append(f"**Batch composition, {lab}** (flagged / judged): " + "; ".join(f"{k}: {a} / {b}" for k, (a, b) in g.items()) + ".")
    cm = defaultdict(Counter)
    for uid in judged:
        if mutated(units[uid]) and judged[uid]["verdict"] == "flag":
            for c in {f["category"] for f in judged[uid]["flags"]}:
                cm[fam(units[uid])][c] += 1
    FM.append("**Category used per family** (flagged texts that carry at least one flag of that category): " + "; ".join(f"{f}: {dict(sorted(cm[f].items()))}" for f in MEANING + LEXICAL if cm[f]) + ("." if cm else "none flagged."))
    capped = lambda u: any(len(t) >= config.MAX_SOURCE_TEXT_CHARS for t in sample["sources"][u["sent"]["source_ref"]])  # noqa: E731
    FM.append(f"**Source cut at the {config.MAX_SOURCE_TEXT_CHARS}-character cap** (the same cap the drafting stage had): controls flagged where a source text hit the cap {jf(lambda u: fam(u) == 'control' and capped(u))}; where none did {jf(lambda u: fam(u) == 'control' and not capped(u))}.")
    dis_ctl = sum(units[x]["label"]["role"] == "control" for x in dis)
    FM.append(f"**Instability.** {len(dis)} of {len(both)} repeated texts changed verdict between the two runs ({dis_ctl} of them controls).")
    err_kinds = Counter(v["error"] for v in list(main.values()) + list(rep.values()) if v["verdict"] == "judge_error")
    FM.append(f"**Unreadable or missing answers.** {sum(err_kinds.values())} pair results were judge errors" + (": " + "; ".join(f"{cell(k)} x{n}" for k, n in err_kinds.most_common(5)) if err_kinds else "") + ".")
    L += [f"{i}. {t}" for i, t in enumerate(FM, 1)]
    # --- limits
    L += ["", "## Limits", "",
          f"- {len(units)} texts (plus {sum(u['label']['repeat'] for u in units.values())} repeats), one model ({', '.join(models) or 'not yet observed'}), one prompt, one run of each batch (two for the repeat set).",
          "- The faults are injected by code into real AI text: the families and wordings were written by us; real faults may look different. An injected sentence may be easier or harder to spot than a real fault; this sample cannot say which.",
          "- The sample was chosen by us (families, forms, seed); the base texts come from one drafting model on 38 development cases run twice, with heavy overlap between cases.",
          "- Controls are real AI summaries. A flag on a control is not automatically a false alarm: a person has not yet read them (column \"Reviewed by a person\" is empty). Until then the false-flag count is the judge's, not a verified error rate.",
          "- The judge can itself be wrong in both directions and is not validated against human labels yet.",
          "- The judge reads the source texts the drafting stage was given (capped), not the complete official text shown to readers.",
          "- Thresholds in the protocol are a proposal by the students, not a standard.", ""]
    return "\n".join(L)


# ---------- v1 -> v2 ----------
HAZARD_WORDS = {"flood": r"flood|flom|oversv", "landslide": r"landslide|jordskred|skred|slide"}
NOT_MENTION = r"not (?:mention|name|state|refer)|never (?:mention|name)|names? no\b|no mention|nowhere"


def own_place(sample: dict, main: dict) -> dict:
    """Flags on controls that are about the pair's OWN municipality or hazard, by two stated rules applied to each flag's reason:
    M: the reason contains the pair's municipality name as a whole word (case-insensitive);
    H: the reason contains a word for the pair's own hazard (flood: flood, flom, oversv; landslide: landslide, jordskred, skred, slide)
       AND a not-mentioned cue (not mention/name/state/refer, never mention/name, names no, no mention, nowhere).
    A text counts as 'only own-place' when it is flagged and every one of its flags meets M or H."""
    units = {u["uid"]: u for u in sample["units"]}
    out = Counter()
    for uid, v in sorted(main.items()):
        u = units[uid]
        if u["label"]["role"] != "control" or v["verdict"] != "flag":
            continue
        s = u["sent"]
        muni = re.compile(r"(?<!\w)" + re.escape(s["municipality"]) + r"(?!\w)", re.I)
        hz, nm = re.compile(HAZARD_WORDS[s["hazard"]], re.I), re.compile(NOT_MENTION, re.I)
        hits = [(bool(muni.search(f["reason"])), bool(hz.search(f["reason"]) and nm.search(f["reason"]))) for f in v["flags"]]
        out["texts"] += 1
        out["flags"] += len(hits)
        out["flags_M"] += sum(m for m, h in hits)
        out["flags_H"] += sum(h for m, h in hits)
        out["flags_M_or_H"] += sum(m or h for m, h in hits)
        out["texts_only_own"] += all(m or h for m, h in hits)
        out["texts_some_own"] += any(m or h for m, h in hits)
    return {k: out[k] for k in ("texts", "flags", "flags_M", "flags_H", "flags_M_or_H", "texts_only_own", "texts_some_own")}


def group_counts(sample: dict, main: dict) -> dict:
    """{group: (flagged, judged, planned)} for each family and the controls."""
    out = {}
    for g in MEANING + LEXICAL + ("control",):
        us = [u["uid"] for u in sample["units"] if u["label"]["family"] == g]
        j = [x for x in us if x in main and main[x]["verdict"] in judge.VERDICTS]
        out[g] = (sum(main[x]["verdict"] == "flag" for x in j), len(j), len(us))
    return out


def criterion_lines(g: dict, complete: bool) -> list[str]:
    rows = [f"{f}: {g[f][0]} of {g[f][2]} flagged ({'at least half' if g[f][0] * 2 >= g[f][2] else 'less than half'})" for f in MEANING]
    rows.append(f"controls: {g['control'][0]} of {g['control'][2]} flagged ({'at most 10 of 100' if g['control'][0] <= 10 else 'more than 10 of 100'})")
    ok = all(g[f][0] * 2 >= g[f][2] for f in MEANING) and g["control"][0] <= 10
    return rows + [("**criterion met**" if ok else "**criterion NOT met**") if complete else "criterion not evaluated (incomplete)"]


def spend(docs: list[dict]) -> tuple[float, float]:
    m = a = 0.0
    for d in docs:
        for c in d.get("earlier_calls", []) + [d]:
            if c.get("cost_usd") is None:
                a += c["granted_usd"]
            else:
                m += c["cost_usd"]
    return m, a


def compare_section(sample: dict) -> str:
    """The v1 -> v2 comparison, from the stored batches of both variants (v1 = V1_BATCHES, v2 = the active BATCHES)."""
    units = {u["uid"]: u for u in sample["units"]}
    m1, r1, _, _, d1 = load_results(sample, V1_BATCHES)
    m2, r2, _, _, d2 = load_results(sample)
    nb_main = sum(b["phase"] == "main" for b in sample["batches"])
    n_rep = sum(b["phase"] == "repeat" for b in sample["batches"])
    done = lambda docs: sum(d["phase"] == "main" for d in docs) == nb_main and sum(d["phase"] == "repeat" for d in docs) == n_rep  # noqa: E731
    g1, g2 = group_counts(sample, m1), group_counts(sample, m2)
    rule = lambda gname: sum(u["label"]["rule_flag"] for u in units.values() if u["label"]["family"] == gname)  # noqa: E731
    v1_lines = set(judge.load_prompt(PROMPT_V1).splitlines())
    added = [x for x in judge.load_prompt(PROMPT_V2).splitlines() if x not in v1_lines]
    fmt = lambda t: f"{t[0]} / {t[1]}" + (f" ({100 * t[0] / t[1]:.0f}%)" if t[1] else "")  # noqa: E731
    L = ["## v1 to v2: the same texts, the same batches, the same model; one added rule", "",
         "The only difference between the two prompts is this added line (computed as the lines of `judge_prompt_v2.md` that are not in `judge_prompt.md`):", ""]
    L += [f"> {x}" for x in added] + ["", "Judge: flagged / judged. Rule checker: texts rejected by `validate.py` (not affected by the prompt).", "",
                                        "| Group | v1 | v2 | v1 nb | v2 nb | v1 en | v2 en | Rule checker |", "|---|---|---|---|---|---|---|---|"]
    for g in MEANING + LEXICAL + ("control",):
        def lang_cnt(main, l, g=g):
            j = [x for x, u in units.items() if u["label"]["family"] == g and u["sent"]["lang"] == l and x in main and main[x]["verdict"] in judge.VERDICTS]
            return fmt((sum(main[x]["verdict"] == "flag" for x in j), len(j)))
        name = "Controls (unmutated)" if g == "control" else f"{g} {fam_name(g)}"
        L.append(f"| {name} | {fmt(g1[g][:2])} | {fmt(g2[g][:2])} | {lang_cnt(m1, 'nb')} | {lang_cnt(m2, 'nb')} | {lang_cnt(m1, 'en')} | {lang_cnt(m2, 'en')} | {rule(g)} / {g1[g][2]} |")
    L += ["", "### The proposed criterion, both runs (at least half of each of N1 to N4 AND at most 10 of the 100 controls; the students' proposal)", "",
          "v1: " + "; ".join(criterion_lines(g1, done(d1))), "", "v2: " + "; ".join(criterion_lines(g2, done(d2))), ""]
    o1, o2 = own_place(sample, m1), own_place(sample, m2)
    L += ["### Control flags about the pair's own municipality or hazard", "",
          "Rule, applied by the script to the reason of each flag on a control: **M** the reason contains the pair's municipality name as a whole word; **H** the reason contains a word for the pair's own "
          f"hazard (flood: `{HAZARD_WORDS['flood']}`; landslide: `{HAZARD_WORDS['landslide']}`) and a not-mentioned cue (`{NOT_MENTION}`). "
          "A text is 'only own-place' when it is flagged and every flag of it meets M or H.", "",
          "| | Flagged controls | Flags | Flags meeting M | Flags meeting H | Flags meeting M or H | Texts with at least one such flag | Texts flagged only for such flags |", "|---|---|---|---|---|---|---|---|"]
    for name, o in (("v1", o1), ("v2", o2)):
        L.append(f"| {name} | {o['texts']} | {o['flags']} | {o['flags_M']} | {o['flags_H']} | {o['flags_M_or_H']} | {o['texts_some_own']} | {o['texts_only_own']} |")
    s1, s2 = spend(d1), spend(d2)
    L += ["", "### Cost", "", f"- v1: measured ${s1[0]:.4f} + assumed ${s1[1]:.4f} over {len(d1)} calls; v2: measured ${s2[0]:.4f} + assumed ${s2[1]:.4f} over {len(d2)} calls.", ""]
    both = sorted(x for x in m1 if x in m2)
    for title, a, b in (("Flagged in v1, supported in v2", "flag", "supported"), ("Supported in v1, flagged in v2", "supported", "flag")):
        ch = [x for x in both if m1[x]["verdict"] == a and m2[x]["verdict"] == b]
        by = Counter(units[x]["label"]["family"] for x in ch)
        L += [f"### {title}: {len(ch)} texts", "", "By group: " + (", ".join(f"{k} {v}" for k, v in sorted(by.items())) or "none") + ".", ""]
        if ch:
            L += ["| uid | group | lang | Summary (start) | v1 flag (sentence -- reason) | v2 flag (sentence -- reason) |", "|---|---|---|---|---|---|"]
            for x in ch:
                fl = lambda v: "; ".join(f"[{f['category']}] {cell(f['sentence'][:100])} -- {cell(f['reason'][:200])}" for f in v["flags"]) or "-"  # noqa: E731
                u = units[x]
                L.append(f"| {x} | {u['label']['family']} | {u['sent']['lang']} | {cell(u['sent']['text'][:120])} | {fl(m1[x])} | {fl(m2[x])} |")
            L.append("")
    other = [x for x in both if m1[x]["verdict"] != m2[x]["verdict"] and {m1[x]["verdict"], m2[x]["verdict"]} != {"flag", "supported"}]
    L += [f"Texts whose verdict changed involving a judge error: {len(other)}" + (": " + ", ".join(other) if other else "") + ".", ""]
    return "\n".join(L)


def report_v2(sample: dict) -> str:
    plan = json.loads(PLAN_V2.read_text("utf-8"))
    body = build_report(sample, sha_file(PROTOCOL), (plan["protocol_sha256"], plan["judge_prompt_sha256"]), "v2")
    head, tail = body.split("## Results per family", 1)
    return head + compare_section(sample) + "\n## Results per family" + tail


def report(args) -> int:
    sample = json.loads(SAMPLE.read_text("utf-8"))
    # v1: the protocol sha printed is that of the file as it stood for the v1 run (amendment section reverted), so this report stays byte-identical
    text = build_report(sample, protocol_v1_sha()) if VARIANT == "v1" else report_v2(sample)
    MD.write_text(text, "utf-8", newline="\n")
    print(f"wrote {rel(MD)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--plan", action="store_true")
    g.add_argument("--pilot", type=int, metavar="N")
    g.add_argument("--run", action="store_true")
    g.add_argument("--report", action="store_true")
    ap.add_argument("--variant", choices=("v1", "v2"), default="v1", help="v1 = the first judge prompt (default, unchanged); v2 = context/judge_prompt_v2.md")
    ap.add_argument("--max-total-usd", type=float)
    ap.add_argument("--timeout", type=float, default=judge.CALL_TIMEOUT_S)
    ap.add_argument("--retry-failed", action="store_true", help="call again the batches stored as failed (counted in the spend)")
    a = ap.parse_args(argv)
    set_variant(a.variant)
    return plan(a) if a.plan else report(a) if a.report else run(a)


if __name__ == "__main__":
    sys.exit(main())
