import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import config, draft, normalize, pipeline  # noqa: E402


def items(n):
    return [normalize.Item(f"{3400 + k}-flood", str(3400 + k), f"Kommune{k}", "flood", 2,
                           [{"date": "2026-10-29", "level": 2}]) for k in range(n)]


class FakeCLI:
    """Stands in for `claude -p`: answers with a valid entry per item, or with an error envelope."""

    def __init__(self, cost=0.01, fail_on_call=None, fail_cost=None):
        self.calls, self.cost, self.fail_on_call, self.fail_cost = [], cost, fail_on_call, fail_cost

    def __call__(self, cmd, input, **kw):
        self.calls.append({"budget": float(cmd[cmd.index("--max-budget-usd") + 1]), "prompt": input})
        if len(self.calls) == self.fail_on_call:
            env = {"type": "result", "is_error": True, "subtype": "error_max_budget_usd", "result": "budget"}
            if self.fail_cost is not None:
                env["total_cost_usd"] = self.fail_cost
            return subprocess.CompletedProcess(cmd, 1, json.dumps(env), "")
        got = draft.expand_payload(json.loads(input.split("<items>\n", 1)[1].split("\n</items>", 1)[0]))
        entries = [{"id": i["id"], "municipality_id": i["municipality_id"], "hazard": i["hazard"],
                    "max_level": i["max_level"], "text_nb": f"{i['municipality_name']}: NVE varsler fare for flom.",
                    "text_en": f"{i['municipality_name']}: NVE has issued a flood warning."} for i in got]
        env = {"type": "result", "is_error": False, "total_cost_usd": self.cost, "structured_output": {"entries": entries}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")


class ChunkedDraftTests(unittest.TestCase):
    """F16: large windows are drafted in several calls that share one run budget."""

    def test_large_window_is_split_and_merged_in_order(self):
        fake = FakeCLI()
        its = items(32)
        with mock.patch.object(draft.subprocess, "run", fake):
            d = draft.draft_claude(its, budget=0.24)
        self.assertEqual(len(fake.calls), 3)  # 15 + 15 + 2
        self.assertEqual([e["id"] for e in d["entries"]], [i.id for i in its])
        self.assertAlmostEqual(d["cost_usd"], 0.03)
        self.assertEqual(d["calls"], 3)

    def test_unspent_budget_carries_over(self):
        fake = FakeCLI(cost=0.01)
        with mock.patch.object(draft.subprocess, "run", fake):
            draft.draft_claude(items(30), budget=0.20)
        self.assertEqual([c["budget"] for c in fake.calls], [0.10, 0.19])
        self.assertLessEqual(sum(c["budget"] for c in fake.calls[:1]), 0.20)

    def test_feedback_goes_only_to_the_chunk_it_is_about(self):
        fake = FakeCLI()
        its = items(20)
        feedback = f"- {its[17].id}.text_nb: states colour 'gult'"
        with mock.patch.object(draft.subprocess, "run", fake):
            draft.draft_claude(its, feedback=feedback, budget=0.2)
        self.assertNotIn("failed automatic checks", fake.calls[0]["prompt"])
        self.assertIn(its[17].id, fake.calls[1]["prompt"].split("Fix exactly")[1])

    def test_reported_cost_on_failure_is_kept(self):
        fake = FakeCLI(cost=0.02, fail_on_call=2, fail_cost=0.05)
        with mock.patch.object(draft.subprocess, "run", fake):
            with self.assertRaises(draft.DraftError) as cm:
                draft.draft_claude(items(20), budget=0.2)
        self.assertAlmostEqual(cm.exception.cost_usd, 0.07)
        self.assertIn("chunk 2/2", str(cm.exception))
        self.assertIn("error_max_budget_usd", str(cm.exception))

    def test_failure_without_cost_report_counts_the_grant(self):
        fake = FakeCLI(fail_on_call=1)
        with mock.patch.object(draft.subprocess, "run", fake):
            with self.assertRaises(draft.DraftError) as cm:
                draft.draft_claude(items(3), budget=0.2)
        self.assertEqual(cm.exception.cost_usd, 0.0)  # nothing known
        self.assertAlmostEqual(cm.exception.assumed_usd, 0.2)  # the whole grant counted as spent

    def test_pipeline_logs_measured_cost_and_falls_back(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE)
        self.addCleanup(lambda: (setattr(config, "OUT_DIR", old[0]), setattr(config, "FAILURE_STREAK_FILE", old[1]),
                                 setattr(config, "KILL_FILE", old[2])))
        config.OUT_DIR = Path(tmp.name) / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
        config.KILL_FILE = Path(tmp.name) / "KILL"
        fake = FakeCLI(fail_on_call=1, fail_cost=0.04)
        with mock.patch.object(draft.subprocess, "run", fake):
            run_dir = pipeline.run("claude", ROOT / "data" / "fixtures" / "synthetic_orange")
        log = json.loads((run_dir / "log.json").read_text(encoding="utf-8"))
        self.assertTrue(log["degraded"])
        self.assertEqual((log["cost_measured_usd"], log["cost_assumed_usd"]), (0.04, 0.0))


if __name__ == "__main__":
    unittest.main()
