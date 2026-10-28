import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from hazard import config, draft, pipeline  # noqa: E402
from test_draft_chunks import items  # noqa: E402

MISSING = object()
NB = {"flood": "flom", "landslide": "jordskred"}


class ScriptedCLI:
    """One scripted answer per call: a cost (number, MISSING, nan, ...), or a callable returning a CompletedProcess."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, cmd, input, **kw):
        self.calls.append({"budget": float(cmd[cmd.index("--max-budget-usd") + 1]), "prompt": input,
                           "timeout": kw.get("timeout")})
        a = self.answers[len(self.calls) - 1]
        if callable(a):
            return a(cmd, input)
        got = draft.expand_payload(json.loads(input.split("<items>\n", 1)[1].split("\n</items>", 1)[0]))
        entries = [{"id": i["id"], "municipality_id": i["municipality_id"], "hazard": i["hazard"],
                    "max_level": i["max_level"], "text_nb": f"{i['municipality_name']}: NVE varsler fare for {NB[i['hazard']]}.",
                    "text_en": f"{i['municipality_name']}: NVE has issued a {i['hazard']} warning."} for i in got]
        env = {"type": "result", "is_error": False, "structured_output": {"entries": entries}}
        if a is not MISSING:
            env["total_cost_usd"] = a
        return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")


def run(cli, n=30, budget=0.20):
    with mock.patch.object(draft.subprocess, "run", cli):
        return draft.draft_claude(items(n), budget=budget)


def fails(cli, n=30, budget=0.20):
    with mock.patch.object(draft.subprocess, "run", cli):
        with unittest.TestCase().assertRaises(draft.DraftError) as cm:
            draft.draft_claude(items(n), budget=budget)
    return cm.exception


class CostAccountingTests(unittest.TestCase):
    """F19 (second external review): a cost the CLI does not report usably is never treated as free."""

    def test_missing_success_cost_is_counted_at_its_grant(self):
        cli = ScriptedCLI(MISSING, MISSING)
        d = run(cli)
        self.assertEqual([c["budget"] for c in cli.calls], [0.10, 0.10])  # before: 0.10 then 0.20
        self.assertEqual(d["cost_usd"], 0.0)
        self.assertAlmostEqual(d["cost_assumed_usd"], 0.20)

    def test_negative_nan_and_infinite_costs_are_not_credit(self):
        for bad in (-0.10, float("nan"), float("inf"), "0.05", True):
            cli = ScriptedCLI(bad, 0.01)
            d = run(cli)
            self.assertEqual(cli.calls[1]["budget"], 0.10, bad)  # before: -0.10 gave the second chunk 0.30
            self.assertAlmostEqual(d["cost_assumed_usd"], 0.10, msg=bad)
            self.assertAlmostEqual(d["cost_usd"], 0.01, msg=bad)

    def test_reported_overrun_stops_and_is_recorded(self):
        e = fails(ScriptedCLI(0.31), n=1, budget=0.25)
        self.assertIn("exceeds the granted", str(e))
        self.assertAlmostEqual(e.cost_usd, 0.31)  # the real spend stays visible
        self.assertTrue(e.calls[0]["overrun"])

    def test_later_unknown_failure_keeps_known_spend_separate(self):
        def broken(cmd, input):
            return subprocess.CompletedProcess(cmd, 1, "not json", "boom")
        e = fails(ScriptedCLI(0.03, broken))
        self.assertAlmostEqual(e.cost_usd, 0.03)
        self.assertAlmostEqual(e.assumed_usd, 0.17)  # the last chunk's grant: 0.20 - 0.03

    def test_nonzero_exit_with_json_and_cost(self):
        def err(cmd, input):
            env = {"type": "result", "is_error": True, "subtype": "error_max_budget_usd", "total_cost_usd": 0.02}
            return subprocess.CompletedProcess(cmd, 1, json.dumps(env), "")
        e = fails(ScriptedCLI(err), n=3)
        self.assertEqual((e.cost_usd, e.assumed_usd), (0.02, 0.0))
        self.assertEqual(e.calls[0]["subtype"], "error_max_budget_usd")

    def test_event_array_envelope(self):
        def arr(cmd, input):
            got = draft.expand_payload(json.loads(input.split("<items>\n", 1)[1].split("\n</items>", 1)[0]))
            entries = [{"id": i["id"], "municipality_id": i["municipality_id"], "hazard": i["hazard"],
                        "max_level": i["max_level"], "text_nb": "x", "text_en": "y"} for i in got]
            ev = [{"type": "system", "subtype": "init"},
                  {"type": "result", "is_error": False, "total_cost_usd": 0.01, "structured_output": {"entries": entries},
                   "modelUsage": {"claude-sonnet-x": {}}}]
            return subprocess.CompletedProcess(cmd, 0, json.dumps(ev), "")
        d = run(ScriptedCLI(arr), n=2)
        self.assertEqual(len(d["entries"]), 2)
        self.assertEqual(d["call_log"][0]["models_observed"], ["claude-sonnet-x"])

    def test_malformed_json_and_missing_entries(self):
        def junk(cmd, input):
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"type": "result", "result": "not json"}), "")
        e = fails(ScriptedCLI(junk), n=2)
        self.assertIn("no structured output", str(e))
        self.assertAlmostEqual(e.assumed_usd, 0.20)

    def test_timeout_is_a_typed_failure_with_the_grant_assumed(self):
        def slow(cmd, input):
            raise subprocess.TimeoutExpired(cmd, 1)
        e = fails(ScriptedCLI(slow), n=2)
        self.assertTrue(e.calls[0]["timeout"])
        self.assertAlmostEqual(e.assumed_usd, 0.20)

    def test_drafting_deadline_limits_every_call(self):
        cli = ScriptedCLI(0.01, 0.01)
        with mock.patch.object(draft.subprocess, "run", cli):
            draft.draft_claude(items(30), budget=0.2, deadline=draft.time.monotonic() + 60)
        self.assertTrue(all(c["timeout"] <= 60 for c in cli.calls))
        with mock.patch.object(draft.subprocess, "run", cli):
            with self.assertRaises(draft.DraftError) as cm:
                draft.draft_claude(items(3), budget=0.2, deadline=draft.time.monotonic() + 1)
        self.assertIn("deadline", str(cm.exception))

    def test_chunk_ids_are_recorded_and_complete(self):
        d = run(ScriptedCLI(0.01, 0.01))
        logged = [i for c in d["call_log"] for i in c["ids"]]
        self.assertEqual(logged, [i.id for i in items(30)])
        self.assertEqual([c["chunk"] for c in d["call_log"]], [1, 2])
        self.assertTrue(all(c["ids"] == c["ids_returned"] for c in d["call_log"]))

    def test_structural_feedback_reaches_the_right_chunk(self):
        its = items(20)
        feedback = "- entry #17: missing required fields\n- draft has no 'entries' list"
        cli = ScriptedCLI(0.01, 0.01)
        with mock.patch.object(draft.subprocess, "run", cli):
            draft.draft_claude(its, feedback=feedback, budget=0.2)
        first, second = (c["prompt"].split("Fix exactly these problems:\n")[-1] for c in cli.calls)
        self.assertNotIn("entry #", first)
        self.assertIn("entry #2: missing", second)  # renumbered within the chunk (17 - 15)
        self.assertIn("no 'entries' list", first)
        self.assertIn("no 'entries' list", second)

    def test_pipeline_keeps_every_attempt_and_call(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE)
        self.addCleanup(lambda: (setattr(config, "OUT_DIR", old[0]), setattr(config, "FAILURE_STREAK_FILE", old[1]),
                                 setattr(config, "KILL_FILE", old[2])))
        config.OUT_DIR = Path(tmp.name) / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
        config.KILL_FILE = Path(tmp.name) / "KILL"

        def bad_text(cmd, input):  # valid shape, but states a colour: rejected, then repaired
            got = draft.expand_payload(json.loads(input.split("<items>\n", 1)[1].split("\n</items>", 1)[0]))
            entries = [{"id": i["id"], "municipality_id": i["municipality_id"], "hazard": i["hazard"],
                        "max_level": i["max_level"], "text_nb": f"{i['municipality_name']}: oransje farevarsel for {NB[i['hazard']]}.",
                        "text_en": f"{i['municipality_name']}: NVE has issued a {i['hazard']} warning."} for i in got]
            env = {"type": "result", "is_error": False, "total_cost_usd": 0.01, "structured_output": {"entries": entries}}
            return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")
        with mock.patch.object(draft.subprocess, "run", ScriptedCLI(bad_text, 0.01)):
            run_dir = pipeline.run("claude", ROOT / "data" / "fixtures" / "synthetic_orange")
        log = json.loads((run_dir / "log.json").read_text(encoding="utf-8"))
        a1 = json.loads((run_dir / "attempts" / "attempt_1.json").read_text(encoding="utf-8"))
        a2 = json.loads((run_dir / "attempts" / "attempt_2.json").read_text(encoding="utf-8"))
        self.assertFalse(a1["ok"])
        self.assertIn("oransje", json.dumps(a1["entries"], ensure_ascii=False))  # the rejected candidate survives
        self.assertTrue(a2["ok"], a2["problems"])
        self.assertIn("Fix exactly", a2["call_log"][0]["prompt"])
        self.assertNotIn("ANTHROPIC_API_KEY", (run_dir / "attempts" / "attempt_1.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
