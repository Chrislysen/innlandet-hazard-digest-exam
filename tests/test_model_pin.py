"""F36: the model is always named. The CLI's own default (an expensive model) never decides, and an evaluation
states which model was asked for and which one answered. No test here starts the real CLI."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from hazard import config, draft, evaluate  # noqa: E402
from test_cost_accounting import NB  # noqa: E402

REAL_RUN = subprocess.run
SCHEMA = {"type": "object"}
ITEMS = "<items>\n" + json.dumps({"items": []}) + "\n</items>"


def unset():
    """HAZARD_CLAUDE_MODEL (and every other setting from .env) not set."""
    return (mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": ""}), mock.patch.object(config, "env_value", lambda n: None))


def fake_cli(answering_model, seen=None):
    """Stands in for `claude`: -p calls answer every item and report `answering_model` as the model that was used.
    Anything else (git) runs for real; nothing starts the real CLI."""
    def run(cmd, *a, **kw):
        if cmd[0] != "claude":
            return REAL_RUN(cmd, *a, **kw)
        if "-p" not in cmd:  # claude --version
            return subprocess.CompletedProcess(cmd, 0, "test-cli\n", "")
        if seen is not None:
            seen.append(list(cmd))
        prompt = kw.get("input") if a == () else a[0]
        got = draft.expand_payload(json.loads(prompt.split("<items>\n", 1)[1].split("\n</items>", 1)[0])) if prompt else []
        entries = [{"id": i["id"], "municipality_id": i["municipality_id"], "hazard": i["hazard"],
                    "max_level": i["max_level"], "text_nb": f"{i['municipality_name']}: NVE varsler fare for {NB[i['hazard']]}.",
                    "text_en": f"{i['municipality_name']}: NVE has issued a {i['hazard']} warning."} for i in got]
        env = {"type": "result", "is_error": False, "total_cost_usd": 0.01, "structured_output": {"entries": entries},
               "modelUsage": {answering_model: {"costUSD": 0.01}}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(env), "")
    return run


class ModelNameTests(unittest.TestCase):
    def test_constant(self):
        self.assertEqual(config.CLAUDE_MODEL, "claude-haiku-5-5")

    def test_flags_use_the_constant_when_the_setting_is_unset(self):
        a, b = unset()
        with a, b:
            self.assertEqual(draft.model_flags(), ["--model", config.CLAUDE_MODEL])
            self.assertEqual(draft.model_name(), config.CLAUDE_MODEL)

    def test_flags_use_the_setting_when_set(self):
        with mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": "haiku"}), \
                mock.patch.object(config, "env_value", lambda n: "haiku" if n == "HAZARD_CLAUDE_MODEL" else None):
            self.assertEqual(draft.model_flags(), ["--model", "haiku"])

    def test_the_command_run_cli_builds_names_the_model(self):
        for setting, want in ((None, config.CLAUDE_MODEL), ("claude-test-1", "claude-test-1")):
            seen = []
            with mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": ""}), \
                    mock.patch.object(config, "env_value", lambda n: setting if n == "HAZARD_CLAUDE_MODEL" else None), \
                    mock.patch.object(draft.subprocess, "run", fake_cli("claude-test-1", seen)):
                rec = draft.new_record([], ITEMS, 0.1)
                draft.run_cli(ITEMS, "system", SCHEMA, 0.1, 30, rec)
            cmd = seen[0]
            self.assertEqual(cmd[cmd.index("--model") + 1], want)
            self.assertEqual(rec["model_requested"], [want])  # a one-element list, as in the stored records
            self.assertEqual(rec["models_observed"], ["claude-test-1"])


class EvaluationModelTests(unittest.TestCase):
    CASE = ["synthetic-mixed"]

    def evaluation(self, backend, answering_model="claude-haiku-5-5", only=None):
        a, b = unset()
        with tempfile.TemporaryDirectory() as tmp, a, b, mock.patch.object(draft.subprocess, "run", fake_cli(answering_model)):
            out = evaluate.evaluate(backend, "dev", only or self.CASE, results_root=Path(tmp))
            res = json.loads((out / "results.json").read_text(encoding="utf-8"))
            return res, (out / "summary.md").read_text(encoding="utf-8")

    def model_line(self, summary):
        lines = [x for x in summary.splitlines() if x.startswith("Model requested")]
        self.assertEqual(len(lines), 1)
        self.assertEqual(summary.splitlines()[summary.splitlines().index(lines[0]) - 1][:6], "Code `")
        return lines[0]

    def test_ai_evaluation_records_requested_and_observed(self):
        res, summary = self.evaluation("claude")
        meta = res["meta"]
        self.assertEqual(meta["model_requested"], config.CLAUDE_MODEL)
        self.assertEqual(meta["models_observed"], [config.CLAUDE_MODEL])
        self.assertNotIn("model_mismatch", meta)
        self.assertEqual(res["cases"][0]["models_observed"], [config.CLAUDE_MODEL])
        self.assertEqual(self.model_line(summary), f"Model requested `{config.CLAUDE_MODEL}`; answered by `{config.CLAUDE_MODEL}`.")

    def test_other_model_is_flagged(self):
        res, summary = self.evaluation("claude", "claude-opus-5-5")
        meta = res["meta"]
        self.assertEqual((meta["model_requested"], meta["models_observed"]), (config.CLAUDE_MODEL, ["claude-opus-5-5"]))
        self.assertIs(meta["model_mismatch"], True)
        self.assertEqual(self.model_line(summary), f"Model requested `{config.CLAUDE_MODEL}`; answered by `claude-opus-5-5`. "
                                                   "**Not the model requested.**")

    def test_alias_matches_loosely(self):
        a = mock.patch.dict(os.environ, {"HAZARD_CLAUDE_MODEL": "haiku"})
        b = mock.patch.object(config, "env_value", lambda n: "haiku" if n == "HAZARD_CLAUDE_MODEL" else None)
        with tempfile.TemporaryDirectory() as tmp, a, b, mock.patch.object(draft.subprocess, "run", fake_cli("claude-haiku-5-5")):
            out = evaluate.evaluate("claude", "dev", self.CASE, results_root=Path(tmp))
            meta = json.loads((out / "results.json").read_text(encoding="utf-8"))["meta"]
        self.assertEqual((meta["model_requested"], meta["models_observed"]), ("haiku", ["claude-haiku-5-5"]))
        self.assertNotIn("model_mismatch", meta)

    def test_no_model_call_is_said_so(self):
        res, summary = self.evaluation("claude", only=["fault-truncated"])  # input unusable: nothing is drafted
        self.assertEqual(res["meta"]["models_observed"], [])
        self.assertEqual(res["cases"][0]["models_observed"], [])
        self.assertNotIn("model_mismatch", res["meta"])
        self.assertEqual(self.model_line(summary), f"Model requested `{config.CLAUDE_MODEL}`; no model call was made.")

    def test_template_evaluation_is_unchanged(self):
        res, summary = self.evaluation("template")
        for key in ("model_requested", "models_observed", "model_mismatch"):
            self.assertNotIn(key, res["meta"])
        self.assertNotIn("Model requested", summary)


if __name__ == "__main__":
    unittest.main()
