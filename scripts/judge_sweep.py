"""Stress test 5: the advisory judge (prompt v2) on REAL, UNCHANGED AI summaries nobody tuned on.

  python scripts/judge_sweep.py --plan                                  # no model call: sample, batches, cost bound; writes ST5/sample.json and ST5/plan.json
  python scripts/judge_sweep.py --run --max-total-usd X [--max-batches N]   # PAID: stored batches are never re-run; stops cleanly after N new batches
  python scripts/judge_sweep.py --report                                # no model call: logs/stress/ST5_real_text_sweep.md and ST5/review_sheet.csv
  python scripts/judge_sweep.py --score                                 # no model call: reads the filled review sheet(s) -> logs/stress/ST5_review_scores.md

500 unchanged base texts (250 nb, 250 en) from the same development material as ST4 (scripts/mutate_checker.py), excluding every base text
used anywhere in the ST4 sample, spread over the cases round-robin; plus 20 hidden spike-ins (injected N1/N4 faults on other base texts) that
only check that the judge works in this run. The model sees opaque ids and never which text is a spike-in. Prompt v2, fixed in advance
(ST5_protocol.md). Nothing here decides whether a flag is a real slip: a person does, from the review sheet. ST4 files and code paths are not touched.
"""
import argparse
import csv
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
import judge_benchmark as jb  # noqa: E402
import mutate_checker as mc  # noqa: E402
from hazard import config, judge, validate  # noqa: E402

SEED = 20261125
STRESS = ROOT / "logs" / "stress"
OUT = STRESS / "ST5"
SAMPLE, PLAN, BATCHES, SHEET = OUT / "sample.json", OUT / "plan.json", OUT / "batches", OUT / "review_sheet.csv"
MD, SCORE_MD, PROTOCOL = STRESS / "ST5_real_text_sweep.md", STRESS / "ST5_review_scores.md", STRESS / "ST5_protocol.md"
ST4_SAMPLE = STRESS / "ST4" / "sample.json"
PROMPT = jb.PROMPT_V2
N_REAL, SPIKE_FAMS, SPIKE_PER, BATCH = 500, ("N1", "N4"), 5, judge.DEFAULT_BATCH
LANGS = mc.LANGS
VERDICTS = ("real slip", "not a slip", "unclear")
SHEET_COLS = ("uid", "case", "run", "item", "lang", "summary", "flagged_sentences", "categories", "judge_reasons", "reviewer", "verdict", "note")


def hk(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in (SEED,) + parts).encode()).hexdigest()


def sha_file(p: Path) -> str | None:
    return jb.sha_file(p)


# ---------- sample ----------
def st4_used(st4_sample: dict) -> set:
    """Every base text used anywhere in the ST4 sample (mutated bases and controls), as (language, text)."""
    return {(u["sent"]["lang"], u["label"]["base"]) for u in st4_sample["units"]}


def pick_spikes(pool: list[dict], k: int, used: set) -> list[dict]:
    """k injected-fault records, round-robin over surface forms in hash order, on base texts not in `used` (which grows)."""
    byform = defaultdict(list)
    for r in sorted(pool, key=lambda r: hk("spike", r["id"])):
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


def pick_real(bases: list, k: int, used: set, lang: str) -> list:
    """k unchanged base texts of one language, round-robin over cases (hash order of cases and of texts), none in `used`."""
    byc = defaultdict(list)
    for b in sorted(bases, key=lambda b: hk("real", lang, b.bid)):
        if (lang, b.text) not in used:
            byc[b.case].append(b)
    order = sorted(byc, key=lambda c: hk("case", lang, c))
    out = []
    while len(out) < k and any(byc.values()):
        for c in order:
            if byc[c] and len(out) < k:
                out.append(byc[c].pop(0))
    return out


