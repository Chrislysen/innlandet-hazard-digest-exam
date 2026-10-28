import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import evaluate, validate  # noqa: E402

ITEMS = [{"id": "3403-flood", "municipality_name": "Hamar", "hazard": "flood"}]
WANT = {"3403-flood": {"2026-10-29": 2, "2026-10-30": 3}}
GOOD = ("## Hamar — flood (highest level 3)\n**Facts from source data:** flom / flood · per dag / by day: "
        "2026-10-29 gult/yellow (2) · 2026-10-30 oransje/orange (3)\n")


def counts(text, fmt="md", want=WANT):
    return evaluate.check_shown(text, fmt, want, ITEMS)["counts"]


class ShownFactsTests(unittest.TestCase):
    """Second external review, finding C: the displayed-facts check must catch every kind of wrong line."""

    def errors(self, c):
        return {k: v for k, v in c.items() if k != "correct" and v}

    def test_correct_digest_has_no_errors(self):
        c = counts(GOOD)
        self.assertEqual((c["correct"], self.errors(c)), (2, {}))

    def test_wrong_colour_label_is_caught(self):
        self.assertEqual(counts(GOOD.replace("gult/yellow (2)", "rød/red (2)"))["label_wrong"], 1)
        self.assertEqual(counts(GOOD.replace("gult/yellow (2)", "banana/apple (2)"))["label_wrong"], 1)

    def test_wrong_heading_maximum_is_caught(self):
        self.assertEqual(counts(GOOD.replace("highest level 3", "highest level 4"))["heading_max_wrong"], 1)

    def test_dropped_extra_duplicate_and_conflicting_days(self):
        self.assertEqual(counts(GOOD.replace(" · 2026-10-30 oransje/orange (3)", ""))["missing"], 1)
        self.assertEqual(counts(GOOD.replace("(3)\n", "(3) · 2026-10-31 gult/yellow (2)\n"))["extra"], 1)
        self.assertEqual(counts(GOOD.replace("(3)\n", "(3) · 2026-10-30 oransje/orange (3)\n"))["duplicate"], 1)
        self.assertEqual(counts(GOOD.replace("(3)\n", "(3) · 2026-10-30 gult/yellow (2)\n"))["conflicting"], 1)

    def test_more_than_ten_errors_are_all_counted(self):
        want = {"3403-flood": {f"2026-11-{d:02d}": 2 for d in range(1, 21)}}
        line = " · ".join(f"2026-11-{d:02d} oransje/orange (3)" for d in range(1, 21))
        text = f"## Hamar — flood (highest level 2)\n**Facts from source data:** x: {line}\n"
        chk = evaluate.check_shown(text, "md", want, ITEMS)
        self.assertEqual(chk["counts"]["wrong_level"], 20)  # before: the list was cut at 10 and then counted
        self.assertEqual(len(chk["examples"]["wrong_level"]), 10)

    def test_html_is_checked_too(self):
        page = ('<section><h2>Hamar <span class="b">flood · highest level 3</span></h2><p><small><b>Facts from source '
                'data:</b> flom / flood · per dag / by day: 2026-10-29 gult/yellow (2) · 2026-10-30 rødt/red (3)'
                '</small></p></section>')
        c = counts(page, "html")
        self.assertEqual((c["correct"], c["label_wrong"]), (2, 1))


class SplitIsolationTests(unittest.TestCase):
    """Finding B: a development run must not execute held-out validator sentences at all."""

    def test_dev_run_never_validates_heldout_sentences(self):
        item = {"id": "3403-flood", "municipality_id": "3403", "municipality_name": "Hamar", "hazard": "flood",
                "days": [{"date": "2026-10-29", "level": 2}], "texts": []}
        cases = [{"id": f"{s}-{k}", "contract": validate.CONTRACT, "item": item, "field": "text_nb",
                  "text": f"MARK-{s}-{k} Hamar: NVE varsler fare for flom.", "should_accept": True, "why": "",
                  "split": s} for s in ("dev", "heldout") for k in range(2)]
        seen = []
        real = validate.validate

        def spy(items, draft):
            seen.append(draft["entries"][0]["text_nb"])
            return real(items, draft)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "v.json"
            p.write_text(json.dumps({"cases": cases}), encoding="utf-8")
            with mock.patch.object(evaluate.validate, "validate", spy):
                recs = evaluate.run_validator_cases(p, "dev")
        self.assertEqual(len(recs), 2)
        self.assertEqual(len(seen), 2)
        self.assertFalse([t for t in seen if "heldout" in t])


class EvidenceRetentionTests(unittest.TestCase):
    """Finding A: an evaluation keeps every case's full run and detects later edits."""

    def test_runs_are_kept_and_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = evaluate.evaluate("template", "dev", ["synthetic-mixed", "fault-truncated"], results_root=Path(tmp))
            self.assertEqual(evaluate.verify_manifest(out), [])
            self.assertTrue((out / "cases.zip").exists())
            shutil.unpack_archive(out / "cases.zip", out)  # unpacked or zipped, the same files must verify
            self.assertEqual(evaluate.verify_manifest(out), [])
            run = out / "cases" / "synthetic-mixed" / "run"
            for name in ("log.json", "items.json", "draft.json", "digest.md", "digest.html"):
                self.assertTrue((run / name).exists(), name)
            self.assertTrue((out / "cases" / "fault-truncated" / "run" / "digest.md").exists())  # unable notice kept
            res = json.loads((out / "results.json").read_text(encoding="utf-8"))
            mixed = next(r for r in res["cases"] if r["id"] == "synthetic-mixed")
            self.assertEqual(mixed["artifacts"], "synthetic-mixed/run")
            self.assertFalse(mixed["published"])
            self.assertEqual(mixed["shown_md"]["correct"], mixed["fact_pairs_expected"])
            (run / "digest.md").write_text("edited", encoding="utf-8")
            self.assertEqual(evaluate.verify_manifest(out), ["changed: cases/synthetic-mixed/run/digest.md"])


class ReviewRecordTests(unittest.TestCase):
    """A reviewer's verdict counts only for the exact label it was given for."""

    def test_changed_label_makes_the_verdict_stale(self):
        from hazard import review
        case = {"id": "x", "expected": {"outcome": "digest"}, "reviewed_by": []}
        reviews = {"x": {"Sindre": {"verdict": "agree", "content_sha256": review.label_hash(case)}}}
        self.assertEqual(review.status(case, reviews)["reviewed_by"], ["Sindre"])
        case["expected"]["outcome"] = "all_clear"
        st = review.status(case, reviews)
        self.assertEqual((st["reviewed_by"], st["review_stale_by"]), ([], ["Sindre"]))

    def test_disagreement_is_counted_separately(self):
        from hazard import review
        case = {"id": "x", "expected": {"outcome": "digest"}}
        reviews = {"x": {"Sindre": {"verdict": "disagree", "note": "n", "content_sha256": review.label_hash(case)}}}
        self.assertEqual(review.status(case, reviews)["review_disputed_by"], ["Sindre"])

    def test_unknown_except_id_is_refused(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import record_review
        with mock.patch.object(record_review.subprocess, "run") as sub, \
                mock.patch.object(record_review.review, "REVIEWS", Path(tempfile.gettempdir()) / "never-written.json"):
            with self.assertRaises(SystemExit) as cm:
                record_review.main(["--by", "T", "--agree-all", "--except", "no-such-case"])
        self.assertIn("no-such-case", str(cm.exception))
        sub.assert_not_called()


if __name__ == "__main__":
    unittest.main()
