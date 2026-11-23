"""ST5: the sweep of the advisory judge over real, unchanged AI summaries (scripts/judge_sweep.py). The model call is faked."""
import csv
import hashlib
import json
import os
import string
import sys
import tempfile
import unittest
import zipfile
import zlib
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import judge_benchmark as jb  # noqa: E402
import judge_sweep as sw  # noqa: E402
import mutate_checker as mc  # noqa: E402
from hazard import draft, judge  # noqa: E402
from hazard.normalize import Item  # noqa: E402
from test_judge import FakeJudgeCLI, parse_prompt  # noqa: E402

V1_SHA = "bc349f28519dd9c5bf927e3a3a267578f2b07588fce162c7c99626202fce5474"
V2_SHA = "7b069c541d632217025220673f98d985361d128e6df6bd9280825f605ca13bc5"


def synth(n=330, cases=12):
    """Stand-in for the stored evaluations: n distinct base texts per language over `cases` cases, in two runs."""
    names = [m for m in mc._NAMES if " " not in m and "-" not in m and len(m) > 4][:30]
    bases = {"nb": [], "en": []}
    for l in mc.LANGS:
        for k in range(n):
            name = names[k % len(names)]
            it = Item(f"{3400 + k % len(names)}-flood", str(3400 + k % len(names)), name, "flood", 3, [{"date": "2026-10-29", "level": 3}],
                      ["Kraftig regn gir stor vannføring i elver. Hold deg unna elver. Hold deg oppdatert om flommen."])
            tag = string.ascii_lowercase[k % 26] + string.ascii_lowercase[k // 26]  # letters only: a digit would be an invented number
            nb = (f"Det er varslet flomfare i {name}. Stor vannføring kan gi omfattende flom. Hold deg unna elver og bekker. Hold deg oppdatert. Merk {tag}."
                  if k % 2 else f"Flomfare i {name}. Kraftig regn gir stor vannføring i elver. Unngå områder nær elver. Hold deg oppdatert. Flytt verdier bort fra utsatte steder {tag}.")
            en = (f"A flood warning applies to {name}. Heavy rain may cause large flooding. Keep away from rivers and streams. Stay updated. Note {tag}."
                  if k % 2 else f"Flood danger in {name}. Heavy rain gives high water flow in rivers. Avoid areas near rivers. Stay updated. Move valuables away from exposed places {tag}.")
            b = SimpleNamespace(run="runA" if k % 3 else "runB", case=f"case{k % cases}", attempt="attempt_1.json", entry=0, item=it, lang=l,
                                text=nb if l == "nb" else en, other=None, bid=k)
            b.blob = " ".join(it.texts).lower()
            b.digits = mc.digits_of(it)
            bases[l].append(b)
    recs = {}
    got, _ = mc.evaluate(bases, fids=sw.SPIKE_FAMS, families=mc.FAMILIES)
    for r in got:
        recs.setdefault(r["family"], []).append(r)
    return bases, recs


class SamplerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bases, cls.recs = synth()
        cls.used4 = {(l, b.text) for l in mc.LANGS for b in cls.bases[l][::7]}  # a stand-in for the ST4 sample's bases
        cls.sample = sw.build_sample(cls.bases, cls.recs, cls.used4, {"seed": sw.SEED})

    def test_deterministic_and_independent_of_input_order(self):
        again = sw.build_sample(self.bases, self.recs, set(self.used4), {"seed": sw.SEED})
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(self.sample, sort_keys=True))
        rev = {f: list(reversed(v)) for f, v in self.recs.items()}
        self.assertEqual(json.dumps(sw.build_sample(self.bases, rev, set(self.used4), {"seed": sw.SEED}), sort_keys=True), json.dumps(self.sample, sort_keys=True))

    def test_balanced_by_language_and_spike_composition(self):
        real = [u for u in self.sample["units"] if u["label"]["role"] == "real"]
        spikes = [u for u in self.sample["units"] if u["label"]["role"] == "spike"]
        self.assertEqual((len(real), sum(u["sent"]["lang"] == "nb" for u in real)), (500, 250))
        self.assertEqual(len(spikes), 20)
        for fid in sw.SPIKE_FAMS:
            for l in mc.LANGS:
                self.assertEqual(sum(u["label"]["family"] == fid and u["sent"]["lang"] == l for u in spikes), 5)
        self.assertNotIn("shortfalls", self.sample["meta"])
        self.assertEqual(len(self.sample["batches"]), 104)
        self.assertEqual(sorted(x for b in self.sample["batches"] for x in b["uids"]), sorted(u["uid"] for u in self.sample["units"]))

    def test_disjoint_from_st4_and_spikes_disjoint_from_the_real_texts(self):
        keys = [(u["sent"]["lang"], u["label"]["base"]) for u in self.sample["units"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertFalse(set(keys) & self.used4)
        sw.check_sample(self.sample, self.used4)
        with self.assertRaises(AssertionError):
            sw.check_sample(self.sample, self.used4 | {keys[0]})

    def test_spread_over_cases(self):
        per = {}
        for u in self.sample["units"]:
            if u["label"]["role"] == "real":
                per[u["label"]["case"]] = per.get(u["label"]["case"], 0) + 1
        self.assertEqual(len(per), 12)
        self.assertLessEqual(max(per.values()) - min(per.values()), 2)
        self.assertEqual(sum(per.values()), 500)

    def test_spike_ins_are_hidden_from_the_model(self):
        spikes = [u for u in self.sample["units"] if u["label"]["role"] == "spike"]
        self.assertTrue(all(u["label"]["edit"] for u in spikes))
        for b in self.sample["batches"]:
            prompt = jb.prompt_of(self.sample, b)
            payload = parse_prompt(prompt)
            self.assertEqual(set(payload["pairs"][0]), {"id", "language", "municipality", "hazard", "source_ref", "summary"})
            for u in self.sample["units"]:
                if u["uid"] in b["uids"]:
                    self.assertNotIn(u["uid"], prompt)
        self.assertEqual(set(self.sample["units"][0]["sent"]), {"lang", "text", "municipality", "hazard", "item", "municipality_id", "max_level", "source_ref"})

    def test_the_stored_sample_is_dev_only_and_disjoint_from_the_stored_st4_sample(self):
        if not sw.SAMPLE.exists() or not sw.ST4_SAMPLE.exists():
            self.skipTest("run scripts/judge_sweep.py --plan first")
        s5 = json.loads(sw.SAMPLE.read_text("utf-8"))
        s4 = json.loads(sw.ST4_SAMPLE.read_text("utf-8"))
        self.assertTrue(s5["meta"]["dev_only"])
        for run in {u["label"]["run"] for u in s5["units"]}:
            with zipfile.ZipFile(mc.RESULTS / run / "cases.zip") as z:
                dev = set(mc.dev_cases(z))
            self.assertTrue({u["label"]["case"] for u in s5["units"] if u["label"]["run"] == run} <= dev)
        keys5 = {(u["sent"]["lang"], u["label"]["base"]) for u in s5["units"]}
        self.assertFalse(keys5 & sw.st4_used(s4))
        self.assertEqual((len(s5["units"]), len(s5["batches"])), (520, 104))
        self.assertEqual(sum(u["label"]["role"] == "real" and u["sent"]["lang"] == "nb" for u in s5["units"]), 250)


def crc_flagger(text: str) -> bool:
    return zlib.crc32(text.encode("utf-8")) % 5 == 0


class FlagSomeCLI(FakeJudgeCLI):
    """Flags the BAD-phrase pairs (the injected N1 spike-ins) and every real pair whose summary hashes to 0 mod 5."""

    def __call__(self, cmd, input, **kw):
        proc = super().__call__(cmd, input, **kw)
        env = json.loads(proc.stdout)
        pairs = {p["id"]: p for p in parse_prompt(input)["pairs"]}
        for r in env["structured_output"]["results"]:
            if r["verdict"] == "supported" and crc_flagger(pairs[r["id"]]["summary"]):
                r.update(verdict="flag", flags=[{"sentence": "Hold deg oppdatert.", "category": "not_in_source", "reason": "No such statement in the source."}])
        return type(proc)(cmd, 0, json.dumps(env), "")


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bases, cls.recs = synth()
        cls.used4 = {(l, b.text) for l in mc.LANGS for b in cls.bases[l][::7]}
        cls.sample = sw.build_sample(cls.bases, cls.recs, cls.used4, {"seed": sw.SEED, "batch_size": sw.BATCH, "grant_usd": judge.GRANT_USD, "dev_only": True,
                                                                     "dev_cases": {"r": 1}, "base_texts": {"nb": 330, "en": 330}, "st4_base_texts_excluded": len(cls.used4)})

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        p = mock.patch.multiple(sw, OUT=d / "ST5", SAMPLE=d / "ST5" / "sample.json", PLAN=d / "ST5" / "plan.json", BATCHES=d / "ST5" / "batches",
                                SHEET=d / "ST5" / "review_sheet.csv", MD=d / "report.md", SCORE_MD=d / "score.md", PROTOCOL=d / "protocol.md")
        p.start()
        self.addCleanup(p.stop)
        env = mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": "haiku"})
        env.start()
        self.addCleanup(env.stop)
        sw.OUT.mkdir()
        sw.PROTOCOL.write_text("protocol", "utf-8")
        text = json.dumps(self.sample, ensure_ascii=False, indent=1)
        sw.SAMPLE.write_text(text, "utf-8", newline="\n")
        sw.PLAN.write_text(json.dumps({"protocol_sha256": sw.sha_file(sw.PROTOCOL), "judge_prompt_sha256": judge.sha256(judge.load_prompt(sw.PROMPT)),
                                       "sample_json_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}), "utf-8")

    def go(self, cli, **kw):
        out = StringIO()
        args = SimpleNamespace(**{"max_total_usd": 5.0, "max_batches": None, "timeout": 30, "retry_failed": False, **kw})
        with mock.patch.object(draft.subprocess, "run", cli), redirect_stdout(out), redirect_stderr(StringIO()):
            code = sw.run(args)
        return code, out.getvalue()

    def test_max_batches_stops_cleanly_and_resumes_without_rerunning(self):
        cli = FakeJudgeCLI(cost=0.002)
        code, out = self.go(cli, max_batches=3)
        self.assertEqual((code, len(cli.calls)), (0, 3))
        self.assertIn("--max-batches", out)
        self.assertEqual(sorted(p.stem for p in sw.BATCHES.glob("*.json")), ["s001", "s002", "s003"])
        first = (sw.BATCHES / "s001.json").read_bytes()
        cli2 = FakeJudgeCLI(cost=0.002)
        self.go(cli2, max_batches=2)
        self.assertEqual(len(cli2.calls), 2)  # s004 and s005 only
        self.assertEqual((sw.BATCHES / "s001.json").read_bytes(), first)
        cli3 = FakeJudgeCLI(cost=0.002)
        self.go(cli3)
        self.assertEqual(len(cli3.calls), 104 - 5)
        cli4 = FakeJudgeCLI()
        self.go(cli4)
        self.assertEqual(cli4.calls, [])
        d = json.loads((sw.BATCHES / "s001.json").read_text("utf-8"))
        self.assertEqual(d["protocol_sha256"], sw.sha_file(sw.PROTOCOL))
        self.assertEqual(d["system_sha256"], judge.sha256(judge.load_prompt(jb.PROMPT_V2)))  # prompt v2, not v1

    def test_total_cap_and_refusals(self):
        cli = FakeJudgeCLI(cost=None)  # no cost report: every call counts as the grant
        self.go(cli, max_total_usd=0.05)
        self.assertEqual(len(cli.calls), 3)
        self.assertEqual(self.go(FakeJudgeCLI(), max_total_usd=None)[0], 2)
        sw.PROTOCOL.write_text("edited", "utf-8")
        cli2 = FakeJudgeCLI()
        self.assertEqual(self.go(cli2)[0], 2)
        self.assertEqual(cli2.calls, [])

    def run_all(self, cli=None):
        self.go(cli or FlagSomeCLI(cost=0.002))

    def test_report_writes_the_sheet_and_the_list_without_deciding(self):
        self.run_all()
        res, _ = sw.load_results(self.sample)
        flagged = sw.flagged_real(self.sample, res)
        self.assertGreater(len(flagged), 20)
        with redirect_stdout(StringIO()):
            sw.report(SimpleNamespace())
        with sw.SHEET.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), len(flagged))
        self.assertEqual(list(rows[0]), list(sw.SHEET_COLS))
        self.assertTrue(all(not r["reviewer"] and not r["verdict"] and not r["note"] for r in rows))
        spike_uids = {u["uid"] for u in self.sample["units"] if u["label"]["role"] == "spike"}
        self.assertFalse(spike_uids & {r["uid"] for r in rows})  # spike-ins are never in the sheet
        self.assertTrue(all(r["flagged_sentences"] and r["judge_reasons"] and r["summary"] for r in rows))
        r = sw.MD.read_text("utf-8")
        self.assertIn("It does not say whether any flag is a real slip", r)
        self.assertIn(f"**{len(flagged)} of 500** judged real texts", r)
        self.assertRegex(r, r"\*\*\d+ of 20 flagged\*\*")
        self.assertIn(f"## Flagged real texts: {len(flagged)}", r)
        self.assertIn("NVE source as the judge saw it", r)
        self.assertIn("missed 17 of 30", r)
        self.assertNotIn("INCOMPLETE", r)
        self.assertEqual(r, sw.build_report(self.sample, sw.sha_file(sw.PROTOCOL)))  # reproducible from the stored batches
        nb_flag = sum(1 for u in flagged if u["sent"]["lang"] == "nb")
        self.assertIn(f"| flagged | {nb_flag} | {len(flagged) - nb_flag} | {len(flagged)} |", r)

    def test_report_on_a_partial_run_is_marked_and_a_filled_sheet_is_not_overwritten(self):
        self.go(FlagSomeCLI(cost=0.002), max_batches=10)
        with redirect_stdout(StringIO()):
            sw.report(SimpleNamespace())
        self.assertIn("INCOMPLETE: 10 of 104 batches", sw.MD.read_text("utf-8"))
        text = sw.SHEET.read_text("utf-8-sig")
        rows = list(csv.DictReader(StringIO(text)))
        rows[0]["reviewer"], rows[0]["verdict"] = "Ann", "real slip"
        sw.write_sheet(sw.SHEET, rows)
        before = sw.SHEET.read_bytes()
        out = StringIO()
        with redirect_stdout(out):
            sw.report(SimpleNamespace())
        self.assertEqual(sw.SHEET.read_bytes(), before)
        self.assertIn("NOT overwritten", out.getvalue())

    def test_score_with_an_empty_sheet_says_not_reviewed_yet_and_nothing_else(self):
        self.run_all()
        with redirect_stdout(StringIO()):
            sw.report(SimpleNamespace())
            sw.score(SimpleNamespace())
        s = sw.SCORE_MD.read_text("utf-8")
        self.assertIn("Not reviewed yet", s)
        self.assertNotIn("real slip", s)
        self.assertNotIn("Reviewer", s)
        self.assertEqual(len(s.strip().splitlines()), 3)

    def test_score_counts_per_reviewer_and_agreement(self):
        self.run_all()
        with redirect_stdout(StringIO()):
            sw.report(SimpleNamespace())
        with sw.SHEET.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        ann = [dict(r, reviewer="Ann", verdict=("real slip" if i % 3 == 0 else "not a slip")) for i, r in enumerate(rows)]
        bob = [dict(r, reviewer="Bob", verdict=("Real_slip" if i % 3 == 0 else ("unclear" if i == 1 else "not a slip"))) for i, r in enumerate(rows[:12])]
        bob.append(dict(rows[12], reviewer="Bob", verdict="maybe"))
        bob.append(dict(rows[13], uid="v999", reviewer="Bob", verdict="unclear"))
        sw.write_sheet(sw.SHEET, ann)
        sw.write_sheet(sw.OUT / "review_sheet_bob.csv", bob)
        with redirect_stdout(StringIO()):
            sw.score(SimpleNamespace())
        s = sw.SCORE_MD.read_text("utf-8")
        n = len(rows)
        self.assertIn(f"| Ann | {n} | {sum(i % 3 == 0 for i in range(n))} | {n - sum(i % 3 == 0 for i in range(n))} | 0 | 0 |", s)
        self.assertIn("| Bob | 12 | 4 | 7 | 1 |", s)
        self.assertIn("| Ann / Bob | 12 | 11 | 1 |", s)
        self.assertIn('unrecognised verdict', s)
        self.assertIn("not a flagged real text", s)
        self.assertNotIn("Not reviewed yet", s)
        self.assertIn("Marked a real slip by every reviewer: 4", s)


class St4Unchanged(unittest.TestCase):
    """ST5 adds files only: the committed ST4 reports must still reproduce byte for byte."""

    def setUp(self):
        self.ok = all(p.exists() for p in (jb.SAMPLE, jb.MD_V1, jb.MD_V2, jb.V1_BATCHES / "b01.json", jb.V2_BATCHES / "b01.json"))
        if not self.ok:
            self.skipTest("ST4 results not present")
        self.real = json.loads(jb.SAMPLE.read_text("utf-8"))

    def test_v1_report_reproduces_exactly(self):
        text = jb.build_report(self.real, jb.protocol_v1_sha())
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), hashlib.sha256(jb.MD_V1.read_bytes()).hexdigest())
        self.assertEqual(hashlib.sha256(jb.MD_V1.read_bytes()).hexdigest(), V1_SHA)

    def test_v2_report_reproduces_exactly(self):
        with mock.patch.multiple(jb, VARIANT="v2", PROMPT=jb.PROMPT_V2, BATCHES=jb.V2_BATCHES, MD=jb.MD_V2):
            text = jb.report_v2(self.real)
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), hashlib.sha256(jb.MD_V2.read_bytes()).hexdigest())
        self.assertEqual(hashlib.sha256(jb.MD_V2.read_bytes()).hexdigest(), V2_SHA)

    def test_the_sweep_does_not_touch_st4_paths(self):
        for name in ("OUT", "SAMPLE", "PLAN", "BATCHES", "SHEET", "MD", "SCORE_MD", "PROTOCOL"):
            self.assertIn("ST5", getattr(sw, name).as_posix())
        self.assertEqual(sw.PROMPT, jb.PROMPT_V2)


if __name__ == "__main__":
    unittest.main()
