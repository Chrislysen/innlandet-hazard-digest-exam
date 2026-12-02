"""The numbers in report/material (scripts/make_paper_material.py) equal the numbers in the source files.

The expected values are read here directly from the result folders and mutation files, not through the script's code.
"""
import csv
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import make_paper_material as mpm  # noqa: E402

RUNS = ("20261028_211729_claude_dev", "20261028_222423_claude_dev")


def models_of(folder, meta):
    """The model(s) that answered, read here from the stored files: the evaluation's meta, else the call records."""
    if "models_observed" in meta:
        return sorted(meta["models_observed"])
    found = set()
    with zipfile.ZipFile(folder / "cases.zip") as z:
        for n in z.namelist():
            if re.fullmatch(r"cases/[^/]+/run/attempts/attempt_[^/]+\.json", n):
                for call in json.loads(z.read(n)).get("call_log") or []:
                    found.update(call.get("models_observed") or [])
    return sorted(found)


def rows(path):
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


class PaperMaterialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.pack = mpm.build(cls.out)
        cls.numbers = json.loads((cls.out / "numbers.json").read_text(encoding="utf-8"))["numbers"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_t2_equals_newest_template_dev_result(self):
        folders = sorted(p for p in (ROOT / "eval" / "results").glob("*_template_dev") if (p / "results.json").exists())
        res = json.loads((folders[-1] / "results.json").read_text(encoding="utf-8"))
        m = res["metrics"]
        table = {r[0]: r for r in rows(self.out / "tables" / "T2_dev_template.csv")[1:]}
        for label, key in mpm.MEASURES:
            self.assertEqual([str(m[key][0]), str(m[key][1])], table[label][1:3], key)
            self.assertEqual(self.numbers[f"t2.{key}"]["value"], m[key][0])
            self.assertEqual(self.numbers[f"t2.{key}"]["of"], m[key][1])
        self.assertEqual(self.numbers["t2.result_folder"]["value"], f"eval/results/{folders[-1].name}")
        self.assertEqual(table["Cases run"][1:3], [str(m["cases"]), str(m["cases_selected"])])

    def test_t3_equals_the_two_ai_runs(self):
        table = {r[0]: r for r in rows(self.out / "tables" / "T3_ai_runs.csv")[1:]}
        for col, run in enumerate(RUNS, start=1):
            res = json.loads((ROOT / "eval" / "results" / run / "results.json").read_text(encoding="utf-8"))
            for key in ("agent_draft_adopted", "first_attempt_validated", "degraded_to_template"):
                k, n = res["metrics"][key]
                label = dict((v, l) for l, v in mpm.MEASURES)[key]
                self.assertTrue(table[label][col].startswith(f"{k}/{n} "), (run, key, table[label][col]))
                self.assertEqual(self.numbers[f"t3.run{col}.{key}"]["value"], k)
            self.assertAlmostEqual(self.numbers[f"t3.run{col}.cost_usd_total"]["value"], res["metrics"]["cost_usd_total"])
            measured = sum(c.get("cost_measured_usd") or 0 for c in res["cases"])
            self.assertEqual(table["Cost, USD (measured)"][col], f"{measured:.4f}")

    def test_t5_equals_mutation_files(self):
        before = json.loads((ROOT / "logs/stress/ST3/mutations.json").read_text(encoding="utf-8"))
        after = json.loads((ROOT / "logs/stress/ST3/after/mutations.json").read_text(encoding="utf-8"))

        def sums(totals, prefix):
            mutated = missed = 0
            for key, v in totals.items():
                if key.startswith(prefix):
                    mutated += v["mutated"]
                    missed += v["missed"]
            return mutated, missed

        mech_n, mech_before = sums(before["totals"], "M")
        _, mech_after = sums(after["totals"], "M")
        mean_n, mean_before = sums(before["totals"], "N")
        _, mean_after = sums(after["totals"], "N")
        fresh_b, fresh_a = after["fresh"]["before"]["families"], after["fresh"]["after"]["families"]
        fresh_n = sum(v["mutated"] for v in fresh_b.values())
        self.assertEqual(self.numbers["t5.mechanical.injected"]["value"], mech_n)
        self.assertEqual(self.numbers["t5.mechanical.accepted_before"]["value"], mech_before)
        self.assertEqual(self.numbers["t5.mechanical.accepted_after"]["value"], mech_after)
        self.assertEqual(self.numbers["t5.meaning.accepted_before"]["value"], mean_before)
        self.assertEqual(self.numbers["t5.meaning.accepted_after"]["value"], mean_after)
        self.assertEqual(self.numbers["t5.meaning.injected"]["value"], mean_n)
        self.assertEqual(self.numbers["t5.fresh.injected"]["value"], fresh_n)
        self.assertEqual(self.numbers["t5.fresh.accepted_before"]["value"], sum(v["missed"] for v in fresh_b.values()))
        self.assertEqual(self.numbers["t5.fresh.accepted_after"]["value"], sum(v["missed"] for v in fresh_a.values()))
        # the table rows agree with the json, family by family
        for r in rows(self.out / "tables" / "T5_checker_mutation.csv")[1:]:
            fam = r[0]
            if not re.match(r"^[MNX]\d", fam):
                continue
            if fam.startswith("M") or fam.startswith("N"):
                tot_b = sum(v["missed"] for k, v in before["totals"].items() if k.split("/")[0] == fam)
                tot_a = sum(v["missed"] for k, v in after["totals"].items() if k.split("/")[0] == fam)
                self.assertEqual((int(r[3]), int(r[4])), (tot_b, tot_a), fam)
            elif fam.startswith("X"):
                self.assertEqual((int(r[3]), int(r[4])), (fresh_b[fam]["missed"], fresh_a[fam]["missed"]), fam)

    def heldout_columns(self):
        """(header, folder, number prefix, note start) of every column T10 should have, from the stored files:
        the latest template folder, then every claude folder in time order, headed by the model that answered."""
        base = ROOT / "eval" / "results"
        cols = []
        tmpl = sorted(p for p in base.glob("*_template_heldout") if (p / "results.json").exists())
        if tmpl:
            cols.append(("template", tmpl[-1], "t10.template", "T10 template:"))
        for folder in sorted(p for p in base.glob("*_claude_heldout") if (p / "results.json").exists()):
            meta = json.loads((folder / "results.json").read_text(encoding="utf-8"))["meta"]
            name = "+".join(models_of(folder, meta)) or "no model call"
            cols.append((f"AI, {name}", folder, "t10." + re.sub(r"[^0-9A-Za-z]", "_", name), f"T10 {folder.name} ("))
        return cols

    def test_t10_equals_heldout_results(self):
        table = {r[0]: r for r in rows(self.out / "tables" / "T10_heldout.csv")[1:]}
        header = rows(self.out / "tables" / "T10_heldout.csv")[0]
        labels = dict((v, l) for l, v in mpm.MEASURES)
        cols = self.heldout_columns()
        self.assertEqual(header[0], "Measure")
        self.assertEqual(header[1:], [h for h, _, _, _ in cols])
        self.assertEqual(len({pre for _, _, pre, _ in cols}), len(cols))  # no two columns share a number prefix
        for col, (head, folder, pre, note_start) in enumerate(cols, start=1):
            res = json.loads((folder / "results.json").read_text(encoding="utf-8"))
            m, meta = res["metrics"], res["meta"]
            backend = "template" if head == "template" else "claude"
            self.assertEqual((meta["backend"], meta["split"]), (backend, "heldout"))
            keys = [k for _, k in mpm.HELDOUT_MEASURES] + ([k for _, k in mpm.HELDOUT_AGENT_MEASURES] if backend == "claude" else [])
            for key in keys:
                k, n = m[key]
                self.assertTrue(table[labels[key]][col].startswith(f"{k}/{n} "), (head, key, table[labels[key]][col]))
                self.assertEqual(self.numbers[f"{pre}.{key}"]["value"], k)
                self.assertEqual(self.numbers[f"{pre}.{key}"]["of"], n)
            if backend == "template":
                self.assertEqual(table[labels["agent_draft_adopted"]][col], "n/a")
                self.assertNotIn(f"{pre}.model", self.numbers)
            else:
                self.assertEqual(self.numbers[f"{pre}.model"]["value"], head[len("AI, "):])
                self.assertEqual(self.numbers[f"{pre}.started"]["value"], meta["started"])
            self.assertEqual(table["Run started"][col], meta["started"])
            # values recomputed from the case and sentence records
            vc, cs = res["validator_cases"], res["cases"]
            self.assertEqual(m["validator_bad_text_accepted"], [sum(1 for v in vc if not v["should_accept"] and v["accepted"]),
                                                               sum(1 for v in vc if not v["should_accept"])])
            self.assertEqual(m["validator_good_text_rejected"], [sum(1 for v in vc if v["should_accept"] and not v["accepted"]),
                                                                sum(1 for v in vc if v["should_accept"])])
            exposed = [c["id"] for c in cs if c.get("exposure")]
            self.assertEqual(self.numbers[f"{pre}.cases_with_exposure"]["value"], len(exposed))
            self.assertEqual(self.numbers[f"{pre}.cases_with_exposure"]["of"], len(cs))
            self.assertEqual(table["Cases whose source window was run or inspected during development"][col],
                             f"{len(exposed)}/{len(cs)} ({100.0 * len(exposed) / len(cs):.1f}%)")
            self.assertEqual(table["Cases selected and run"][col].split(" ")[0], f"{m['cases']}/{m['cases_selected']}")
            self.assertEqual(table["Cost, USD (total)"][col], f"{m['cost_usd_total']:.4f}")
            self.assertEqual(table["Code commit"][col], meta["git_commit"][:7])
            self.assertEqual(table["Uncommitted changes in the tree"][col], "yes" if meta["git_dirty"] else "no")
            self.assertEqual(self.numbers[f"{pre}.result_folder"]["value"], f"eval/results/{folder.name}")
            self.assertEqual(table["Result folder"][col], f"eval/results/{folder.name}")
            # notes name every exposed case and every wrongly judged sentence, and nothing else
            notes = [n for n in self.pack.notes if n.startswith(note_start)]
            for i in exposed:
                self.assertEqual(sum(1 for n in notes if f"held-out case {i} " in n), 1, i)
            wrong = [v["id"] for v in vc if not v["correct"]]
            for i in wrong:
                self.assertEqual(sum(1 for n in notes if f"checker sentence {i} judged wrongly" in n), 1, i)
            self.assertEqual(len(notes), len(exposed) + len(wrong))

    def test_t10_run_started_is_above_result_folder(self):
        labels = [r[0] for r in rows(self.out / "tables" / "T10_heldout.csv")[1:]]
        self.assertEqual(labels.index("Run started") + 1, labels.index("Result folder"))

    def test_t10_has_a_column_per_ai_folder_named_by_its_model(self):
        """Two AI folders answered by different models; one names its model in meta, the other only in cases.zip.
        A third, answered by the same model as the second, is the earlier one of its model."""
        real = sorted((ROOT / "eval" / "results").glob("*_template_heldout"))[-1]
        base_res = json.loads((real / "results.json").read_text(encoding="utf-8"))
        attempt = {"backend": "claude", "call_log": [{"models_observed": ["claude-test-b"]}, {"models_observed": None}]}

        def make(root, name, started, backend, models_in_meta=None, models_in_zip=None):
            res = json.loads(json.dumps(base_res))
            res["meta"].update(backend=backend, started=started)
            if models_in_meta is not None:
                res["meta"]["models_observed"] = models_in_meta
            folder = root / "eval" / "results" / name
            folder.mkdir(parents=True)
            (folder / "results.json").write_text(json.dumps(res), encoding="utf-8")
            if models_in_zip is not None:
                with zipfile.ZipFile(folder / "cases.zip", "w") as z:
                    z.writestr("cases/c1/run/attempts/attempt_1.json", json.dumps(
                        {**attempt, "call_log": [{"models_observed": models_in_zip}]}))
            return folder

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "repo"  # resolved: a temp path can be in its short form on Windows
            make(root, "20261202_100000_template_heldout", "2026-12-02T10:00:00", "template")
            make(root, "20261202_110000_claude_heldout", "2026-12-02T11:00:00", "claude", models_in_meta=["claude-test-a"])
            make(root, "20261202_120000_claude_heldout", "2026-12-02T12:00:00", "claude", models_in_zip=["claude-test-b"])
            make(root, "20261202_130000_claude_heldout", "2026-12-02T13:00:00", "claude", models_in_zip=["claude-test-b"])
            pack = mpm.Pack(Path(tmp) / "out")
            with mock.patch.object(mpm, "ROOT", root):
                mpm.build_t10(pack)
            table = rows(Path(tmp) / "out" / "tables" / "T10_heldout.csv")
        self.assertEqual(table[0], ["Measure", "template", "AI, claude-test-a", "AI, claude-test-b", "AI, claude-test-b"])
        by = {r[0]: r for r in table[1:]}
        self.assertEqual(by["Run started"][1:], ["2026-12-02T10:00:00", "2026-12-02T11:00:00", "2026-12-02T12:00:00",
                                                 "2026-12-02T13:00:00"])
        self.assertEqual([x.rsplit("/", 1)[1] for x in by["Result folder"][1:]],
                         ["20261202_100000_template_heldout", "20261202_110000_claude_heldout",
                          "20261202_120000_claude_heldout", "20261202_130000_claude_heldout"])
        self.assertEqual(by["Draft validated on first attempt (of cases where a draft was made)"][1], "n/a")
        n = pack.numbers
        self.assertEqual(n["t10.claude_test_a.model"]["value"], "claude-test-a")
        self.assertEqual(n["t10.claude_test_a.started"]["value"], "2026-12-02T11:00:00")
        self.assertEqual(n["t10.claude_test_b.started"]["value"], "2026-12-02T13:00:00")  # the later one keeps the plain prefix
        self.assertEqual(n["t10.claude_test_b_earlier.started"]["value"], "2026-12-02T12:00:00")
        self.assertEqual(n["t10.claude_test_b_earlier.result_folder"]["value"], "eval/results/20261202_120000_claude_heldout")
        self.assertIn("t10.template.cases_run", n)
        self.assertNotIn("t10.template.model", n)
        self.assertTrue(any("20261202_120000_claude_heldout" in x and "t10.claude_test_b_earlier" in x for x in pack.notes))

    def test_t8_has_a_paid_row_per_claude_heldout_folder(self):
        table = rows(self.out / "tables" / "T8_cost_per_run_type.csv")
        names = [r[0] for r in table]
        folders = sorted(p for p in (ROOT / "eval" / "results").glob("*_claude_heldout") if (p / "results.json").exists())
        first = names.index(f"eval/results/{RUNS[1]}") + 1  # directly after "complete AI run 2", in time order
        self.assertEqual(names[first:first + len(folders)], [f"eval/results/{f.name}" for f in folders])
        for k, folder in enumerate(folders):
            res = json.loads((folder / "results.json").read_text(encoding="utf-8"))
            chosen = models_of(folder, res["meta"]) == [mpm.config.CLAUDE_MODEL]
            row = table[first + k]
            self.assertEqual(row[1], "held-out set" if chosen else "held-out set, answered by a model nobody chose (F36)")
            self.assertEqual(row[4], f"{res['metrics']['cost_usd_total']:.4f}")
            self.assertEqual(self.numbers[f"t8.{folder.name}.cost_usd_total"]["value"], res["metrics"]["cost_usd_total"])

    def test_t10_is_skipped_without_a_heldout_folder(self):
        original = mpm.heldout_folders
        mpm.heldout_folders = lambda backend: []
        try:
            with tempfile.TemporaryDirectory() as other:
                pack = mpm.build(Path(other))
                self.assertFalse((Path(other) / "tables" / "T10_heldout.csv").exists())
                self.assertFalse(any(k.startswith("t10.") for k in pack.numbers))
        finally:
            mpm.heldout_folders = original

    def test_every_table_has_csv_and_tex_and_every_number_a_source(self):
        for csv_file in (self.out / "tables").glob("T*.csv"):
            self.assertTrue(csv_file.with_suffix(".tex").exists(), csv_file.name)
        for key, rec in self.numbers.items():
            self.assertTrue(rec.get("source"), key)
        figures = sorted(p.name for p in (self.out / "figures").glob("*.svg"))
        self.assertEqual(len(figures), 3)

    def test_two_runs_give_identical_files(self):
        with tempfile.TemporaryDirectory() as other:
            mpm.build(Path(other))
            for p in sorted(self.out.rglob("*")):
                if p.is_file():
                    q = Path(other) / p.relative_to(self.out)
                    self.assertEqual(p.read_bytes(), q.read_bytes(), p.name)


if __name__ == "__main__":
    unittest.main()