def build_sample(bases: dict, recs: dict, used4: set, meta: dict) -> dict:
    """Deterministic: base texts per language, injected-fault records (family -> list) and the ST4 exclusion set in, sample out."""
    used = set(used4)
    spikes = []
    for fid in SPIKE_FAMS:
        for l in LANGS:
            got = pick_spikes([r for r in recs.get(fid, []) if r["lang"] == l and not r["caught"]], SPIKE_PER, used)
            if len(got) < SPIKE_PER:
                meta.setdefault("shortfalls", {})[f"spike {fid}/{l}"] = len(got)
            spikes += got
    reals = []
    for l in LANGS:
        got = pick_real(bases[l], N_REAL // 2, used, l)
        if len(got) < N_REAL // 2:
            meta.setdefault("shortfalls", {})[f"real {l}"] = len(got)
        reals += got
    sources, refs, units = {}, {}, []

    def unit(role, family, form, edit, lang, b, text):
        src = tuple(judge.source_texts(b.item))
        if src not in refs:
            refs[src] = f"S{len(refs) + 1}"
            sources[refs[src]] = list(src)
        res = mc.check(b.item, validate, **{"text_" + lang: text})
        units.append({"uid": f"v{len(units) + 1:03d}",
                      "sent": {"lang": lang, "text": text, "municipality": b.item.municipality_name, "hazard": b.item.hazard, "item": b.item.id,
                               "municipality_id": b.item.municipality_id, "max_level": b.item.max_level, "source_ref": refs[src]},
                      "label": {"role": role, "family": family, "form": form, "edit": edit, "run": b.run, "case": b.case, "attempt": b.attempt,
                                "base": b.text, "rule_flag": not res.ok, "rule_problems": res.problems}})

    by_bid = {(l, b.bid): b for l in LANGS for b in bases[l]}
    for b in reals:
        unit("real", "real", None, None, b.lang, b, b.text)
    for r in spikes:
        unit("spike", r["family"], r["form"], r["edit"], r["lang"], by_bid[(r["lang"], int(r["id"].rsplit("-", 1)[1]))], r["mutated"])
    order = sorted((u["uid"] for u in units), key=lambda x: hk("batch", x))
    batches = [{"id": f"s{n + 1:03d}", "phase": "main", "uids": order[k:k + BATCH]} for n, k in enumerate(range(0, len(order), BATCH))]
    per_case = Counter((u["label"]["case"], u["sent"]["lang"]) for u in units if u["label"]["role"] == "real")
    meta["texts_per_case"] = {c: {l: per_case[(c, l)] for l in LANGS} for c in sorted({c for c, _ in per_case})}
    return {"meta": meta, "sources": sources, "units": units, "batches": batches}


def check_sample(sample: dict, used4: set):
    """Raises if the sample breaks its rules: disjoint from ST4, spike-ins disjoint from the real texts, no base used twice."""
    keys = [(u["sent"]["lang"], u["label"]["base"]) for u in sample["units"]]
    assert len(keys) == len(set(keys)), "a base text is used twice"
    assert not set(keys) & used4, "a base text of the ST4 sample is in the ST5 sample"


def load_material():
    old = mc.load_checker_at(mc.BEFORE_COMMIT)
    bases, st, rej, per_run = mc.collect(mc.RESULTS, mc.RUNS, selector=old)
    recs = {}
    got, _ = mc.evaluate(bases, fids=SPIKE_FAMS, families=mc.FAMILIES, checker=validate)
    for r in got:
        recs.setdefault(r["family"], []).append(r)
    return bases, recs, per_run


def make_sample() -> dict:
    st4 = json.loads(ST4_SAMPLE.read_text("utf-8"))
    bases, recs, per_run = load_material()
    meta = {"seed": SEED, "batch_size": BATCH, "grant_usd": judge.GRANT_USD, "runs": list(mc.RUNS), "dev_only": True,
            "dev_cases": {k: v["dev_cases"] for k, v in per_run.items()}, "base_texts": {l: len(bases[l]) for l in LANGS},
            "st4_base_texts_excluded": len(st4_used(st4)), "st4_sample_sha256": sha_file(ST4_SAMPLE)}
    sample = build_sample(bases, recs, st4_used(st4), meta)
    check_sample(sample, st4_used(st4))
    return sample


def plan(args) -> int:
    if not PROTOCOL.exists() or not jb.PROMPT_V2.exists():
        print("write logs/stress/ST5_protocol.md first (and context/judge_prompt_v2.md must exist)", file=sys.stderr)
        return 2
    sample = make_sample()
    text = json.dumps(sample, ensure_ascii=False, indent=1)
    n = len(sample["batches"])
    doc = {"study": "ST5", "protocol_sha256": sha_file(PROTOCOL), "judge_prompt": "context/judge_prompt_v2.md", "judge_prompt_sha256": judge.sha256(judge.load_prompt(PROMPT)),
           "sample_json_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "seed": SEED, "texts": len(sample["units"]),
           "real_texts": sum(u["label"]["role"] == "real" for u in sample["units"]), "spike_ins": sum(u["label"]["role"] == "spike" for u in sample["units"]),
           "batches": n, "batch_size": BATCH, "grant_usd": judge.GRANT_USD, "upper_bound_usd": round(n * judge.GRANT_USD, 4)}
    if SAMPLE.exists() and list(BATCHES.glob("*.json")) and (SAMPLE.read_text("utf-8") != text or json.loads(PLAN.read_text("utf-8")) != doc):
        print("REFUSED: stored batches exist and the plan would differ (protocol or prompt edited, or code changed).", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_text(text, "utf-8", newline="\n")
    PLAN.write_text(json.dumps(doc, indent=1), "utf-8", newline="\n")
    real = [u for u in sample["units"] if u["label"]["role"] == "real"]
    per = Counter(u["label"]["case"] for u in real)
    print(f"base texts nb={sample['meta']['base_texts']['nb']} en={sample['meta']['base_texts']['en']}; ST4 base texts excluded {sample['meta']['st4_base_texts_excluded']}; "
          f"shortfalls {sample['meta'].get('shortfalls', 'none')}")
    print(f"real texts {len(real)} (nb {sum(u['sent']['lang'] == 'nb' for u in real)}, en {sum(u['sent']['lang'] == 'en' for u in real)}) over {len(per)} cases, "
          f"{min(per.values())} to {max(per.values())} per case; spike-ins {doc['spike_ins']} (hidden)")
    chars = [len(jb.prompt_of(sample, b)) for b in sample["batches"]]
    print(f"batches: {n} of {BATCH}; user prompt {min(chars)}-{max(chars)} characters (mean {round(statistics.mean(chars))})")
    print(f"upper bound on cost from the per-call grant: {n} x ${judge.GRANT_USD} = ${doc['upper_bound_usd']}")
    costs = [json.loads(f.read_text("utf-8")).get("cost_usd") for f in sorted(jb.V2_BATCHES.glob("*.json"))]
    costs = [c for c in costs if c is not None]
    if costs:
        print(f"estimate from the {len(costs)} stored ST4 v2 batches (measured mean ${statistics.mean(costs):.4f}, max ${max(costs):.4f}): "
              f"${statistics.mean(costs) * n:.3f} (up to ${max(costs) * n:.3f} at the dearest batch); an estimate, not a result")
    print(f"protocol sha {doc['protocol_sha256']}; prompt v2 sha {doc['judge_prompt_sha256']}; wrote {jb.rel(SAMPLE)} and {jb.rel(PLAN)}")
    return 0


# ---------- paid part ----------
def stored(bid: str):
    f = BATCHES / f"{bid}.json"
    return json.loads(f.read_text("utf-8")) if f.exists() else None


def spent_so_far() -> tuple[float, float]:
    return jb.spend([json.loads(f.read_text("utf-8")) for f in sorted(BATCHES.glob("*.json"))])


def run(args) -> int:
    if args.max_total_usd is None:
        print("--max-total-usd is required for a paid run", file=sys.stderr)
        return 2
    if not config.env_value("HAZARD_CLAUDE_MODEL"):
        print("HAZARD_CLAUDE_MODEL is not set; the approved budget is for a cheap model (haiku). Refusing.", file=sys.stderr)
        return 2
    if not PLAN.exists() or not SAMPLE.exists() or not PROTOCOL.exists():
        print("write logs/stress/ST5_protocol.md and run --plan first", file=sys.stderr)
        return 2
    plan_doc = json.loads(PLAN.read_text("utf-8"))
    if plan_doc["protocol_sha256"] != sha_file(PROTOCOL) or plan_doc["judge_prompt_sha256"] != judge.sha256(judge.load_prompt(PROMPT)) \
            or plan_doc["sample_json_sha256"] != hashlib.sha256(SAMPLE.read_bytes()).hexdigest():
        print("REFUSED: the protocol, the judge prompt or the sample differs from what was planned.", file=sys.stderr)
        return 2
    sample = json.loads(SAMPLE.read_text("utf-8"))
    BATCHES.mkdir(parents=True, exist_ok=True)
    grant, new = sample["meta"]["grant_usd"], 0
    for b in sample["batches"]:
        old = stored(b["id"])
        earlier = []
        if old:
            if old["uids"] != b["uids"]:
                print(f"REFUSED: stored {b['id']} has other pairs than the plan", file=sys.stderr)
                return 2
            if old["status"] == "done" or not args.retry_failed:
                continue
            earlier = old.get("earlier_calls", []) + [{k: old[k] for k in ("cost_usd", "granted_usd", "error")}]
        if args.max_batches is not None and new >= args.max_batches:
            print(f"STOP: {new} new batches made in this invocation (--max-batches); run again to continue")
            break
        m, a = spent_so_far()
        if not judge.affordable(m + a, grant, args.max_total_usd):
            print(f"STOP before {b['id']}: spent ${round(m + a, 4)} (measured ${round(m, 4)} + assumed ${round(a, 4)}) + next grant ${grant} would pass ${args.max_total_usd}")
            break
        got, rec = judge.judge_batch(jb.make_units(sample, b["uids"]), grant, args.timeout, PROMPT)
        new += 1
        doc = {"batch": b["id"], "phase": b["phase"], "uids": b["uids"], "status": "failed" if rec.get("failed") else "done", "id_map": rec["id_map"],
               "verdicts": got, "protocol_sha256": plan_doc["protocol_sha256"], "prompt_sha256": rec["prompt_sha256"], "system_sha256": rec["system_sha256"],
               "model_requested": rec["model_requested"], "models_observed": rec.get("models_observed"), "granted_usd": rec["granted_usd"],
               "cost_usd": rec["cost_usd"], "latency_s": rec.get("latency_s"), "error": rec.get("error"), "earlier_calls": earlier, "call": rec}
        (BATCHES / f"{b['id']}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8", newline="\n")
        print(f"{b['id']} {doc['status']}: {len(got)} pairs, {sum(v['verdict'] == 'flag' for v in got.values())} flagged, "
              f"{sum(v['verdict'] == 'judge_error' for v in got.values())} judge errors, cost {rec['cost_usd']}, {rec.get('latency_s')} s, model {rec.get('models_observed')}")
    m, a = spent_so_far()
    left = sum(stored(b["id"]) is None for b in sample["batches"])
    print(f"total so far: measured ${round(m, 6)}, assumed ${round(a, 4)}; batches not yet stored: {left} of {len(sample['batches'])}")
    return 0


# ---------- report ----------
def load_results(sample: dict):
    res, docs = {}, []
    for b in sample["batches"]:
        d = stored(b["id"])
        if d:
            docs.append(d)
            res.update(d["verdicts"])
    return res, docs


def flagged_real(sample: dict, res: dict) -> list[dict]:
    """Flagged real (unchanged) texts, in a fixed order (case, item, uid)."""
    us = [u for u in sample["units"] if u["label"]["role"] == "real" and res.get(u["uid"], {}).get("verdict") == "flag"]
    return sorted(us, key=lambda u: (u["label"]["case"], u["sent"]["item"], u["uid"]))


def sheet_rows(sample: dict, res: dict) -> list[dict]:
    rows = []
    for u in flagged_real(sample, res):
        fl = res[u["uid"]]["flags"]
        rows.append({"uid": u["uid"], "case": u["label"]["case"], "run": u["label"]["run"], "item": u["sent"]["item"], "lang": u["sent"]["lang"],
                     "summary": u["sent"]["text"], "flagged_sentences": " || ".join(f["sentence"] or "(no sentence: advice missing)" for f in fl),
                     "categories": " || ".join(f["category"] for f in fl), "judge_reasons": " || ".join(f["reason"] for f in fl),
                     "reviewer": "", "verdict": "", "note": ""})
    return rows


def sheet_has_entries(path: Path) -> bool:
    if not path.exists():
        return False
    with path.open(encoding="utf-8-sig", newline="") as f:
        return any((r.get("reviewer") or r.get("verdict") or r.get("note") or "").strip() for r in csv.DictReader(f))


def write_sheet(path: Path, rows: list[dict]):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SHEET_COLS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)


def build_report(sample: dict, protocol_sha: str | None) -> str:
    units = {u["uid"]: u for u in sample["units"]}
    res, docs = load_results(sample)
    plan_doc = json.loads(PLAN.read_text("utf-8")) if PLAN.exists() else {}
    real = [u for u in sample["units"] if u["label"]["role"] == "real"]
    spikes = [u for u in sample["units"] if u["label"]["role"] == "spike"]
    ok = lambda u: res.get(u["uid"], {}).get("verdict") in judge.VERDICTS  # noqa: E731
    fl = lambda u: res.get(u["uid"], {}).get("verdict") == "flag"  # noqa: E731
    er = lambda u: res.get(u["uid"], {}).get("verdict") == "judge_error"  # noqa: E731
    cell = jb.cell
    done = len(docs)
    total = len(sample["batches"])
    models = sorted({m for d in docs for m in (d.get("models_observed") or [])})
    L = ["# Stress test 5: the advisory judge (prompt v2) on real, unchanged AI summaries", "",
         "Written by `python scripts/judge_sweep.py --report` from the stored batches in `logs/stress/ST5/batches/`; every number below is computed from them "
         "(rerun the command to reproduce this file). Protocol: [`ST5_protocol.md`](ST5_protocol.md), written before the first paid call.", "",
         "**This file lists the texts the judge flagged. It does not say whether any flag is a real slip.** A person decides that, against NVE's text, with "
         "`ST5/review_sheet.csv`; confirmed counts come only from `--score` on the filled sheet (`ST5_review_scores.md`).", ""]
    if done < total:
        L += [f"> **INCOMPLETE: {done} of {total} batches are stored.** The counts cover the texts judged so far.", ""]
    pr = {d["protocol_sha256"] for d in docs} <= {plan_doc.get("protocol_sha256")}
    pp = {d["system_sha256"] for d in docs} <= {plan_doc.get("judge_prompt_sha256")}
    L += [f"- Protocol SHA-256 (file now): `{protocol_sha}`; recorded in plan.json: `{plan_doc.get('protocol_sha256')}`; every stored batch made under it: **{'yes' if pr else 'NO, see batch files'}**.",
          f"- Judge prompt v2 (`context/judge_prompt_v2.md`) SHA-256 in plan.json: `{plan_doc.get('judge_prompt_sha256')}`; every stored batch used it: **{'yes' if pp else 'NO, see batch files'}**.",
          f"- Model observed: {', '.join(models) or '(none stored yet)'}; requested: {sorted({' '.join(d['model_requested'] or []) for d in docs}) or '-'}.",
          f"- Material: development cases only ({sample['meta']['dev_cases']}), base texts of the two stored runs as in ST4; {sample['meta']['st4_base_texts_excluded']} base texts used in the ST4 sample are excluded; seed {sample['meta']['seed']}.",
          f"- Sample: {len(real)} real texts and {len(spikes)} hidden spike-ins in {total} shuffled batches of {sample['meta']['batch_size']}; the model sees opaque ids and never which texts are spike-ins.", ""]
    # counts
    L += ["## The real texts (unchanged AI summaries)", "", "| | nb | en | all |", "|---|---|---|---|"]
    for name, pred in (("planned", lambda u: True), ("judged", ok), ("flagged", fl), ("judge errors", er), ("not yet judged", lambda u: u["uid"] not in res)):
        c = [sum(1 for u in real if pred(u) and (l is None or u["sent"]["lang"] == l)) for l in ("nb", "en", None)]
        L.append(f"| {name} | {c[0]} | {c[1]} | {c[2]} |")
    nj = sum(ok(u) for u in real)
    nf = sum(fl(u) for u in real)
    L += ["", f"Flagged: **{nf} of {nj}** judged real texts" + (f" ({100 * nf / nj:.1f}%)" if nj else "") + ". Rule checker: texts of this sample that `validate.py` rejects: "
          f"{sum(u['label']['rule_flag'] for u in real)} of {len(real)}.", ""]
    cats, ncat = Counter(), Counter()
    for u in real:
        if fl(u):
            for c in {f["category"] for f in res[u["uid"]]["flags"]}:
                ncat[c] += 1
            for f in res[u["uid"]]["flags"]:
                cats[f["category"]] += 1
    L += ["| Category | Flagged texts carrying it | Flags |", "|---|---|---|"]
    L += [f"| {c} | {ncat[c]} | {cats[c]} |" for c in judge.CATEGORIES]
    # spike-ins
    sj = [u for u in spikes if ok(u)]
    sf = [u for u in spikes if fl(u)]
    L += ["", "## Spike-ins: a check that the judge works in this run (never counted as real text)", "",
          f"Injected faults on base texts that are in neither ST4 nor the real sample, hidden among the real texts: **{len(sf)} of {len(spikes)} flagged** "
          f"({len(sj)} judged, {sum(er(u) for u in spikes)} judge errors, {sum(u['uid'] not in res for u in spikes)} not yet judged). "
          + "; ".join(f"{f}: {sum(fl(u) for u in spikes if u['label']['family'] == f)} of {sum(1 for u in spikes if u['label']['family'] == f)}" for f in SPIKE_FAMS)
          + ". This says the judge was working in this run; it is not a result about real text.", ""]
    # per case
    pc = defaultdict(lambda: Counter())
    for u in real:
        c = pc[u["label"]["case"]]
        c["nb" if u["sent"]["lang"] == "nb" else "en"] += 1
        c["flagged"] += fl(u)
        c["judged"] += ok(u)
    L += ["## Real texts per case", "", f"{len(pc)} cases; {min(sum(c['nb'] + c['en'] for c in [v]) for v in pc.values()) if pc else 0} to {max(v['nb'] + v['en'] for v in pc.values()) if pc else 0} texts per case "
          "(round-robin over cases; a case with fewer texts available gives fewer).", "", "| Case | nb | en | all | judged | flagged |", "|---|---|---|---|---|---|"]
    L += [f"| `{c}` | {v['nb']} | {v['en']} | {v['nb'] + v['en']} | {v['judged']} | {v['flagged']} |" for c, v in sorted(pc.items())]
    # cost
    cost = [d["cost_usd"] for d in docs if d["cost_usd"] is not None]
    meas, assum = jb.spend(docs)
    n_texts = sum(len(d["uids"]) for d in docs)
    lat = [d["latency_s"] for d in docs if d.get("latency_s") is not None]
    L += ["", "## Cost and latency", "",
          f"- Batches stored: {len(docs)} ({sum(d['status'] == 'failed' for d in docs)} failed); texts judged or attempted: {n_texts}.",
          f"- Measured: ${meas:.4f} over {len(cost)} calls" + (f" (mean ${statistics.mean(cost):.4f}, min ${min(cost):.4f}, max ${max(cost):.4f} per call)" if cost else "")
          + f". Assumed (calls with no usable cost report, counted at the grant of ${sample['meta']['grant_usd']}): ${assum:.4f}. Total counted: ${meas + assum:.4f}.",
          (f"- Cost per judged text: ${(meas + assum) / n_texts:.5f}." if n_texts else "- Cost per judged text: (nothing stored)"),
          (f"- Latency per call: mean {statistics.mean(lat):.1f} s, median {statistics.median(lat):.1f} s, max {max(lat):.1f} s." if lat else "- Latency: (nothing stored)"), ""]
    # flagged list
    flagged = flagged_real(sample, res)
    L += [f"## Flagged real texts: {len(flagged)}", "",
          "Each entry shows the summary as judged, what the judge flagged and its stated reason, and NVE's source text for that item as the judge saw it (the capped texts the "
          "drafting stage was given). Nothing here says the flag is right. A review row for each is in `ST5/review_sheet.csv`.", ""]
    for n, u in enumerate(flagged, 1):
        L += [f"### {n}. {u['uid']}: case `{u['label']['case']}`, run `{u['label']['run']}`, item `{u['sent']['item']}`, {u['sent']['lang']}", "",
              f"- Summary: {cell(u['sent']['text'])}"]
        for f in res[u["uid"]]["flags"]:
            L.append(f"- Judge flagged: [{f['category']}] \"{cell(f['sentence']) or '(no sentence: advice missing)'}\" -- judge's stated reason: {cell(f['reason'])}")
        L.append("- NVE source as the judge saw it:")
        L += [f"  > {cell(t)}" for t in sample["sources"][u["sent"]["source_ref"]]]
        L.append("")
    errs = [u for u in real if er(u)]
    L += ["## Judge errors", "", f"{len(errs)} real texts had a judge error (unreadable or missing answer, or not judged for lack of budget). They are not counted as supported and are not in the sample's flag count."]
    L += [f"- {u['uid']} (case `{u['label']['case']}`): {cell(res[u['uid']]['error'])}" for u in errs[:30]]
    L += ["", "## Limits", "",
          "- Unflagged does not mean correct. In ST4 the judge (prompt v2) missed 17 of 30 injected deleted-advice faults, so omissions in particular are under-counted here; no unflagged text is reviewed.",
          "- One judge model (Haiku), one prompt (v2, written after ST4's controls and fixed before this run), one run per text; no repeat set.",
          "- Development material only: texts of the 38 development cases, from two stored runs of one drafting model, with heavy overlap between cases (the same warning texts recur); the texts are not independent situations.",
          "- Real texts are those the rule checker accepted; faults the rules catch are not in this sample by construction.",
          "- A flag is a pointer for a person, not a finding. Whether it is a real slip is decided only by the reviewers' entries on the review sheet; with one reviewer there is no agreement measure.",
          "- The spike-ins show that the judge flagged injected faults in this run; they do not estimate its miss rate on real slips.", ""]
    return "\n".join(L)


def report(args) -> int:
    sample = json.loads(SAMPLE.read_text("utf-8"))
    MD.write_text(build_report(sample, sha_file(PROTOCOL)), "utf-8", newline="\n")
    res, _ = load_results(sample)
    if sheet_has_entries(SHEET):
        print(f"wrote {jb.rel(MD)}; {jb.rel(SHEET)} already has reviewer entries and was NOT overwritten")
    else:
        write_sheet(SHEET, sheet_rows(sample, res))
        print(f"wrote {jb.rel(MD)} and {jb.rel(SHEET)} ({len(sheet_rows(sample, res))} rows)")
    return 0


# ---------- score ----------
def norm_verdict(v: str) -> str | None:
    v = re.sub(r"[\s_\-]+", " ", (v or "").strip().lower())
    return v if v in VERDICTS else None


def read_sheets() -> list[tuple[Path, list[dict]]]:
    out = []
    for p in [SHEET] + sorted(OUT.glob("review_sheet_*.csv")):
        if p.exists():
            with p.open(encoding="utf-8-sig", newline="") as f:
                out.append((p, list(csv.DictReader(f))))
    return out


def build_score(sample: dict) -> str:
    res, _ = load_results(sample)
    flagged = {u["uid"] for u in flagged_real(sample, res)}
    nj = sum(1 for u in sample["units"] if u["label"]["role"] == "real" and res.get(u["uid"], {}).get("verdict") in judge.VERDICTS)
    entries, bad, unknown = {}, [], []
    for p, rows in read_sheets():
        for r in rows:
            if not (r.get("verdict") or "").strip():
                continue
            who, uid = (r.get("reviewer") or "").strip() or "(no name)", (r.get("uid") or "").strip()
            v = norm_verdict(r["verdict"])
            if v is None:
                bad.append((p.name, uid, who, r["verdict"]))
            elif uid not in flagged:
                unknown.append((p.name, uid, who))
            else:
                entries[(who, uid)] = (v, (r.get("note") or "").strip())
    L = ["# Stress test 5: review scores", ""]
    if not entries and not bad and not unknown:
        return "\n".join(L + ["**Not reviewed yet.** The review sheet(s) have no verdicts, so there is nothing to report.", ""])
    reviewers = sorted({w for w, _ in entries})
    L += ["Computed by `python scripts/judge_sweep.py --score` from the filled review sheet(s) (`ST5/review_sheet*.csv`). The counts are the reviewers' own verdicts; the script decides nothing.", "",
          f"The judge flagged {len(flagged)} of {nj} judged real texts. Only flagged texts were reviewed, so these counts say nothing about real slips among the unflagged texts.", "",
          "| Reviewer | Rows reviewed | real slip | not a slip | unclear | Flagged texts not yet reviewed by this reviewer |", "|---|---|---|---|---|---|"]
    for w in reviewers:
        c = Counter(v for (x, _), (v, _) in entries.items() if x == w)
        L.append(f"| {w} | {sum(c.values())} | {c['real slip']} | {c['not a slip']} | {c['unclear']} | {len(flagged) - sum(c.values())} |")
    if len(reviewers) >= 2:
        L += ["", "### Agreement (texts reviewed by both reviewers of a pair)", "", "| Reviewers | Texts reviewed by both | Same verdict | Different verdict |", "|---|---|---|---|"]
        dis = []
        for i, a in enumerate(reviewers):
            for b in reviewers[i + 1:]:
                both = sorted(u for (w, u) in entries if w == a and (b, u) in entries)
                same = [u for u in both if entries[(a, u)][0] == entries[(b, u)][0]]
                L.append(f"| {a} / {b} | {len(both)} | {len(same)} | {len(both) - len(same)} |")
                dis += [(a, b, u) for u in both if u not in same]
        if dis:
            L += ["", "Disagreements:", ""] + [f"- {u}: {a} {entries[(a, u)][0]}; {b} {entries[(b, u)][0]}" for a, b, u in dis]
        every = [u for u in sorted(flagged) if all((w, u) in entries and entries[(w, u)][0] == "real slip" for w in reviewers)]
        anyone = [u for u in sorted(flagged) if any((w, u) in entries and entries[(w, u)][0] == "real slip" for w in reviewers)]
        L += ["", f"Marked a real slip by every reviewer: {len(every)}" + (f" ({', '.join(every)})" if every else "") + f"; by at least one reviewer: {len(anyone)}" + (f" ({', '.join(anyone)})" if anyone else "") + "."]
    elif reviewers:
        L += ["", "Only one reviewer: no agreement can be computed."]
    if bad:
        L += ["", f"Rows with an unrecognised verdict (not counted; allowed: {', '.join(VERDICTS)}): " + "; ".join(f"{u} by {w} in {p}: \"{v}\"" for p, u, w, v in bad)]
    if unknown:
        L += ["", "Rows whose uid is not a flagged real text (not counted): " + "; ".join(f"{u} by {w} in {p}" for p, u, w in unknown)]
    notes = [(w, u, n) for (w, u), (v, n) in sorted(entries.items(), key=lambda kv: (kv[0][1], kv[0][0])) if n]
    if notes:
        L += ["", "Reviewer notes:", ""] + [f"- {u} ({w}): {cell_(n)}" for w, u, n in notes]
    L += ["", "Limits: see `ST5_real_text_sweep.md`; unflagged texts were not reviewed, so omissions and other misses are not counted here.", ""]
    return "\n".join(L)


def cell_(s: str) -> str:
    return jb.cell(s)


def score(args) -> int:
    sample = json.loads(SAMPLE.read_text("utf-8"))
    text = build_score(sample)
    SCORE_MD.write_text(text, "utf-8", newline="\n")
    print(f"wrote {jb.rel(SCORE_MD)}" + ("; not reviewed yet" if "Not reviewed yet" in text else ""))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    for f in ("plan", "run", "report", "score"):
        g.add_argument("--" + f, action="store_true")
    ap.add_argument("--max-total-usd", type=float)
    ap.add_argument("--max-batches", type=int, help="stop cleanly after this many NEW batches in this invocation")
    ap.add_argument("--timeout", type=float, default=judge.CALL_TIMEOUT_S)
    ap.add_argument("--retry-failed", action="store_true")
    a = ap.parse_args(argv)
    return plan(a) if a.plan else run(a) if a.run else report(a) if a.report else score(a)


if __name__ == "__main__":
    sys.exit(main())
