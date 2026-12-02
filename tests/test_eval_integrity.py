import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hazard import __main__ as cli, evaluate, validate  # noqa: E402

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


class LineEndTests(unittest.TestCase):
    """F37: git stores results.json and summary.md with LF, a run on Windows listed the hash of the CRLF bytes."""

    FLAT = ("results.json", "summary.md")

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name).resolve()
        cls.made = evaluate.evaluate("template", "dev", ["synthetic-mixed"], results_root=cls.base / "made")

    def folder(self):
        """A fresh copy of the evaluation, as it was written."""
        dest = Path(tempfile.mkdtemp(dir=self.base)).resolve() / "result"
        shutil.copytree(self.made, dest)
        return dest

    @staticmethod
    def convert(out, names, crlf):
        for n in names:
            data = (out / n).read_bytes().replace(b"\r\n", b"\n")
            (out / n).write_bytes(data.replace(b"\n", b"\r\n") if crlf else data)

    def test_new_evaluation_writes_lf_only(self):
        for n in (*self.FLAT, "manifest.json"):
            data = (self.made / n).read_bytes()
            self.assertIn(b"\n", data, n)
            self.assertNotIn(b"\r\n", data, n)

    def test_untouched_folder_has_no_line_end_differences(self):
        out = self.folder()
        self.assertEqual(evaluate.verify_manifest(out), [])
        self.assertEqual(evaluate.line_end_differences(out), [])

    def test_crlf_and_lf_versions_verify_and_are_named(self):
        for crlf in (True, False):
            out = self.folder()
            self.convert(out, self.FLAT, crlf=crlf)
            self.assertEqual(evaluate.verify_manifest(out), [], crlf)
            # the folder was written with LF, so only the CRLF version differs from what the manifest lists
            self.assertEqual(evaluate.line_end_differences(out), sorted(self.FLAT) if crlf else [], crlf)

    def test_manifest_listing_crlf_bytes_accepts_the_lf_files(self):
        out = self.folder()
        self.convert(out, self.FLAT, crlf=True)
        evaluate.write_manifest(out)  # lists the CRLF bytes, as the stored runs do
        self.assertEqual(evaluate.verify_manifest(out), [])
        self.assertEqual(evaluate.line_end_differences(out), [])
        self.convert(out, self.FLAT, crlf=False)
        self.assertEqual(evaluate.verify_manifest(out), [])
        self.assertEqual(evaluate.line_end_differences(out), sorted(self.FLAT))

    def test_only_the_converted_file_is_named(self):
        out = self.folder()
        self.convert(out, ["summary.md"], crlf=True)
        self.assertEqual(evaluate.verify_manifest(out), [])
        self.assertEqual(evaluate.line_end_differences(out), ["summary.md"])

    def test_edit_is_still_reported_with_and_without_converted_line_ends(self):
        for crlf in (False, True):
            out = self.folder()
            text = (out / "results.json").read_bytes().decode("utf-8")
            self.assertIn("synthetic-mixed", text)
            (out / "results.json").write_bytes(text.replace("synthetic-mixed", "synthetic-mixeD", 1).encode("utf-8"))
            if crlf:
                self.convert(out, self.FLAT, crlf=True)
            self.assertEqual(evaluate.verify_manifest(out), ["changed: results.json"], crlf)

    def test_zip_member_is_compared_byte_for_byte(self):
        out = self.folder()
        with zipfile.ZipFile(out / "cases.zip") as z:
            members = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        name = "cases/synthetic-mixed/run/digest.md"
        self.assertIn(b"\n", members[name])
        members[name] = members[name].replace(b"\n", b"\r\n")
        with zipfile.ZipFile(out / "cases.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in members.items():
                z.writestr(n, data)
        self.assertEqual(evaluate.verify_manifest(out), [f"changed: {name}"])
        self.assertEqual(evaluate.line_end_differences(out), [])

    def test_unpacked_case_file_is_compared_byte_for_byte(self):
        out = self.folder()
        shutil.unpack_archive(out / "cases.zip", out)
        f = out / "cases" / "synthetic-mixed" / "run" / "digest.md"
        f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(evaluate.verify_manifest(out), ["changed: cases/synthetic-mixed/run/digest.md"])

    def run_cli(self, out):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["eval-verify", str(out)])
        return code, buf.getvalue()

    def test_cli_accepts_converted_line_ends_and_says_so(self):
        out = self.folder()
        code, text = self.run_cli(out)
        self.assertEqual(code, 0)
        self.assertNotIn("line ends differ", text)
        self.convert(out, self.FLAT, crlf=True)
        code, text = self.run_cli(out)
        self.assertEqual(code, 0)
        self.assertIn("OK", text)
        self.assertIn("line ends differ from the run's in: results.json, summary.md", text)
        self.assertIn("the content is the same", text)

    def test_cli_fails_on_an_edited_folder(self):
        out = self.folder()
        f = out / "summary.md"
        f.write_bytes(f.read_bytes() + b"x")
        self.convert(out, self.FLAT, crlf=True)
        code, text = self.run_cli(out)
        self.assertEqual(code, 1)
        self.assertIn("changed: summary.md", text)
        self.assertNotIn("line ends differ", text)


class StoredEvaluationsTests(unittest.TestCase):
    """Every evaluation kept under eval/results/ verifies against its manifest, also in a fresh clone."""

    def test_every_stored_folder_verifies(self):
        folders = sorted(p.parent for p in (ROOT / "eval" / "results").glob("*/manifest.json"))
        self.assertGreaterEqual(len(folders), 9)
        for folder in folders:
            with self.subTest(folder=folder.name):
                self.assertEqual(evaluate.verify_manifest(folder), [])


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
