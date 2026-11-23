"""The advisory meaning judge (src/hazard/judge.py) and its benchmark (scripts/judge_benchmark.py). The model call is faked."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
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
import mutate_checker as mc  # noqa: E402
from hazard import config, draft, judge, pipeline  # noqa: E402
from hazard.normalize import Item  # noqa: E402
from test_cost_accounting import ScriptedCLI  # noqa: E402

BAD = ("du trenger ikke", "there is no need to")  # marks a "faulty" summary for the fake judge


def item(k=0, texts=None):
    return Item(f"{3400 + k}-flood", str(3400 + k), f"Kommune{k}", "flood", 2, [{"date": "2026-10-29", "level": 2}],
                texts if texts is not None else [f"Varsel {k}.", "Hold deg unna elver."])


def units(n, bad=()):
    return [judge.Unit(f"k{i}", item(i), ("Du trenger ikke holde deg unna." if i in bad else "Hold deg unna elver."), "nb") for i in range(n)]


def parse_prompt(prompt):
    return json.loads(prompt.split("<pairs>\n", 1)[1].split("\n</pairs>", 1)[0])


class FakeJudgeCLI:
    """Stands in for `claude -p`: flags a pair whose summary contains a BAD phrase. cost: number, or None for no cost report."""

    def __init__(self, cost=0.005, mangle=None):
        self.calls, self.cost, self.mangle = [], cost, mangle

    def __call__(self, cmd, input, **kw):
        self.calls.append({"budget": float(cmd[cmd.index("--max-budget-usd") + 1]), "prompt": input, "timeout": kw.get("timeout"), "cmd": cmd})
        res = []
        for p in parse_prompt(input)["pairs"]:
            bad = any(b in p["summary"].lower() for b in BAD)
            res.append({"id": p["id"], "verdict": "flag" if bad else "supported",
                        "flags": [{"sentence": p["summary"], "category": "advice_changed_or_missing", "reason": "NVE: Hold deg unna."}] if bad else []})
        env = {"type": "result", "is_error": False, "structured_output": {"results": self.mangle(res) if self.mangle else res},
               "modelUsage": {"claude-haiku-x": {}}}
        if self.cost is not None:
            env["total_cost_usd"] = self.cost
        return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")


def run_units(cli, us, **kw):
    with mock.patch.object(draft.subprocess, "run", cli):
        return judge.judge_units(us, **kw)


class ParseTests(unittest.TestCase):
    def ids(self, n=3):
        return [f"p{i}" for i in range(1, n + 1)]

    def test_good_answers(self):
        got = judge.parse_results([{"id": "p1", "verdict": "supported", "flags": []},
                                   {"id": "p2", "verdict": "flag", "flags": [{"sentence": "x", "category": "not_in_source", "reason": "none"}]}], self.ids(2))
        self.assertEqual(got["p1"]["verdict"], "supported")
        self.assertEqual(got["p2"]["flags"][0]["category"], "not_in_source")

    def test_missing_repeated_and_unreadable_answers_are_judge_errors_never_supported(self):
        bad = [{"id": "p1", "verdict": "supported", "flags": []}, {"id": "p1", "verdict": "supported", "flags": []},  # repeated
               {"id": "p2", "verdict": "maybe", "flags": []},                                                        # invalid verdict
               "not a dict", {"verdict": "supported"}, {"id": 7, "verdict": "supported", "flags": []}]               # no usable id; p3 missing
        got = judge.parse_results(bad, self.ids())
        self.assertEqual([got[i]["verdict"] for i in self.ids()], ["judge_error"] * 3)
        self.assertIn("more than once", got["p1"]["error"])
        self.assertIn("invalid verdict", got["p2"]["error"])
        self.assertIn("missing", got["p3"]["error"])

    def test_partial_answer_keeps_the_good_part(self):
        got = judge.parse_results([{"id": "p2", "verdict": "supported", "flags": []}], self.ids())
        self.assertEqual([got[i]["verdict"] for i in self.ids()], ["judge_error", "supported", "judge_error"])

    def test_malformed_flags(self):
        for flags in ("text", {"a": 1}, [None], [{"category": "other", "reason": "r"}], [{"sentence": 3}]):
            got = judge.parse_results([{"id": "p1", "verdict": "flag", "flags": flags}], ["p1"])
            self.assertEqual(got["p1"]["verdict"], "judge_error", flags)
        self.assertEqual(judge.parse_results([{"id": "p1", "verdict": "flag", "flags": []}], ["p1"])["p1"]["verdict"], "judge_error")
        self.assertEqual(judge.parse_results("garbage", ["p1"])["p1"]["verdict"], "judge_error")
        self.assertEqual(judge.parse_results(None, ["p1"])["p1"]["verdict"], "judge_error")

    def test_contradictory_and_sloppy_answers_are_not_read_as_supported(self):
        got = judge.parse_results([{"id": "p1", "verdict": "Supported", "flags": [{"sentence": "s", "category": "weird", "reason": ""}]},
                                   {"id": "p2", "verdict": "flag", "flags": [{"sentence": "s", "category": "other", "reason": "r"}], "extra": 1}], ["p1", "p2"])
        self.assertEqual(got["p1"]["verdict"], "flag")  # supported + flags: the flags are shown
        self.assertEqual(got["p1"]["flags"][0]["category"], "other")
        self.assertEqual(got["p1"]["flags"][0]["reason"], "(no reason given)")
        self.assertEqual(got["p2"]["verdict"], "flag")

    def test_a_failed_call_gives_judge_errors_and_the_grant_is_assumed(self):
        def junk(cmd, input):
            return subprocess.CompletedProcess(cmd, 1, "not json", "boom")
        res = run_units(ScriptedCLI(junk), units(3))
        self.assertTrue(all(v["verdict"] == "judge_error" for v in res["verdicts"].values()))
        self.assertAlmostEqual(res["cost_assumed_usd"], judge.GRANT_USD)
        self.assertTrue(res["calls"][0]["failed"])

    def test_text_answer_in_a_code_fence_is_read_and_a_plain_refusal_is_an_error(self):
        def fenced(cmd, input):
            ans = {"results": [{"id": "p1", "verdict": "supported", "flags": []}]}
            env = {"type": "result", "is_error": False, "total_cost_usd": 0.004, "result": "Here you are:\n```json\n" + json.dumps(ans) + "\n```"}
            return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")

        def refusal(cmd, input):
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"type": "result", "is_error": False, "result": "I cannot do that."}), "")
        self.assertEqual(run_units(ScriptedCLI(fenced), units(1))["verdicts"]["k0"]["verdict"], "supported")
        self.assertEqual(run_units(ScriptedCLI(refusal), units(1))["verdicts"]["k0"]["verdict"], "judge_error")

    def test_overrun_is_not_rescued_by_the_lenient_reader(self):
        def over(cmd, input):
            env = {"type": "result", "is_error": False, "total_cost_usd": 1.0, "result": json.dumps({"results": [{"id": "p1", "verdict": "supported", "flags": []}]})}
            return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")
        res = run_units(ScriptedCLI(over), units(1))
        self.assertEqual(res["verdicts"]["k0"]["verdict"], "judge_error")
        self.assertAlmostEqual(res["cost_usd"], 1.0)


class BatchTests(unittest.TestCase):
    def test_batches_ids_and_mapping(self):
        cli = FakeJudgeCLI()
        us = units(12, bad={1, 7, 11})
        res = run_units(cli, us, batch_size=5)
        self.assertEqual(len(cli.calls), 3)  # 5 + 5 + 2
        self.assertEqual({k for k, v in res["verdicts"].items() if v["verdict"] == "flag"}, {"k1", "k7", "k11"})
        self.assertEqual(len(res["verdicts"]), 12)
        for c, call in zip(res["calls"], cli.calls):
            self.assertEqual(sorted(c["id_map"]), [f"p{i}" for i in range(1, len(c["keys"]) + 1)])
            self.assertEqual([p["id"] for p in parse_prompt(call["prompt"])["pairs"]], list(c["id_map"]))
            self.assertTrue(all(k not in call["prompt"] for k in c["keys"]))  # the caller's names never reach the model
        self.assertAlmostEqual(res["cost_usd"], 0.015)

    def test_call_uses_the_locked_down_cli_and_the_judge_prompt(self):
        cli = FakeJudgeCLI()
        run_units(cli, units(1))
        cmd = cli.calls[0]["cmd"]
        for flag in draft.LOCKDOWN_FLAGS:
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--system-prompt") + 1], judge.load_prompt())
        self.assertEqual(cli.calls[0]["budget"], judge.GRANT_USD)
        self.assertIn("results", json.loads(cmd[cmd.index("--json-schema") + 1])["properties"])

    def test_identical_sources_are_sent_once_and_long_ones_are_capped(self):
        long = "x" * (config.MAX_SOURCE_TEXT_CHARS + 500)
        a, b, c = item(1), item(2, [long]), item(3)
        a.texts = c.texts = ["same"]
        us = [judge.Unit("a", a, "t1", "nb"), judge.Unit("b", b, "t2", "en"), judge.Unit("c", c, "t3", "nb")]
        payload = parse_prompt(judge.build_prompt(us)[0])
        self.assertEqual(len(payload["sources"]), 2)
        self.assertEqual({p["source_ref"] for p in payload["pairs"][:1] + payload["pairs"][2:]}, {"S1"})
        self.assertEqual(len(payload["sources"]["S2"][0]), config.MAX_SOURCE_TEXT_CHARS)

    def test_budget_hard_stop(self):
        cli = FakeJudgeCLI(cost=0.005)
        res = run_units(cli, units(20), batch_size=5, max_total_usd=0.02)
        # 0 + 0.015 <= 0.02 and 0.005 + 0.015 <= 0.02 are allowed; 0.010 + 0.015 > 0.02 is not
        self.assertEqual(len(cli.calls), 2)
        self.assertIn("total cap", res["stopped"])
        notjudged = [v for v in res["verdicts"].values() if v["verdict"] == "judge_error"]
        self.assertEqual(len(notjudged), 10)
        self.assertTrue(all("not judged" in v["error"] for v in notjudged))
        self.assertLessEqual(res["cost_usd"] + res["cost_assumed_usd"] + judge.GRANT_USD, 0.03 + 1e-9)

    def test_missing_cost_counts_as_the_grant_and_counts_towards_the_stop(self):
        cli = FakeJudgeCLI(cost=None)
        res = run_units(cli, units(20), batch_size=5, max_total_usd=0.05)
        self.assertEqual(len(cli.calls), 3)  # 0.015 x 3 = 0.045; a fourth grant would pass 0.05
        self.assertAlmostEqual(res["cost_assumed_usd"], 0.045)
        self.assertEqual(res["cost_usd"], 0.0)
        for bad in (-0.1, float("nan"), "0.01", True):
            self.assertAlmostEqual(run_units(FakeJudgeCLI(cost=bad), units(1))["cost_assumed_usd"], judge.GRANT_USD, msg=bad)

    def test_timeout_is_a_judge_error_with_the_grant_assumed(self):
        def slow(cmd, input):
            raise subprocess.TimeoutExpired(cmd, 1)
        res = run_units(ScriptedCLI(slow), units(2))
        self.assertEqual({v["verdict"] for v in res["verdicts"].values()}, {"judge_error"})
        self.assertAlmostEqual(res["cost_assumed_usd"], judge.GRANT_USD)

    def test_partial_model_answer_leaves_the_rest_as_errors(self):
        res = run_units(FakeJudgeCLI(mangle=lambda r: r[:2]), units(4), batch_size=4)
        self.assertEqual([res["verdicts"][f"k{i}"]["verdict"] for i in range(4)], ["supported", "supported", "judge_error", "judge_error"])


# ---------- the run folder: judge.json never touches what approve verifies ----------
def draft_run():
    """A real pipeline run with a faked claude drafting backend, in a temp OUT_DIR."""
    return pipeline.run("claude", ROOT / "data" / "fixtures" / "synthetic_orange")


class RunFolderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE)
        self.addCleanup(lambda: (setattr(config, "OUT_DIR", old[0]), setattr(config, "FAILURE_STREAK_FILE", old[1]), setattr(config, "KILL_FILE", old[2])))
        config.OUT_DIR = Path(tmp.name) / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
        config.KILL_FILE = Path(tmp.name) / "KILL"
        with mock.patch.object(draft.subprocess, "run", ScriptedCLI(0.01)):
            self.run_dir = draft_run()

    def hashes(self):
        return {n: pipeline._sha256(self.run_dir / n) for n in pipeline.RUN_FILES}

    def test_judge_json_is_new_separate_and_leaves_every_verified_file_untouched(self):
        before = self.hashes()
        self.assertNotIn("judge.json", pipeline.RUN_FILES)
        with mock.patch.object(draft.subprocess, "run", FakeJudgeCLI(mangle=lambda r: [dict(r[0], verdict="flag", flags=[{"sentence": "s", "category": "not_in_source", "reason": "r"}])] + r[1:])):
            doc = judge.judge_run(self.run_dir)
        self.assertEqual(self.hashes(), before)
        pipeline.verify_run(self.run_dir)  # still passes
        written = json.loads((self.run_dir / "judge.json").read_text("utf-8"))
        self.assertEqual(written["summary"]["units"], 2 * len(json.loads((self.run_dir / "draft.json").read_text("utf-8"))["entries"]))
        self.assertGreaterEqual(doc["summary"]["flag"], 1)
        self.assertIn("advisory", written["advisory"].lower())
        self.assertEqual(written["judged_files_sha256"], json.loads((self.run_dir / "log.json").read_text("utf-8"))["data_sha256"])
        self.assertIn("FLAG", judge.format_report(doc))

    def test_approve_is_unchanged_by_judge_json_and_prints_one_line(self):
        with mock.patch.object(draft.subprocess, "run", FakeJudgeCLI()):
            judge.judge_run(self.run_dir)
        out = StringIO()
        with redirect_stdout(out):
            target = pipeline.approve(self.run_dir, allow_flagged=True)
        self.assertTrue(target.exists())
        self.assertEqual(out.getvalue().strip(), "advisory judge: 0 flags (see judge.json)")
        self.assertEqual(json.loads((self.run_dir / "log.json").read_text("utf-8"))["status"], "approved")

    def test_approve_prints_nothing_without_judge_json_and_survives_a_broken_one(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertIsNone(judge.note_for(self.run_dir))
        (self.run_dir / "judge.json").write_text("{broken", "utf-8")
        self.assertIn("unreadable", judge.note_for(self.run_dir))
        with redirect_stdout(StringIO()):
            pipeline.approve(self.run_dir, allow_flagged=True)  # no gating by the advisory file

    def test_flags_do_not_gate_approval(self):
        with mock.patch.object(draft.subprocess, "run", FakeJudgeCLI(mangle=lambda r: [dict(x, verdict="flag", flags=[{"sentence": "s", "category": "other", "reason": "r"}]) for x in r])):
            doc = judge.judge_run(self.run_dir)
        self.assertEqual(doc["summary"]["flag"], doc["summary"]["units"])
        out = StringIO()
        with redirect_stdout(out):
            pipeline.approve(self.run_dir, allow_flagged=True)
        self.assertIn(f"advisory judge: {doc['summary']['units']} flags", out.getvalue())

    def test_refuses_to_judge_files_that_changed_and_to_overwrite_without_rerun(self):
        with mock.patch.object(draft.subprocess, "run", FakeJudgeCLI()):
            judge.judge_run(self.run_dir)
            with self.assertRaises(pipeline.Halted):
                judge.judge_run(self.run_dir)
            judge.judge_run(self.run_dir, rerun=True)
        (self.run_dir / "draft.json").write_text((self.run_dir / "draft.json").read_text("utf-8") + " ", "utf-8")
        with mock.patch.object(draft.subprocess, "run", FakeJudgeCLI()):
            with self.assertRaises(pipeline.Halted):
                judge.judge_run(self.run_dir, rerun=True)

    def test_template_runs_have_nothing_to_judge(self):
        d = pipeline.run("template", ROOT / "data" / "fixtures" / "synthetic_orange")
        cli = FakeJudgeCLI()
        with mock.patch.object(draft.subprocess, "run", cli):
            self.assertIsNone(judge.judge_run(d))
        self.assertEqual(cli.calls, [])
        self.assertFalse((d / "judge.json").exists())

    def test_judge_command_line(self):
        from hazard import __main__ as cli_main
        out = StringIO()
        with mock.patch.object(draft.subprocess, "run", FakeJudgeCLI()), redirect_stdout(out):
            self.assertEqual(cli_main.main(["judge", str(self.run_dir), "--max-total-usd", "0.05"]), 0)
        self.assertIn("advisory judge", out.getvalue())
        self.assertTrue((self.run_dir / "judge.json").exists())


# ---------- the benchmark ----------
def synthetic_material(n=130):
    """Small stand-in for the stored evaluations: base texts of both languages, with the NVE words the mutators look for."""
    names = [m for m in mc._NAMES if " " not in m and "-" not in m and len(m) > 4][:46]
    bases = {"nb": [], "en": []}
    for l in mc.LANGS:
        for k in range(n):
            name = names[k % len(names)]
            it = Item(f"{3400 + k % len(names)}-flood", str(3400 + k % len(names)), name, "flood", 3, [{"date": "2026-10-29", "level": 3}],
                      ["Kraftig regn gir stor vannføring i elver. Hold deg unna elver. Hold deg oppdatert om flommen."])
            tag = "abcdefghijklmnopqrstuvwxyz"[k % 26] + "abcdefghij"[k // 26]  # letters only: a digit would be an invented number
            nb = (f"Det er varslet flomfare i {name}. Stor vannføring kan gi omfattende flom. Hold deg unna elver og bekker. Hold deg oppdatert. Merk {tag}."
                  if k % 2 else f"Flomfare i {name}. Kraftig regn gir stor vannføring i elver. Unngå områder nær elver. Hold deg oppdatert. Flytt verdier bort fra utsatte steder {tag}.")
            en = (f"A flood warning applies to {name}. Heavy rain may cause large flooding. Keep away from rivers and streams. Stay updated. Note {tag}."
                  if k % 2 else f"Flood danger in {name}. Heavy rain gives high water flow in rivers. Avoid areas near rivers. Stay updated. Move valuables away from exposed places {tag}.")
            text = nb if l == "nb" else en
            b = SimpleNamespace(run="runA" if k % 3 else "runB", case=f"case{k % 7}", attempt="attempt_1.json", entry=0, item=it, lang=l, text=text, other=None, bid=k)
            b.blob = " ".join(it.texts).lower()
            b.digits = mc.digits_of(it)
            bases[l].append(b)
    recs = {}
    for fams, fids in ((mc.FAMILIES, jb.MEANING), (mc.FRESH, jb.LEXICAL)):
        got, _ = mc.evaluate(bases, fids=fids, families=fams)
        for r in got:
            recs.setdefault(r["family"], []).append(r)
    return bases, recs


class BenchmarkSamplerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bases, cls.recs = synthetic_material()
        cls.meta = {"seed": jb.SEED, "batch_size": jb.BATCH, "grant_usd": judge.GRANT_USD, "dev_cases": {}, "base_texts": {l: len(cls.bases[l]) for l in mc.LANGS},
                    "protocol_sha256": "p" * 64, "judge_prompt_sha256": judge.sha256(judge.load_prompt())}
        cls.sample = jb.build_sample(cls.bases, cls.recs, dict(cls.meta))

    def test_deterministic(self):
        again = jb.build_sample(self.bases, self.recs, dict(self.meta))
        self.assertEqual(json.dumps(self.sample, sort_keys=True), json.dumps(again, sort_keys=True))
        shuffled = {f: list(reversed(v)) for f, v in self.recs.items()}  # input order does not matter
        self.assertEqual(json.dumps(jb.build_sample(self.bases, shuffled, dict(self.meta)), sort_keys=True), json.dumps(self.sample, sort_keys=True))

    def test_balanced_and_complete(self):
        c = jb.counts(self.sample)
        for f in jb.MEANING:
            self.assertEqual((c[(f, "nb")], c[(f, "en")]), (15, 15), f)
        for f in jb.LEXICAL:
            self.assertEqual((c[(f, "nb")], c[(f, "en")]), (10, 10), f)
        self.assertEqual((c[("control", "nb")], c[("control", "en")]), (50, 50))
        self.assertEqual(len(self.sample["units"]), 260)
        self.assertNotIn("shortfalls", self.sample["meta"])
        rep = [u for u in self.sample["units"] if u["label"]["repeat"]]
        self.assertEqual((len(rep), sum(u["label"]["role"] == "control" for u in rep), sum(u["sent"]["lang"] == "nb" for u in rep if u["label"]["role"] == "control")), (40, 20, 10))
        self.assertEqual(len({u["label"]["family"] for u in rep if u["label"]["role"] == "mutated"}), 6)

    def test_batches_cover_every_text_once_and_the_repeat_set_once_more(self):
        main = [b for b in self.sample["batches"] if b["phase"] == "main"]
        rep = [b for b in self.sample["batches"] if b["phase"] == "repeat"]
        self.assertEqual((len(main), len(rep)), (52, 8))
        self.assertEqual(sorted(u for b in main for u in b["uids"]), sorted(u["uid"] for u in self.sample["units"]))
        self.assertEqual(sorted(u for b in rep for u in b["uids"]), sorted(u["uid"] for u in self.sample["units"] if u["label"]["repeat"]))
        self.assertTrue(all(len(b["uids"]) <= jb.BATCH for b in self.sample["batches"]))
        self.assertNotEqual([b["uids"] for b in main[:8]], [b["uids"] for b in rep])

    def test_only_accepted_texts_and_each_base_used_once(self):
        for u in self.sample["units"]:
            self.assertFalse(u["label"]["rule_flag"] and u["label"]["family"] in jb.LEXICAL, u["uid"])
        keys = [(u["sent"]["lang"], u["label"]["base"]) for u in self.sample["units"]]
        self.assertEqual(len(keys), len(set(keys)))
        mut_items = {(u["label"]["run"], u["label"]["case"], u["sent"]["item"]) for u in self.sample["units"] if u["label"]["role"] == "mutated"}
        ctl = [(u["label"]["run"], u["label"]["case"], u["sent"]["item"]) for u in self.sample["units"] if u["label"]["role"] == "control"]
        self.assertGreater(sum(k in mut_items for k in ctl), 50)  # controls come from the mutated texts' items as far as possible

    def test_the_model_never_sees_labels(self):
        for b in self.sample["batches"]:
            prompt = jb.prompt_of(self.sample, b)
            payload = parse_prompt(prompt)
            self.assertEqual([p["id"] for p in payload["pairs"]], [f"p{i}" for i in range(1, len(b["uids"]) + 1)])
            self.assertEqual(set(payload["pairs"][0]), {"id", "language", "municipality", "hazard", "source_ref", "summary"})
            for u in (u for u in self.sample["units"] if u["uid"] in b["uids"]):
                self.assertNotIn(u["uid"], prompt)
                self.assertTrue(u["label"]["family"] not in prompt or u["label"]["family"] == "control")

    def test_dev_only_in_the_stored_sample(self):
        if not jb.SAMPLE.exists():
            self.skipTest("run scripts/judge_benchmark.py --plan first")
        sample = json.loads(jb.SAMPLE.read_text("utf-8"))
        self.assertTrue(sample["meta"]["dev_only"])
        for run in {u["label"]["run"] for u in sample["units"]}:
            with zipfile.ZipFile(mc.RESULTS / run / "cases.zip") as z:
                dev = set(mc.dev_cases(z))
            self.assertTrue({u["label"]["case"] for u in sample["units"] if u["label"]["run"] == run} <= dev)
        self.assertEqual(len(sample["units"]), 260)

    def test_read_case_still_refuses_non_dev_cases(self):
        with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(Path(d) / "c.zip", "w") as z:
            z.writestr("cases/h1/case.json", json.dumps({"split": "heldout"}))
            z.writestr("cases/h1/run/items.json", "[]")
            with self.assertRaises(mc.NotDev):
                mc.read_case(z, "h1")


class BenchmarkRunTests(unittest.TestCase):
    """--run is resume-safe and hard-capped; --report reproduces from the stored batches."""

    @classmethod
    def setUpClass(cls):
        cls.bases, cls.recs = synthetic_material()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.patch = mock.patch.multiple(jb, OUT=d / "ST4", SAMPLE=d / "ST4" / "sample.json", BATCHES=d / "ST4" / "batches", MD=d / "report.md", PROTOCOL=d / "protocol.md")
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.env = mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": "haiku"})
        self.env.start()
        self.addCleanup(self.env.stop)
        jb.OUT.mkdir()
        jb.PROTOCOL.write_text("protocol", "utf-8")
        meta = {"seed": jb.SEED, "batch_size": jb.BATCH, "grant_usd": judge.GRANT_USD, "runs": [], "dev_only": True, "dev_cases": {}, "base_texts": {l: len(self.bases[l]) for l in mc.LANGS},
                "families": {f: jb.fam_name(f) for f in jb.MEANING + jb.LEXICAL}, "protocol_sha256": jb.sha_file(jb.PROTOCOL),
                "judge_prompt_sha256": judge.sha256(judge.load_prompt())}
        self.sample = jb.build_sample(self.bases, self.recs, meta)
        jb.SAMPLE.write_text(json.dumps(self.sample, ensure_ascii=False), "utf-8")

    def args(self, **kw):
        return SimpleNamespace(**{"max_total_usd": 1.0, "pilot": None, "timeout": 30, "retry_failed": False, **kw})

    def go(self, cli, **kw):
        out = StringIO()
        with mock.patch.object(draft.subprocess, "run", cli), redirect_stdout(out), redirect_stderr(StringIO()):
            code = jb.run(self.args(**kw))
        return code, out.getvalue()

    def test_pilot_runs_only_the_first_batches_and_resume_does_not_repeat_them(self):
        cli = FakeJudgeCLI(cost=0.006)
        self.assertEqual(self.go(cli, pilot=2)[0], 0)
        self.assertEqual(len(cli.calls), 2)
        self.assertEqual(sorted(p.stem for p in jb.BATCHES.glob("*.json")), ["b01", "b02"])
        first = json.loads((jb.BATCHES / "b01.json").read_text("utf-8"))
        self.assertEqual(first["uids"], self.sample["batches"][0]["uids"])
        self.assertEqual(set(first["verdicts"]), set(first["uids"]))
        self.assertAlmostEqual(first["cost_usd"], 0.006)
        cli2 = FakeJudgeCLI(cost=0.006)
        self.go(cli2, pilot=4)
        self.assertEqual(len(cli2.calls), 2)  # b03 and b04 only
        self.go(cli2, pilot=4)
        self.assertEqual(len(cli2.calls), 2)

    def test_hard_stop_counts_measured_and_assumed_spend_from_stored_batches(self):
        cli = FakeJudgeCLI(cost=None)  # no cost report: every call counts as the grant
        code, out = self.go(cli, max_total_usd=0.05)
        self.assertEqual(len(cli.calls), 3)
        self.assertIn("STOP before b04", out)
        cli2 = FakeJudgeCLI(cost=0.001)
        self.go(cli2, max_total_usd=0.05)  # 0.045 already spent: no call may start
        self.assertEqual(cli2.calls, [])
        self.assertEqual(self.go(FakeJudgeCLI(), max_total_usd=None)[0], 2)

    def test_refuses_without_model_and_after_the_protocol_changed(self):
        with mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": ""}), mock.patch.object(config, "env_value", lambda n: None):
            self.assertEqual(self.go(FakeJudgeCLI())[0], 2)
        jb.PROTOCOL.write_text("edited after planning", "utf-8")
        cli = FakeJudgeCLI()
        self.assertEqual(self.go(cli)[0], 2)
        self.assertEqual(cli.calls, [])

    def test_failed_batches_are_stored_and_retried_only_on_request(self):
        def broken(cmd, input):
            return subprocess.CompletedProcess(cmd, 1, "not json", "boom")
        self.go(ScriptedCLI(broken), pilot=1)
        d = json.loads((jb.BATCHES / "b01.json").read_text("utf-8"))
        self.assertEqual(d["status"], "failed")
        self.assertTrue(all(v["verdict"] == "judge_error" for v in d["verdicts"].values()))
        cli = FakeJudgeCLI()
        self.go(cli, pilot=1)
        self.assertEqual(cli.calls, [])
        self.go(cli, pilot=1, retry_failed=True)
        self.assertEqual(len(cli.calls), 1)
        d = json.loads((jb.BATCHES / "b01.json").read_text("utf-8"))
        self.assertEqual((d["status"], len(d["earlier_calls"])), ("done", 1))
        m, a = jb.spent_so_far()
        self.assertAlmostEqual(a, judge.GRANT_USD)  # the failed attempt stays in the ledger

    def test_report_reproduces_from_stored_batches_and_counts_correctly(self):
        self.go(FakeJudgeCLI(cost=0.005))
        self.assertEqual(len(list(jb.BATCHES.glob("*.json"))), 60)
        r1 = jb.build_report(self.sample, jb.sha_file(jb.PROTOCOL))
        r2 = jb.build_report(json.loads(jb.SAMPLE.read_text("utf-8")), jb.sha_file(jb.PROTOCOL))
        self.assertEqual(r1, r2)
        self.assertNotIn("INCOMPLETE", r1)
        # the fake flags exactly the texts with a negated-advice phrase: N1 (all 30) and nothing among the controls
        by = {u["uid"]: u for u in self.sample["units"]}
        main = jb.load_results(self.sample)[0]
        flagged = {f: sum(main[u]["verdict"] == "flag" for u in by if by[u]["label"]["family"] == f) for f in jb.MEANING + ("control",)}
        self.assertEqual(flagged["N1"], 30)
        self.assertEqual(flagged["control"], 0)
        self.assertIn("| N1 advice negated | 15 / 15 (100%) | 15 / 15 (100%) | 30 / 30 (100%) |", r1)
        self.assertIn("Same verdict in both runs: **40 of 40**", r1)
        self.assertIn("Reviewed by a person", r1)
        self.assertIn("Known failure modes", r1)
        self.assertIn("Measured: $0.3000", r1)
        with redirect_stdout(StringIO()):
            jb.report(self.args())
        self.assertEqual(jb.MD.read_text("utf-8"), r1)

    def test_report_on_a_partial_run_is_marked_incomplete(self):
        self.go(FakeJudgeCLI(cost=0.005), pilot=2)
        r = jb.build_report(self.sample, jb.sha_file(jb.PROTOCOL))
        self.assertIn("INCOMPLETE: 2 of 52 main batches", r)
        self.assertIn("The criterion is not evaluated", r)

    def test_false_flags_on_controls_are_all_listed_with_the_judges_reason_and_an_empty_review_column(self):
        cli = FakeJudgeCLI(cost=0.005)
        orig = cli.__call__

        def flag_all_nb(cmd, input, **kw):
            proc = orig(cmd, input, **kw)
            env = json.loads(proc.stdout)
            pairs = {p["id"]: p for p in parse_prompt(input)["pairs"]}
            for r in env["structured_output"]["results"]:
                if pairs[r["id"]]["language"] == "nb" and r["verdict"] == "supported":
                    r.update(verdict="flag", flags=[{"sentence": "S", "category": "not_in_source", "reason": "stated reason XYZ"}])
            return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")
        self.go(flag_all_nb)
        r = jb.build_report(self.sample, jb.sha_file(jb.PROTOCOL))
        self.assertEqual(r.count("stated reason XYZ | |"), 50)  # all 50 nb controls, each row ends with the empty column
        self.assertIn("50 of 100 judged controls were flagged", r)


class FlagNbCLI(FakeJudgeCLI):
    """v1 stand-in: also flags every Norwegian pair for 'not naming the municipality' (the defect seen in ST4 v1)."""

    def __call__(self, cmd, input, **kw):
        proc = super().__call__(cmd, input, **kw)
        env = json.loads(proc.stdout)
        pairs = {p["id"]: p for p in parse_prompt(input)["pairs"]}
        for r in env["structured_output"]["results"]:
            p = pairs[r["id"]]
            if p["language"] == "nb" and r["verdict"] == "supported":
                r.update(verdict="flag", flags=[{"sentence": "S", "category": "not_in_source", "reason": f"The source names only a region and does not mention {p['municipality']}."}])
        return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")


class VariantTests(unittest.TestCase):
    """--variant v2: the second judge prompt on the same sample, stored apart; v1 stays exactly as it was."""

    @classmethod
    def setUpClass(cls):
        cls.bases, cls.recs = synthetic_material()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        p = mock.patch.multiple(jb, OUT=d / "ST4", SAMPLE=d / "ST4" / "sample.json", V1_BATCHES=d / "ST4" / "batches", V2_BATCHES=d / "ST4" / "v2" / "batches",
                                MD_V1=d / "v1.md", MD_V2=d / "v2.md", PLAN_V2=d / "ST4" / "v2" / "plan.json", PROTOCOL=d / "protocol.md",
                                VARIANT="v1", PROMPT=jb.PROMPT_V1, BATCHES=d / "ST4" / "batches", MD=d / "v1.md")  # the active ones are restored on stop
        p.start()
        self.addCleanup(p.stop)
        env = mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": "haiku"})
        env.start()
        self.addCleanup(env.stop)
        jb.OUT.mkdir()
        jb.PROTOCOL.write_bytes(b"protocol body" + jb.AMEND + b"(none)\n")
        meta = {"seed": jb.SEED, "batch_size": jb.BATCH, "grant_usd": judge.GRANT_USD, "runs": [], "dev_only": True, "dev_cases": {}, "base_texts": {l: len(self.bases[l]) for l in mc.LANGS},
                "families": {f: jb.fam_name(f) for f in jb.MEANING + jb.LEXICAL}, "protocol_sha256": jb.protocol_v1_sha(),
                "judge_prompt_sha256": judge.sha256(judge.load_prompt(jb.PROMPT_V1))}
        self.sample = jb.build_sample(self.bases, self.recs, meta)
        jb.SAMPLE.write_text(json.dumps(self.sample, ensure_ascii=False), "utf-8")

    def go(self, cli, variant, **kw):
        jb.set_variant(variant)
        out = StringIO()
        with mock.patch.object(draft.subprocess, "run", cli), redirect_stdout(out), redirect_stderr(StringIO()):
            code = jb.run(SimpleNamespace(**{"max_total_usd": 1.0, "pilot": None, "timeout": 30, "retry_failed": False, **kw}))
        return code, out.getvalue()

    def amend_and_plan(self):
        jb.PROTOCOL.write_bytes(b"protocol body" + jb.AMEND + b"Amendment 1: v2.\n")
        jb.PLAN_V2.parent.mkdir(parents=True, exist_ok=True)
        jb.PLAN_V2.write_text(json.dumps({"protocol_sha256": jb.sha_file(jb.PROTOCOL), "judge_prompt_sha256": judge.sha256(judge.load_prompt(jb.PROMPT_V2))}), "utf-8")

    def test_v2_prompt_is_v1_plus_exactly_one_rule(self):
        v1, v2 = judge.load_prompt(jb.PROMPT_V1).splitlines(), judge.load_prompt(jb.PROMPT_V2).splitlines()
        self.assertEqual([x for x in v2 if x not in v1][0][:2], "8.")
        self.assertEqual(len([x for x in v2 if x not in v1]), 1)
        self.assertEqual([x for x in v1 if x not in v2], [])
        self.assertEqual([x for x in v2 if x in v1], v1)  # nothing reordered or reworded
        added = [x for x in v2 if x not in v1][0]
        for phrase in ("structured warning data", "supported", "DIFFERENT"):
            self.assertIn(phrase, added)
        self.assertEqual(judge.load_prompt(), judge.load_prompt(jb.PROMPT_V1))  # the default (and the pipeline's `judge`) stays v1

    def test_pipeline_judge_keeps_using_v1(self):
        import inspect
        self.assertIsNone(inspect.signature(judge.judge_run).parameters["prompt_file"].default)
        cli = FakeJudgeCLI()
        run_units(cli, units(1))
        cmd = cli.calls[0]["cmd"]
        self.assertEqual(cmd[cmd.index("--system-prompt") + 1], judge.load_prompt(jb.PROMPT_V1))

    def test_protocol_sha_of_the_v1_run_survives_an_amendment(self):
        before = jb.protocol_v1_sha()
        self.assertEqual(before, jb.sha_file(jb.PROTOCOL))
        self.amend_and_plan()
        self.assertEqual(jb.protocol_v1_sha(), before)
        self.assertNotEqual(jb.sha_file(jb.PROTOCOL), before)
        jb.PROTOCOL.write_bytes(b"protocol BODY EDITED" + jb.AMEND + b"(none)\n")
        self.assertNotEqual(jb.protocol_v1_sha(), before)

    def test_v1_paths_and_report_are_unchanged_by_the_amendment(self):
        self.assertEqual(self.go(FlagNbCLI(cost=0.002), "v1")[0], 0)
        self.assertEqual(len(list(jb.V1_BATCHES.glob("*.json"))), 60)
        jb.set_variant("v1")
        self.assertEqual((jb.VARIANT, jb.BATCHES, jb.MD, jb.PROMPT), ("v1", jb.V1_BATCHES, jb.MD_V1, jb.PROMPT_V1))
        r_before = jb.build_report(self.sample, jb.protocol_v1_sha())
        self.amend_and_plan()
        with redirect_stdout(StringIO()):
            jb.report(SimpleNamespace())
        self.assertEqual(jb.MD_V1.read_text("utf-8"), r_before)  # byte-identical although the protocol file now has an amendment
        cli = FakeJudgeCLI()
        self.assertEqual(self.go(cli, "v1")[0], 0)  # still resumable: nothing left to call
        self.assertEqual(cli.calls, [])

    def test_the_committed_v1_report_reproduces_exactly(self):
        committed = ROOT / "logs" / "stress" / "ST4_meaning_judge.md"
        if not committed.exists() or not (ROOT / "logs" / "stress" / "ST4" / "batches" / "b01.json").exists():
            self.skipTest("v1 results not present")
        real = json.loads((ROOT / "logs" / "stress" / "ST4" / "sample.json").read_text("utf-8"))
        with mock.patch.multiple(jb, BATCHES=ROOT / "logs" / "stress" / "ST4" / "batches", PROTOCOL=ROOT / "logs" / "stress" / "ST4_protocol.md"):
            text = jb.build_report(real, jb.protocol_v1_sha())
        self.assertEqual(hashlib_sha(text.encode("utf-8")), hashlib_sha(committed.read_bytes()))
        self.assertEqual(hashlib_sha(text.encode("utf-8")), "bc349f28519dd9c5bf927e3a3a267578f2b07588fce162c7c99626202fce5474")

    def test_v2_needs_its_plan_and_stops_when_the_protocol_or_prompt_changed_after_it(self):
        cli = FakeJudgeCLI()
        self.assertEqual(self.go(cli, "v2")[0], 2)  # no plan.json yet
        self.amend_and_plan()
        jb.PROTOCOL.write_bytes(jb.PROTOCOL.read_bytes() + b"edited later\n")
        self.assertEqual(self.go(cli, "v2")[0], 2)
        self.assertEqual(cli.calls, [])

    def test_v2_uses_the_v2_prompt_and_its_own_folder_and_the_same_batches(self):
        self.go(FlagNbCLI(cost=0.002), "v1")
        v1_files = {p.name: p.read_bytes() for p in jb.V1_BATCHES.glob("*.json")}
        self.amend_and_plan()
        cli = FakeJudgeCLI(cost=0.002)
        self.assertEqual(self.go(cli, "v2")[0], 0)
        cmd = cli.calls[0]["cmd"]
        self.assertEqual(cmd[cmd.index("--system-prompt") + 1], judge.load_prompt(jb.PROMPT_V2))
        self.assertEqual(len(cli.calls), 60)
        self.assertEqual({p.name: p.read_bytes() for p in jb.V1_BATCHES.glob("*.json")}, v1_files)  # v1 batches untouched
        for b in self.sample["batches"]:
            d1, d2 = (json.loads((x / f"{b['id']}.json").read_text("utf-8")) for x in (jb.V1_BATCHES, jb.V2_BATCHES))
            self.assertEqual(d1["uids"], d2["uids"])
            self.assertEqual(d1["call"]["prompt"], d2["call"]["prompt"])  # same user prompt: only the system prompt differs
            self.assertNotEqual(d1["system_sha256"], d2["system_sha256"])
            self.assertEqual(d2["system_sha256"], judge.sha256(judge.load_prompt(jb.PROMPT_V2)))

    def test_v2_report_compares_with_v1_and_lists_the_changes(self):
        self.go(FlagNbCLI(cost=0.002), "v1")
        self.amend_and_plan()
        self.go(FakeJudgeCLI(cost=0.003), "v2")
        jb.set_variant("v2")
        with redirect_stdout(StringIO()):
            jb.report(SimpleNamespace())
        r = jb.MD_V2.read_text("utf-8")
        self.assertEqual(r, jb.report_v2(self.sample))  # reproducible
        self.assertIn("## v1 to v2", r)
        self.assertIn("**v2 was written after seeing v1's control flags", r)
        self.assertIn("> 8. The `municipality` and `hazard`", r)
        n_nb_ctl = 50
        self.assertIn(f"| v1 | {n_nb_ctl} | {n_nb_ctl} | {n_nb_ctl} | 0 | {n_nb_ctl} | {n_nb_ctl} | {n_nb_ctl} |", r)
        self.assertIn("| v2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |", r)
        nb_flagged_v1_only = sum(1 for u in self.sample["units"] if u["sent"]["lang"] == "nb" and not any(b in u["sent"]["text"].lower() for b in BAD))
        self.assertIn(f"### Flagged in v1, supported in v2: {nb_flagged_v1_only} texts", r)
        self.assertIn("### Supported in v1, flagged in v2: 0 texts", r)
        self.assertEqual(r.count("**criterion NOT met**"), 2)  # N2 to N4 are not flagged by the fake in either run
        self.assertIn("Reviewed by a person", r)
        self.assertIn("| Controls (unmutated) | 50 / 100 (50%) | 0 / 100 (0%) |", r)
        self.assertIn("Same verdict in both runs: **40 of 40**", r)
        self.assertIn("Measured: $0.1800", r)  # v2's own cost: 60 x 0.003
        self.assertIn("v1: measured $0.1200", r)

    def test_own_place_rule(self):
        sample = self.sample
        ctl = [u for u in sample["units"] if u["label"]["role"] == "control"][:3]
        mun = ctl[0]["sent"]["municipality"]
        main = {ctl[0]["uid"]: {"verdict": "flag", "flags": [{"sentence": "s", "category": "not_in_source", "reason": f"The source does not mention {mun}."}]},
                ctl[1]["uid"]: {"verdict": "flag", "flags": [{"sentence": "s", "category": "other", "reason": "The source never mentions the flood hazard here."}]},
                ctl[2]["uid"]: {"verdict": "flag", "flags": [{"sentence": "s", "category": "advice_changed_or_missing", "reason": "No advice at all."}]}}
        o = jb.own_place(sample, main)
        self.assertEqual((o["texts"], o["flags"], o["flags_M"], o["texts_only_own"]), (3, 3, 1, 1 + (1 if ctl[1]["sent"]["hazard"] == "flood" else 0)))
        self.assertEqual(o["flags_H"], 1 if ctl[1]["sent"]["hazard"] == "flood" else 0)


def hashlib_sha(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()


if __name__ == "__main__":
    unittest.main()
