"""The numbers in report/material (scripts/make_paper_material.py) equal the numbers in the source files.

The expected values are read here directly from the result folders and mutation files, not through the script's code.
"""
import csv
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import make_paper_material as mpm  # noqa: E402

RUNS = ("20261028_211729_claude_dev", "20261028_222423_claude_dev")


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
