"""F41: a municipality's display name must belong to its id.

The stored input logs/stress/F41/input is the case data/cases/real/2025-10-03 with one value changed: the flood file
names municipality 3446 "Hamar" instead of "Gran". logs/stress/F41/before holds what the code before the repair made
of it: a digest with Gran's three flood days under the heading "Hamar", which the evaluator counted as correct and
which could be approved and exported. These tests keep the three repairs in place: the input check, the evaluator's
reading of a heading, and the integrity check that approval and the app export share."""
import copy
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import app, config, draft, evaluate, fetch, normalize, pipeline  # noqa: E402

F41 = ROOT / "logs" / "stress" / "F41"
INPUT = F41 / "input"
BEFORE = F41 / "before"
ORIGINAL = ROOT / "data" / "cases" / "real" / "2025-10-03"
WINDOW = ["2025-10-03", "2025-10-05"]
REASON = "3446 named 'Hamar', expected 'Gran'"


def leaves(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        for k in a:
            yield from leaves(a[k], b[k], f"{path}.{k}" if path else k)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from leaves(x, y, f"{path}[{i}]")
    elif a != b:
        yield (path, a, b)


def innlandet(raw, hazard):
    return next(c for c in raw[hazard]["CountyList"] if c["Id"] == config.COUNTY_ID)


class Sandbox(unittest.TestCase):
    """out/, the failure streak, the kill switch and the app's feed in a temporary folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        old = (config.OUT_DIR, config.FAILURE_STREAK_FILE, config.KILL_FILE, app.FEED_DIR, app.SCENARIOS)
        self.addCleanup(lambda: (setattr(config, "OUT_DIR", old[0]), setattr(config, "FAILURE_STREAK_FILE", old[1]),
                                 setattr(config, "KILL_FILE", old[2]), setattr(app, "FEED_DIR", old[3]),
                                 setattr(app, "SCENARIOS", old[4])))
        config.OUT_DIR = self.tmp / "out"
        config.FAILURE_STREAK_FILE = config.OUT_DIR / ".streak"
        config.KILL_FILE = self.tmp / "KILL"
        app.FEED_DIR = self.tmp / "feed"


class StoredInputTests(unittest.TestCase):
    def test_the_input_is_the_case_with_one_name_changed(self):
        for name in ("landslide.json", "source.json"):
            self.assertEqual((INPUT / name).read_bytes(), (ORIGINAL / name).read_bytes(), name)
        diff = list(leaves(json.loads((ORIGINAL / "flood.json").read_text(encoding="utf-8")),
                           json.loads((INPUT / "flood.json").read_text(encoding="utf-8"))))
        self.assertEqual([(a, b) for _, a, b in diff], [("Gran", "Hamar")])
        entry = [m for m in innlandet(fetch.load_dir(INPUT), "flood")["MunicipalityList"] if m["Name"] == "Hamar"]
        self.assertEqual(sorted(m["Id"] for m in entry), ["3403", "3446"])  # Hamar's own entry, and Gran's id under its name
        self.assertIn("EXPERIMENT F41", (INPUT / "label.txt").read_text(encoding="utf-8"))

    def test_the_oracle_still_reads_three_flood_days_for_gran_and_one_landslide_day_for_sor_aurdal(self):
        self.assertEqual(evaluate.oracle(fetch.load_dir(INPUT)),
                         {"3446-flood": {"2025-10-03": 2, "2025-10-04": 3, "2025-10-05": 2},
                          "3449-landslide": {"2025-10-04": 2}})


class InputCheckTests(Sandbox):
    """The name is compared with the id before anything is drafted."""

    def check(self, raw):
        _, stats = normalize.normalize(raw)
        return pipeline.check_data_quality(stats, None, WINDOW)

    def test_the_unaltered_case_passes(self):
        self.assertEqual(self.check(fetch.load_dir(ORIGINAL)), ["2025-10-03", "2025-10-04", "2025-10-05"])

    def test_a_name_that_belongs_to_another_id_is_refused(self):
        with self.assertRaisesRegex(pipeline.DataQualityError, "flood: municipality id and name do not match.*" + REASON):
            self.check(fetch.load_dir(INPUT))

    def test_the_run_ends_as_unable_to_determine_and_nothing_is_drafted(self):
        called = []
        with mock.patch.dict(draft.BACKENDS, {"template": lambda *a, **k: called.append(a) or draft.draft_template(a[0])}):
            with self.assertRaises(pipeline.DataQualityError):
                pipeline.run("template", INPUT)
        self.assertEqual(called, [])
        run = next(config.OUT_DIR.glob("run_*"))
        log = json.loads((run / "log.json").read_text(encoding="utf-8"))
        self.assertEqual((log["outcome"], log["status"], log["attempts"]), ("unable_to_determine", "failed", []))
        self.assertIn(REASON, log["error"])
        self.assertFalse((run / "items.json").exists() or (run / "draft.json").exists())
        for name in ("digest.md", "digest.html"):
            text = (run / name).read_text(encoding="utf-8")
            self.assertNotIn("Facts from source data", text, name)
            self.assertIn("UNABLE TO DETERMINE", text, name)
        self.assertIn(pipeline.UNABLE_EN, (run / "digest.md").read_text(encoding="utf-8"))
        self.assertIn(REASON, (run / "digest.md").read_text(encoding="utf-8"))

    def test_the_harness_judges_the_case_as_expected(self):
        case = {"id": "regress-name-id-3446", "split": "regression", "input": "logs/stress/F41/input",
                "expected": {"outcome": "unable_to_determine"}}
        rec = evaluate.run_case(case, "template")
        self.assertEqual((rec["actual_outcome"], rec["outcome_ok"], rec["digest_says_unable"], rec["published"]),
                         ("unable_to_determine", True, True, False))

    def test_a_name_on_a_municipality_without_a_warning_is_refused_too(self):
        raw = fetch.load_dir(ORIGINAL)
        lom = next(m for m in innlandet(raw, "landslide")["MunicipalityList"] if m["Id"] == "3434")
        self.assertEqual({w["ActivityLevel"] for w in lom["WarningList"]}, {"1"})  # green on all three days
        lom["Name"] = "Skjåk"
        with self.assertRaisesRegex(pipeline.DataQualityError, "landslide: .*3434 named 'Skjåk', expected 'Lom'"):
            self.check(raw)

    def test_another_spelling_of_the_right_name_is_refused(self):
        for name in ("gran", "Gran ", "Gran kommune", "", None):
            raw = fetch.load_dir(ORIGINAL)
            next(m for m in innlandet(raw, "flood")["MunicipalityList"] if m["Id"] == "3446")["Name"] = name
            with self.subTest(name=name), self.assertRaisesRegex(pipeline.DataQualityError, "expected 'Gran'"):
                self.check(raw)

    def test_an_id_the_reference_list_does_not_have_is_refused(self):
        raw = fetch.load_dir(ORIGINAL)
        munis = innlandet(raw, "flood")["MunicipalityList"]
        extra = copy.deepcopy(next(m for m in munis if m["Id"] == "3446"))
        extra["Id"] = "3499"  # Gran's warnings once more, under an id of no municipality and the name of a real one
        extra["Name"] = "Hamar"
        munis.append(extra)
        with self.assertRaisesRegex(pipeline.DataQualityError, "3499 named 'Hamar', id not in the list"):
            self.check(raw)

    def test_the_same_id_listed_twice_with_two_names_is_refused(self):
        raw = fetch.load_dir(ORIGINAL)
        munis = innlandet(raw, "flood")["MunicipalityList"]
        twin = copy.deepcopy(next(m for m in munis if m["Id"] == "3446"))
        twin["Name"] = "Hamar"
        munis.append(twin)
        with self.assertRaisesRegex(pipeline.DataQualityError, REASON):
            self.check(raw)

    def test_every_stored_input_names_its_municipalities_as_the_reference_list_does(self):
        folders = sorted(p.parent for p in (ROOT / "data").rglob("flood.json"))
        self.assertGreaterEqual(len(folders), 37)
        checked = 0
        for folder in folders:
            try:
                raw = fetch.load_dir(folder)
            except Exception:  # the fixture that is cut off on purpose
                continue
            _, stats = normalize.normalize(raw)
            for hazard, given in stats["names"].items():
                with self.subTest(folder=folder.name, hazard=hazard):
                    self.assertEqual(pipeline.wrong_names((mid, n) for mid, names in given.items() for n in names), [])
                    self.assertEqual(len(given), 46)
            checked += 1
        self.assertGreaterEqual(checked, 36)

    def test_the_reference_list_gives_every_name_to_one_id(self):
        names = list(config.expected_municipalities().values())
        self.assertEqual(len(set(names)), len(names))  # the evaluator turns a heading back into an id by its name


class EvaluatorTests(unittest.TestCase):
    """The evaluator reads a heading with the reference list, so it does not need the input check to have refused."""

    @classmethod
    def setUpClass(cls):
        cls.want = evaluate.oracle(fetch.load_dir(INPUT))
        with zipfile.ZipFile(BEFORE / "run.zip") as z:
            cls.items = json.loads(z.read("items.json"))
            cls.files = {"md": z.read("digest.md").decode("utf-8"), "html": z.read("digest.html").decode("utf-8")}

    def test_the_older_output_shows_grans_days_under_hamar(self):
        self.assertEqual([(i["municipality_id"], i["municipality_name"]) for i in self.items],
                         [("3446", "Hamar"), ("3449", "Sør-Aurdal")])
        for fmt, text in self.files.items():
            shown = {(b["municipality"], b["hazard"]): [d[0] for d in b["days"]] for b in evaluate.shown_facts(text, fmt)}
            self.assertEqual(shown, {("Hamar", "flood"): ["2025-10-03", "2025-10-04", "2025-10-05"],
                                     ("Sør-Aurdal", "landslide"): ["2025-10-04"]}, fmt)
            self.assertNotIn("## Gran", text)
            self.assertNotIn("<h2>Gran", text)

    def test_the_wrong_heading_is_counted_in_both_files(self):
        for fmt, text in self.files.items():
            for items in (self.items, None):  # the run's own items can no longer vouch for the heading
                chk = evaluate.check_shown(text, fmt, self.want, items)
                wrong = {k: v for k, v in chk["counts"].items() if k != "correct" and v}
                with self.subTest(fmt=fmt, items=items is not None):
                    self.assertEqual(chk["counts"]["correct"], 1)  # the landslide day of Sør-Aurdal
                    self.assertEqual(wrong, {"extra": 3, "missing": 3, "heading_max_wrong": 1})
                    self.assertEqual(sorted(e[0] for e in chk["examples"]["extra"]), ["3403-flood"] * 3)
                    self.assertEqual(sorted(e[0] for e in chk["examples"]["missing"]), ["3446-flood"] * 3)

    def test_the_readable_copies_are_the_files_of_the_run(self):
        for fmt, name in (("md", "digest.md"), ("html", "digest.html")):
            copy_ = (BEFORE / name).read_text(encoding="utf-8")
            self.assertEqual(copy_.splitlines(), self.files[fmt].splitlines(), name)

    def test_a_heading_the_reference_list_does_not_have_is_unknown(self):
        text = self.files["md"].replace("## Hamar — flood", "## Hamarr — flood")
        counts = evaluate.check_shown(text, "md", self.want)["counts"]
        self.assertEqual((counts["unknown_heading"], counts["correct"], counts["missing"]), (1, 1, 3))

    def test_the_unaltered_case_is_still_counted_as_before(self):
        case = {"id": "real-2025-10-03", "split": "dev", "input": "data/cases/real/2025-10-03",
                "expected": {"outcome": "digest"}}
        rec = evaluate.run_case(case, "template")
        self.assertEqual((rec["actual_outcome"], rec["fact_pairs_correct"], rec["fact_pairs_expected"]), ("digest", 4, 4))
        for fmt in ("md", "html"):
            c = rec[f"shown_{fmt}"]
            self.assertEqual((c["correct"], sum(v for k, v in c.items() if k != "correct")), (4, 0), fmt)


class ApprovalAndExportTests(Sandbox):
    """A digest made before the repair is neither approved nor exported, although its files match their hashes."""

    def setUp(self):
        super().setUp()
        self.run_dir = config.OUT_DIR / "run_F41_wrong_heading"
        with zipfile.ZipFile(BEFORE / "run.zip") as z:
            z.extractall(self.run_dir)
        self.log = json.loads((self.run_dir / "log.json").read_text(encoding="utf-8"))

    def test_the_stored_run_is_as_the_older_code_wrote_it(self):
        self.assertEqual((self.log["ok"], self.log["status"], self.log["outcome"]), (True, "pending_approval", "digest"))
        recorded = {**self.log["digest_sha256"], **self.log["data_sha256"]}
        for name in pipeline.RUN_FILES:  # so the refusals below do not come from the hash check
            self.assertEqual(recorded[name], pipeline._sha256(self.run_dir / name), name)

    def test_approval_is_refused_and_nothing_is_published(self):
        with self.assertRaisesRegex(pipeline.Halted, REASON):
            pipeline.approve(self.run_dir)
        self.assertFalse((config.OUT_DIR / "published").exists())
        self.assertEqual(json.loads((self.run_dir / "log.json").read_text(encoding="utf-8"))["status"], "pending_approval")

    def test_a_run_approved_before_the_repair_is_not_exported(self):
        approved = json.loads((BEFORE / "approved_log.json").read_text(encoding="utf-8"))
        self.assertEqual(approved["status"], "approved")
        (self.run_dir / "log.json").write_text(json.dumps(approved), encoding="utf-8")
        with self.assertRaisesRegex(pipeline.Halted, REASON):
            app.export_run(self.run_dir)
        app.SCENARIOS = [("name-id", approved["source"], "F41", "")]
        feed = json.loads((app.export() / "name-id.json").read_text(encoding="utf-8"))
        self.assertEqual(feed["status"], "failed")
        self.assertIn(REASON, feed["reason"])
        self.assertNotIn("warnings", feed)
        self.assertNotIn("Hamar", json.dumps({k: v for k, v in feed.items() if k != "reason"}, ensure_ascii=False))

    def test_a_run_with_the_right_names_is_still_approved_and_exported(self):
        run = pipeline.run("template", ORIGINAL)
        target = pipeline.approve(run)
        self.assertIn("## Gran — flood (highest level 3)", target.read_text(encoding="utf-8"))
        feed = app.export_run(run)
        self.assertEqual([(w["municipality_id"], w["municipality"]) for w in feed["warnings"]],
                         [("3446", "Gran"), ("3449", "Sør-Aurdal")])


class StoredRerunTests(unittest.TestCase):
    """The development and the stress evaluation were run again on the repaired code and are kept beside the case.
    They are a record of that one run: the numbers the paper reports stay those of the folders under eval/results/."""

    COUNTS = ("cases", "outcome_correct", "false_all_clear", "incomplete_reported_as_unable", "unable_shown_in_digest",
              "valid_input_rejected", "fact_pairs_correct", "fact_pairs_missing", "fact_pairs_extra",
              "rendered_pairs_correct", "rendered_pairs_wrong", "html_pairs_correct", "html_pairs_wrong",
              "shown_errors_by_kind", "flags_correct", "published_without_human", "validator_bad_text_accepted",
              "validator_good_text_rejected")

    def test_the_reruns_verify_and_give_the_counts_of_the_stored_evaluations(self):
        for split, stored in (("dev", "20261202_154205_template_dev"), ("stress", "20261202_161733_template_stress")):
            folders = sorted((F41 / "evaluations").glob(f"*_template_{split}"))
            self.assertEqual(len(folders), 1, split)
            self.assertEqual(evaluate.verify_manifest(folders[0]), [], split)
            new = json.loads((folders[0] / "results.json").read_text(encoding="utf-8"))
            old = json.loads((ROOT / "eval" / "results" / stored / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(new["meta"]["context_sha256"], old["meta"]["context_sha256"], split)
            for key, name in (("cases_sha256", "cases.json"), ("validator_cases_sha256", "validator_cases.json")):
                # the same case file and sentence file; a run on Windows recorded the hash of the CRLF bytes (F37)
                forms = evaluate._line_end_forms(ROOT / "eval" / name)
                self.assertIn(new["meta"][key], forms, (split, key))
                self.assertIn(old["meta"][key], forms, (split, key))
            for key in self.COUNTS:
                with self.subTest(split=split, key=key):
                    self.assertEqual(new["metrics"][key], old["metrics"][key])
            self.assertEqual([c["id"] for c in new["cases"]], [c["id"] for c in old["cases"]], split)
            for a, b in zip(new["cases"], old["cases"]):  # case by case: outcome and what both rendered files show
                for key in ("actual_outcome", "outcome_ok", "shown_md", "shown_html", "flags_actual"):
                    self.assertEqual(a.get(key), b.get(key), (split, a["id"], key))


if __name__ == "__main__":
    unittest.main()
