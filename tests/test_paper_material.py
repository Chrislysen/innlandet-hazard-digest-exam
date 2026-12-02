"""The numbers in report/material (scripts/make_paper_material.py) equal the numbers in the source files.

The expected values are read here directly from the result folders and mutation files, not through the script's code.
"""
import contextlib
import csv
import datetime
import io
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

    # ------------------------------------------------------------------------------------------ T11, T12, T13, T7c
    def metrics_of(self, name):
        return json.loads((ROOT / "eval" / "results" / name / "results.json").read_text(encoding="utf-8"))

    def test_t11_equals_the_four_result_folders(self):
        newest = sorted(p for p in (ROOT / "eval" / "results").glob("*_template_dev") if (p / "results.json").exists())[-1].name
        names = [newest, RUNS[1], "20261202_123945_template_heldout", "20261202_132618_claude_heldout"]
        res = [self.metrics_of(n) for n in names]
        header = rows(self.out / "tables" / "T11_results_overview.csv")[0]
        self.assertEqual(header[0], "Measure")
        self.assertEqual(len(header), 5)
        table = {r[0]: r[1:] for r in rows(self.out / "tables" / "T11_results_overview.csv")[1:]}
        self.assertEqual(len(table), 12)
        self.assertEqual(table["Cases run"], [f"{r['metrics']['cases']}/{r['metrics']['cases_selected']}" for r in res])
        simple = {"C1 Outcome as expected": "outcome_correct", "C2 False all-clear (should be 0)": "false_all_clear",
                  "C3 Incomplete or invalid input reported as unable to determine": "incomplete_reported_as_unable",
                  "C5 Valid input wrongly rejected (should be 0)": "valid_input_rejected"}
        for label, key in simple.items():
            self.assertEqual(table[label], [f"{r['metrics'][key][0]}/{r['metrics'][key][1]}" for r in res], key)
        facts = [r["metrics"]["rendered_pairs_wrong"] for r in res]
        for r, f in zip(res, facts):
            self.assertEqual(r["metrics"]["html_pairs_wrong"], f)  # equal in every column: the count is shown once
        self.assertEqual(table["C4 Wrong, missing, extra, duplicate or mislabelled facts shown (should be 0)"],
                         [f"{f[0]}/{f[1]}" for f in facts])
        for label, key in (("Draft passed the checker at the first attempt", "first_attempt_validated"),
                           ("AI draft used", "agent_draft_adopted"), ("Fell back to the template", "degraded_to_template")):
            m = [r["metrics"][key] for r in res]
            self.assertEqual(table[label], ["n/a", f"{m[1][0]}/{m[1][1]}", "n/a", f"{m[3][0]}/{m[3][1]}"], key)
        for label, key in (("C9 Checker sentences: bad accepted (should be 0)", "validator_bad_text_accepted"),
                           ("C9 Checker sentences: good rejected (should be 0)", "validator_good_text_rejected")):
            m = [r["metrics"][key] for r in res]
            # F24: the checker rows of the second complete AI run are wrong, so that column does not show them
            self.assertEqual(table[label], [f"{m[0][0]}/{m[0][1]}", "n/a", f"{m[2][0]}/{m[2][1]}", f"{m[3][0]}/{m[3][1]}"], key)
        self.assertEqual(table["C8 Cost, total of all cases, USD"], [f"{r['metrics']['cost_usd_total']:.4f}" for r in res])
        # the partial held-out run answered by another model is not a column
        self.assertNotIn("131801", json.dumps(rows(self.out / "tables" / "T11_results_overview.csv")))
        caption = [c for c in self.pack.captions if c.startswith("T11_results_overview")][0]
        self.assertIn("F24", caption)
        self.assertIn("each", caption)
        self.assertIn("20261202_131801_claude_heldout", caption)
        for pre, name, r in zip(("dev_template", "dev_ai", "heldout_template", "heldout_ai"), names, res):
            self.assertEqual(self.numbers[f"t11.{pre}.result_folder"]["value"], f"eval/results/{name}")
            self.assertEqual(self.numbers[f"t11.{pre}.outcome_correct"]["value"], r["metrics"]["outcome_correct"][0])
        self.assertNotIn("t11.dev_ai.validator_bad_text_accepted", self.numbers)
        self.assertEqual(res[3]["meta"]["backend"], "claude")
        self.assertEqual(models_of(ROOT / "eval" / "results" / names[3], res[3]["meta"]), [mpm.config.CLAUDE_MODEL])

    def test_t11_facts_cell_shows_both_counts_when_they_differ(self):
        """Equal counts are shown once (and the caption says each); unequal counts are shown separately, not merged."""
        base = ROOT / "eval" / "results" / "20261202_123945_template_heldout"
        res = json.loads((base / "results.json").read_text(encoding="utf-8"))
        res["metrics"]["html_pairs_wrong"] = [1, res["metrics"]["html_pairs_wrong"][1]]
        original = mpm.result

        def patched(folder):
            return res if Path(folder).name == base.name else original(folder)

        with tempfile.TemporaryDirectory() as other, mock.patch.object(mpm, "result", patched):
            pack = mpm.Pack(Path(other))
            mpm.build_t11(pack)
            table = {r[0]: r for r in rows(Path(other) / "tables" / "T11_results_overview.csv")[1:]}
            cell = table["C4 Wrong, missing, extra, duplicate or mislabelled facts shown (should be 0)"][3]
            self.assertEqual(cell, f"md 0/{res['metrics']['rendered_pairs_wrong'][1]}; html 1/{res['metrics']['html_pairs_wrong'][1]}")
            caption = [c for c in pack.captions if c.startswith("T11_results_overview")][0]
            self.assertIn("written separately where they differ", caption)
            self.assertNotIn("digest.html each", caption)

    def test_t12_equals_the_mutation_files(self):
        before = json.loads((ROOT / "logs/stress/ST3/mutations.json").read_text(encoding="utf-8"))
        after = json.loads((ROOT / "logs/stress/ST3/after/mutations.json").read_text(encoding="utf-8"))

        def sums(totals, prefix):
            sel = [v for k, v in totals.items() if k.startswith(prefix)]
            return sum(v["mutated"] for v in sel), sum(v["missed"] for v in sel)

        table = rows(self.out / "tables" / "T12_mutation_summary.csv")
        self.assertEqual(table[0], ["Injected faults", "Injected", "Accepted before the repair", "Accepted after the repair"])
        self.assertEqual(len(table), 5)
        mech, mean = sums(before["totals"], "M"), sums(before["totals"], "N")
        fb, fa = after["fresh"]["before"]["families"], after["fresh"]["after"]["families"]
        self.assertEqual(table[1][1:], [str(mech[0]), str(mech[1]), str(sums(after["totals"], "M")[1])])
        self.assertEqual(table[2][1:], [str(sum(v["mutated"] for v in fb.values())), str(sum(v["missed"] for v in fb.values())),
                                        str(sum(v["missed"] for v in fa.values()))])
        self.assertEqual(table[3][1:], [str(mean[0]), str(mean[1]), str(sums(after["totals"], "N")[1])])
        ctl = after["control"]
        self.assertEqual(table[4][1:], [str(ctl["both_ok"] + ctl["old_ok_new_rejected_count"]), "n/a", str(ctl["old_ok_new_rejected_count"])])
        self.assertIn("(17 families)", table[1][0])
        self.assertIn(f"({len(fb)} families)", table[2][0])
        # the same numbers as T5
        self.assertEqual(self.numbers["t12.mechanical.accepted_before"]["value"], self.numbers["t5.mechanical.accepted_before"]["value"])
        # LaTeX file: thousands separators there, plain numbers in the CSV
        tex_text = (self.out / "tables" / "T12_mutation_summary.tex").read_text(encoding="utf-8")
        self.assertIn(f"{mech[0]:,}", tex_text)

    def judge_expected(self, bdir):
        sample = json.loads((ROOT / "logs/stress/ST4/sample.json").read_text(encoding="utf-8"))
        main, rep = {}, {}
        for b in sample["batches"]:
            d = json.loads((ROOT / bdir / f"{b['id']}.json").read_text(encoding="utf-8"))
            (main if d["phase"] == "main" else rep).update(d["verdicts"])
        return sample, main, rep

    def test_t13_equals_the_stress_test_4_files(self):
        table = {r[0]: r[1:] for r in rows(self.out / "tables" / "T13_judge.csv")[1:]}
        self.assertEqual(rows(self.out / "tables" / "T13_judge.csv")[0][1:], ["Rule checker", "Judge, first prompt", "Judge, second prompt"])
        sample, m1, r1 = self.judge_expected("logs/stress/ST4/batches")
        _, m2, r2 = self.judge_expected("logs/stress/ST4/v2/batches")
        units = {u["uid"]: u for u in sample["units"]}
        labels = [("Advice negated", ("N1",)), ("Severity word flipped", ("N2",)), ("Advice sentence deleted", ("N3",)),
                  ("Invented consequence added", ("N4",)),
                  ("Reassurance or claims that the danger is over, in new wording", ("X09", "X10")),
                  ("Unchanged real AI texts flagged (should be few)", ("control",))]
        self.assertEqual(len(units), 260)
        for label, fams in labels:
            uids = [u for u, x in units.items() if x["label"]["family"] in fams]
            rule = sum(1 for u in uids if units[u]["label"]["rule_flag"])
            cells = [f"{rule}/{len(uids)}"]
            for main in (m1, m2):
                judged = [u for u in uids if main[u]["verdict"] in ("supported", "flag")]
                cells.append(f"{sum(1 for u in judged if main[u]['verdict'] == 'flag')}/{len(judged)}")
            self.assertEqual(table[label], cells, label)
        same = []
        for main, rep in ((m1, r1), (m2, r2)):
            both = [u for u in rep if u in main]
            same.append(f"{sum(1 for u in both if rep[u]['verdict'] == main[u]['verdict'])}/{len(both)}")
        self.assertEqual(table["Same verdict when judged twice"], ["n/a"] + same)
        self.assertEqual(self.numbers["t13.controls.v1.flagged"]["value"], int(table["Unchanged real AI texts flagged (should be few)"][1].split("/")[0]))

    def test_the_bar_the_cost_and_the_sweep_counts(self):
        proto = (ROOT / "logs/stress/ST4_protocol.md").read_text(encoding="utf-8")
        self.assertIn("at least 15 of 30 each", proto)
        self.assertIn("flags at most 10 of the 100 controls", proto)
        n = self.numbers
        self.assertEqual((n["st4.bar.each_meaning_family_flagged_at_least"]["value"], n["st4.bar.each_meaning_family_flagged_at_least"]["of"]), (15, 30))
        self.assertEqual((n["st4.bar.controls_flagged_at_most"]["value"], n["st4.bar.controls_flagged_at_most"]["of"]), (10, 100))
        self.assertIn("Markdown", n["st4.bar.controls_flagged_at_most"]["detail"])
        self.assertFalse(n["st4.bar.met.v1"]["value"])  # controls: 37 of 100 flagged
        self.assertFalse(n["st4.bar.met.v2"]["value"])  # deleted advice: 13 of 30
        cost = 0.0
        for d in ("logs/stress/ST4/batches", "logs/stress/ST4/v2/batches", "logs/stress/ST5/batches"):
            for f in sorted((ROOT / d).glob("*.json")):
                doc = json.loads(f.read_text(encoding="utf-8"))
                for c in doc.get("earlier_calls", []) + [doc]:
                    cost += c["cost_usd"] if c.get("cost_usd") is not None else c["granted_usd"]
        self.assertAlmostEqual(n["judge.cost_usd_all_experiments"]["value"], round(cost, 4), places=4)
        s5 = json.loads((ROOT / "logs/stress/ST5/sample.json").read_text(encoding="utf-8"))
        verdict = {}
        for f in sorted((ROOT / "logs/stress/ST5/batches").glob("*.json")):
            verdict.update(json.loads(f.read_text(encoding="utf-8"))["verdicts"])
        real = [u for u in s5["units"] if u["label"]["role"] == "real"]
        flagged = [u for u in real if verdict[u["uid"]]["verdict"] == "flag"]
        self.assertEqual(n["st5.texts_judged"]["value"], sum(1 for u in real if verdict[u["uid"]]["verdict"] in ("supported", "flag")))
        self.assertEqual(n["st5.flagged_total"]["value"], len(flagged))
        self.assertEqual(n["st5.flagged_nb"]["value"] + n["st5.flagged_en"]["value"], len(flagged))
        self.assertEqual(n["st5.flagged_nb"]["value"], sum(1 for u in flagged if u["sent"]["lang"] == "nb"))
        spikes = [u for u in s5["units"] if u["label"]["role"] == "spike"]
        self.assertEqual(n["st5.hidden_faults_flagged"]["value"], sum(1 for u in spikes if verdict[u["uid"]]["verdict"] == "flag"))
        sheet = rows(ROOT / "logs/stress/ST5/review_sheet.csv")
        head = [h.lstrip("\ufeff") for h in sheet[0]]
        self.assertEqual(n["st5.flagged_reviewed_so_far"]["value"], sum(1 for r in sheet[1:] if r[head.index("verdict")].strip()))
        self.assertEqual(n["st5.flagged_reviewed_so_far"]["of"], len(sheet) - 1)
        for key in ("st4.judge_cost_usd_total", "st5.judge_cost_usd_total", "st5.texts_judged", "st4.bar.controls_flagged_at_most"):
            self.assertTrue(n[key]["source"], key)

    def test_t7c_has_the_five_measures_of_the_brief(self):
        table = rows(self.out / "tables" / "T7c_safe_operation_compact.csv")
        self.assertEqual(table[0], ["Measure", "Rule or value", "Where enforced"])
        self.assertEqual([r[0] for r in table[1:]], ["Permission scoping", "Secrets management", "Cost control",
                                                       "Human-in-the-loop gate", "Kill switch"])
        config_text = (ROOT / "src/hazard/config.py").read_text(encoding="utf-8")
        budget = re.search(r"^MAX_BUDGET_USD\s*=\s*([\d.]+)", config_text, re.M).group(1)
        fails = re.search(r"^MAX_CONSECUTIVE_FAILURES\s*=\s*(\d+)", config_text, re.M).group(1)
        self.assertIn(f"USD {float(budget):.2f} per run", table[3][1])
        self.assertIn(f"After {fails} consecutive failed runs", table[5][1])
        self.assertIn("KILL", table[5][1])
        self.assertIn('--tools ""', table[1][1])
        self.assertIn("pipeline.py: approve", table[4][2])
        self.assertIn("pipeline.py: check_kill_switch", table[5][2])
        tex_text = (self.out / "tables" / "T7c_safe_operation_compact.tex").read_text(encoding="utf-8")
        self.assertIn('\\texttt{-{}-tools ""}', tex_text)
        self.assertIn('\\texttt{-{}-setting-sources ""}', tex_text)
        self.assertIn("USD 0.60 per run", tex_text)
        body = tex_text.split("\\midrule", 1)[1].replace("-{}-", "\x00\x00")  # T1 typewriter fonts join -- and '' into ligatures
        self.assertNotIn("--", body)
        self.assertNotIn("''", body)
        self.assertEqual(body.count("\x00\x00"), 7)  # six flags and --allow-flagged
        for name in ("T7_safe_operation", "T7c_safe_operation_compact"):
            plain = (self.out / "tables" / f"{name}.tex").read_text(encoding="utf-8").split("\\midrule", 1)[1]
            self.assertNotRegex(plain.replace("-{}-", ""), r"--|''")
        self.assertNotIn("`", tex_text.split("\\midrule", 1)[1])

    def test_compulsory_2_copy_is_read_from_its_new_path(self):
        claim_sources = {c["claim_source"] for c in self.pack.checks}
        self.assertIn("report/compulsory2/main.tex", claim_sources)
        self.assertNotIn("report/main.tex", claim_sources)
        check = [c for c in self.pack.checks if c["claim_source"] == "report/compulsory2/main.tex"][0]
        self.assertIsNotNone(check["claimed"])  # the figure was found in the file
        script = (ROOT / "scripts" / "make_paper_material.py").read_text(encoding="utf-8")
        self.assertNotIn('"report/main.tex"', script)

    def test_checks_against_docs_results_agree_for_the_new_tables(self):
        claims = [c for c in self.pack.checks if c["claim_source"] == "docs/RESULTS.md"]
        self.assertGreaterEqual(len(claims), 15)
        for c in claims:
            if "names the result folder" in c["claim"]:
                continue  # docs/RESULTS.md may still name an older development folder; reported by the script, not a table value
            self.assertTrue(c["agree"], c)

    # ------------------------------------------------------------------------------------------ the floats of the paper
    WRITTEN = ("main.tex", "floats", "sections", "appendix_written")  # the hand-written parts of report/
    RESULT_FOLDER = re.compile(r"\d{8}_\d{6}_(?:template|claude)_(?:dev|heldout|stress)")
    SIZES = ("tiny", "scriptsize", "footnotesize", "small", "normalsize", "large", "Large", "LARGE", "huge", "Huge")

    def written_files(self):
        report = ROOT / "report"
        files = []
        for part in self.WRITTEN:
            files += [report / part] if part.endswith(".tex") else sorted((report / part).glob("*.tex"))
        return files

    @staticmethod
    def tex_without_comments(path):
        return re.sub(r"(?<!\\)%.*", "", Path(path).read_text(encoding="utf-8"))

    def test_floats_are_complete_and_point_at_existing_files(self):
        # name: (label, table file, the one size command the float is set in)
        wanted = {"tab_results": ("tab:results", "T11_results_overview", "footnotesize"),
                  "tab_safe": ("tab:safe", "T7c_safe_operation_compact", "footnotesize"),
                  "tab_replay": ("tab:replay", "T4_stress_replay", "footnotesize"),
                  "tab_mutation": ("tab:mutation", "T12_mutation_summary", "footnotesize"),
                  "tab_judge": ("tab:judge", "T13_judge", "small")}
        floats = ROOT / "report" / "floats"
        # every table float on disk is checked here (a new one cannot slip by) and is input from a hand-written file
        self.assertEqual(sorted(p.stem for p in floats.glob("tab_*.tex")), sorted(wanted))
        written = {p: self.tex_without_comments(p) for p in self.written_files()}
        for name, (label, table, size) in wanted.items():
            text = (floats / f"{name}.tex").read_text(encoding="utf-8")
            self.assertEqual(text.count("\\begin{table}[t]"), 1, name)
            self.assertEqual(text.count("\\end{table}"), 1, name)
            self.assertEqual(len(re.findall(r"\\caption\{", text)), 1, name)
            self.assertEqual(len(re.findall(r"\\label\{", text)), 1, name)
            self.assertEqual(len(re.findall(r"\\input\{", text)), 1, name)
            # exactly one size command, and it is the one this float is set in
            self.assertEqual(re.findall(r"\\(" + "|".join(self.SIZES) + r")\b", text), [size], name)
            order = [text.index(x) for x in ("\\begin{table}[t]", "\\caption{", "\\label{" + label + "}", "\\centering",
                                             "\\" + size, "\\input{material/tables/" + table + "}", "\\end{table}")]
            self.assertEqual(order, sorted(order), name)
            caption = re.search(r"\\caption\{(.*)\}\s*\\label\{", text, re.S).group(1)
            self.assertGreater(len(caption.split()), 8, name)  # a real caption, not an empty one
            self.assertEqual(caption.count("{"), caption.count("}"), name)
            self.assertTrue((ROOT / "report" / "material" / "tables" / f"{table}.tex").exists(), name)
            self.assertTrue(any(f"\\input{{floats/{name}}}" in t for p, t in written.items() if p.parent != floats), name)
            for path in re.findall(r"\\texttt\{((?:logs|eval)/[^}]*)\}", text.replace("\\_", "_")):
                self.assertTrue((ROOT / path.rstrip("/")).exists(), (name, path))
        fig = (floats / "fig_pipeline.tex").read_text(encoding="utf-8")  # the figure float is still complete too
        for x in ("\\begin{figure}[t]", "\\caption{", "\\label{fig:pipeline}", "\\end{figure}"):
            self.assertEqual(fig.count(x), 1, x)

    def test_every_input_and_graphic_of_the_written_report_exists(self):
        """\\InputIfFileExists skips a missing file without a word, so a typo there would drop a section silently."""
        report = ROOT / "report"
        found = 0
        for path in self.written_files():
            text = self.tex_without_comments(path)
            for target in re.findall(r"\\(?:input|include|InputIfFileExists|includegraphics)(?:\[[^\]]*\])?\{([^}]+)\}", text):
                found += 1
                self.assertTrue((report / target).is_file() or (report / (target + ".tex")).is_file(), (path.name, target))
        self.assertGreaterEqual(found, 20)  # the sections, the appendices and the floats were all seen
        main = self.tex_without_comments(report / "main.tex")
        for part in ("sections", "appendix_written"):
            for p in sorted((report / part).glob("*.tex")):
                self.assertIn(f"{{{part}/{p.stem}}}", main, p.name)  # every hand-written file is part of the paper

    def test_every_result_folder_named_by_the_paper_exists(self):
        named = {}
        for path in self.written_files():
            text = self.tex_without_comments(path).replace("\\_", "_")
            for folder in self.RESULT_FOLDER.findall(text):
                named.setdefault(folder, set()).add(path.name)
        self.assertGreaterEqual(len(named), 6)
        for folder, where in named.items():
            self.assertTrue((ROOT / "eval" / "results" / folder / "results.json").exists(), (folder, sorted(where)))
        # the stopped first paid run is named (as the one left out); the partial held-out run answered by another
        # model is named only in the cost table of the appendix, marked as a mistake, and not in the main text
        self.assertIn("20261028_193421_claude_dev", named)
        self.assertEqual(named["20261202_131801_claude_heldout"], {"H_supplement.tex"})
        self.assertIn("by mistake (F36)", (ROOT / "report" / "appendix_written" / "H_supplement.tex").read_text(encoding="utf-8"))

    def test_appendix_table_names_the_folders_behind_the_results_table(self):
        """The folders that tab_results.tex used to name now stand in a table of H_supplement.tex: the columns of
        Table T11 and the first AI run, each with the commit and the date stored in its results."""
        text = self.tex_without_comments(ROOT / "report" / "appendix_written" / "H_supplement.tex")
        table = re.search(r"\\begin\{table\}.*?\\label\{app:tab:runs\}.*?\\end\{table\}", text, re.S).group(0)
        self.assertIn("\\ref{tab:results}", table)  # the caption says which table these folders belong to
        self.assertIn("Table~\\ref{app:tab:runs}", text)  # and the text points to this table
        head = [c.strip() for c in re.search(r"\\toprule\s*(.*?)\\\\", table, re.S).group(1).split("&")]
        self.assertEqual(head, ["Column of the table", "Folder", "Date", "Commit"])
        body = table.split("\\midrule", 1)[1].split("\\bottomrule", 1)[0]
        cells = [[c.strip() for c in row.split("&")] for row in body.split("\\\\") if row.strip()]
        names = [re.fullmatch(r"\\texttt\{(.*)\}", c[1]).group(1).replace("\\_", "_") for c in cells]
        expected = [("Dev. set, template", "20261202_154205_template_dev", "dev", "template"),
                    ("Dev. set, AI, first run", RUNS[0], "dev", "claude"),
                    ("Dev. set, AI, second run", RUNS[1], "dev", "claude"),
                    ("Held-out set, template", "20261202_123945_template_heldout", "heldout", "template"),
                    ("Held-out set, AI", "20261202_132618_claude_heldout", "heldout", "claude")]
        self.assertEqual(names, [e[1] for e in expected])
        self.assertEqual([c[0] for c in cells], [e[0] for e in expected])
        for (label, name, split, backend), row in zip(expected, cells):
            meta = self.metrics_of(name)["meta"]
            self.assertEqual((meta["split"], meta["backend"]), (split, backend), name)
            self.assertEqual(row[3], f"\\texttt{{{meta['git_commit'][:7]}}}", name)
            started = datetime.datetime.fromisoformat(meta["started"])
            self.assertEqual(row[2], f"{started.day} {started:%b} {started.year}", name)
        # the four folders behind the four columns of Table T11 are the ones this table names for them
        t11 = [self.numbers[f"t11.{pre}.result_folder"]["value"]
               for pre in ("dev_template", "dev_ai", "heldout_template", "heldout_ai")]
        self.assertEqual(t11, [f"eval/results/{names[i]}" for i in (0, 2, 3, 4)])
        self.assertNotIn("131801", table)
        self.assertNotIn("131801", (ROOT / "report" / "floats" / "tab_results.tex").read_text(encoding="utf-8"))

    def test_svg_figures_convert_to_vector_pdf(self):
        try:
            import fitz  # noqa: F401  (PyMuPDF: needed for scripts/figures_to_pdf.py only)
        except ImportError:
            self.skipTest("PyMuPDF is not installed")
        import figures_to_pdf
        with tempfile.TemporaryDirectory() as tmp:
            for svg in sorted((self.out / "figures").glob("*.svg")):
                (Path(tmp) / svg.name).write_bytes(svg.read_bytes())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(figures_to_pdf.main(["--dir", tmp]), 0)
            pdfs = sorted(Path(tmp).glob("*.pdf"))
            self.assertEqual(len(pdfs), 3)
            for pdf in pdfs:
                self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
                with fitz.open(pdf) as doc:
                    self.assertEqual(doc.page_count, 1)
                    self.assertEqual(len(doc[0].get_images()), 0, pdf.name)  # vector, not a picture
                    self.assertGreater(len(doc[0].get_text().strip()), 40, pdf.name)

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
