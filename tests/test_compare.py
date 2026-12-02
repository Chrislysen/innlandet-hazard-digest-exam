"""The blind comparison: sheet and rater page, merging returned answers, and the exact paired test.

Everything runs on a small synthetic run built in a temp folder; no result folder of the repository is read.
"""
import contextlib
import csv
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from fractions import Fraction
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import add_ratings  # noqa: E402
import make_comparison_sheet as mcs  # noqa: E402
import score_comparison as sc  # noqa: E402

RUN_NAME = "20260101_000000_claude_synthetic"
HEADER = ["id", "text", "rater", "advice", "added", "clear", "useful", "nb_en", "note"]
ODD = 'Tekst med "sitat", komma </script><!-- og æøå\nlinje to'  # must survive the page as plain text


def make_run(base: Path, n_cases=3, per_case=3) -> Path:
    """A run folder with cases.zip in the shape make_comparison_sheet reads (invented warnings, no real text)."""
    run = base / RUN_NAME
    run.mkdir(parents=True)
    with zipfile.ZipFile(run / "cases.zip", "w") as z:
        for c in range(n_cases):
            items, entries = [], []
            for k in range(per_case):
                iid = f"{3400 + c}{k}-{'flood' if k % 2 == 0 else 'landslide'}"
                items.append({"id": iid, "municipality_id": f"{3400 + c}{k}", "municipality_name": f"Sted{c}{k}",
                              "hazard": "flood" if k % 2 == 0 else "landslide", "max_level": 2,
                              "days": [{"date": "2026-01-01", "level": 2}], "texts": [f"Kilde {c}{k}"],
                              "official": [{"main": "x", "advice": f"Rad nummer {c}{k}: hold deg unna elva."}]})
                entries.append({"id": iid, "municipality_id": f"{3400 + c}{k}", "hazard": items[-1]["hazard"],
                                "max_level": 2,
                                "text_nb": ODD if (c, k) == (0, 0) else f"Norsk modelltekst {c}{k}.",
                                "text_en": f"English model text {c}{k}."})
            z.writestr(f"cases/case-{c}/run/items.json", json.dumps(items))
            z.writestr(f"cases/case-{c}/run/draft.json", json.dumps({"backend": "claude", "entries": entries}))
        z.writestr("cases/case-t/run/items.json", "[]")  # a case without an agent draft is skipped
        z.writestr("cases/case-t/run/draft.json", json.dumps({"backend": "template", "entries": []}))
    return run


class Synthetic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.run_dir = make_run(self.tmp)

    def sheet(self, name="out", seed=None, n=6) -> Path:
        out = self.tmp / name
        args = [str(self.run_dir), "--n", str(n), "--out", str(out)] + (["--seed", str(seed)] if seed else [])
        with contextlib.redirect_stdout(io.StringIO()):
            mcs.main(args)
        return out

    def page_data(self, out: Path) -> dict:
        html = (out / "rate.html").read_text(encoding="utf-8")
        m = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
        return json.loads(m.group(1))

    def returned(self, out: Path, rater="R1", name=None, at=None, **over) -> Path:
        """A valid returned file for the sheet: every pair once, some answers left empty."""
        rows = []
        with (out / "ratings.csv").open(encoding="utf-8", newline="") as f:
            pairs = [(r["id"], r["text"]) for r in csv.DictReader(f)]
        for i, (wid, t) in enumerate(pairs):
            rows.append({"id": wid, "text": t, "rater": rater, "advice": str(i % 3), "added": str(i % 2),
                         "clear": str(1 + i % 5), "useful": "" if i % 4 == 0 else str(1 + (i + 2) % 5),
                         "nb_en": "2", "note": 'a "b", c\nd' if i == 1 else ""})
        rows[0].update(over)
        for i, extra in (at or {}).items():   # changes to other rows, by position
            rows[i].update(extra)
        p = out / (name or f"returned_{rater}.csv")
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=HEADER)
            w.writeheader()
            w.writerows(rows)
        return p


class SheetAndPageTests(Synthetic):
    def test_files_written_to_out(self):
        out = self.sheet()
        for name in ("SHEET.md", "KEY.json", "ratings.csv", "rate.html"):
            self.assertTrue((out / name).is_file(), name)
        self.assertFalse((ROOT / "eval" / "compare" / RUN_NAME).exists())
        with (out / "ratings.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(list(rows[0]), HEADER)
        self.assertEqual(len(rows), 12)
        self.assertEqual(len(json.loads((out / "KEY.json").read_text(encoding="utf-8"))), 6)
        self.assertEqual(add_ratings.HEADER, HEADER)

    def test_same_seed_same_files_other_seed_differs(self):
        a, b, c = self.sheet("a", seed=7), self.sheet("b", seed=7), self.sheet("c", seed=8)
        for name in ("SHEET.md", "KEY.json", "ratings.csv", "rate.html"):
            self.assertEqual((a / name).read_bytes(), (b / name).read_bytes(), name)
        self.assertNotEqual((a / "KEY.json").read_bytes(), (c / "KEY.json").read_bytes())

    def test_every_text_of_the_sheet_is_in_the_page(self):
        out = self.sheet(n=9)   # all nine warnings, so the awkward text is in
        sheet = (out / "SHEET.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        html = (out / "rate.html").read_text(encoding="utf-8")
        data = self.page_data(out)
        self.assertEqual(len(data["warnings"]), 9)
        for w in data["warnings"]:
            texts = [w["advice"], w["A"]["nb"], w["A"]["en"], w["B"]["nb"], w["B"]["en"]]
            for t in texts:
                self.assertIn(t, sheet)       # the page shows what the sheet shows
                if "<" not in t:
                    self.assertIn(t, html)    # plain text appears as it is; the rest is escaped in the data block
            self.assertIn(f"## {w['id']} · {w['place']}", sheet)
        self.assertTrue(any(ODD in (w["A"]["nb"], w["B"]["nb"]) for w in data["warnings"]))
        # the JSON block cannot be closed early by a text
        self.assertEqual(html.count("</script"), html.count("<script"))

    def test_page_reveals_nothing_from_the_key(self):
        out = self.sheet()
        html = (out / "rate.html").read_text(encoding="utf-8")
        low = html.lower()
        key = json.loads((out / "KEY.json").read_text(encoding="utf-8"))
        for tid, k in key.items():
            self.assertFalse(k["case"] in html, k["case"])
            self.assertFalse(k["item"] in html, k["item"])
        for word in (RUN_NAME, "claude", "agent", "key.json", "http://", "https://", "//cdn"):
            self.assertFalse(word in low, word)   # not assertNotIn: a failure would print the whole page
        for tag in ("<link", "<img", "@import", "src=", "fetch(", "XMLHttpRequest"):
            self.assertFalse(tag in html, tag)
        # per warning the page holds the sheet's fields and nothing else
        for w in self.page_data(out)["warnings"]:
            self.assertEqual(set(w), {"id", "place", "hazard", "advice", "A", "B"})
            self.assertEqual(set(w["A"]), {"nb", "en"})
        self.assertEqual([q["key"] for q in self.page_data(out)["questions"]], [k for k, _ in mcs.QUESTIONS])

    def test_page_wording(self):
        html = (self.sheet() / "rate.html").read_text(encoding="utf-8")
        for s in ("Vurdering av to sammendrag", "Din kode (for eksempel R1)", "Offisielle råd fra NVE", "Last ned svarene",
                  "Kopier svarene", "Disse varslene mangler svar:", "Merknad (valgfritt)", "prefers-reduced-motion",
                  "Beholder sammendraget de offisielle rådene, uten at noe viktig er utelatt?",
                  "Forteller sammendraget leseren mer enn at «det er et varsel»?"):
            self.assertIn(s, html)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_page_csv_builder(self):
        html = (self.sheet() / "rate.html").read_text(encoding="utf-8")
        code = html.split("/* csv:start */")[1].split("/* csv:end */")[0]
        ans = {"W01": {"A": {"advice": "2", "clear": "5", "note": 'sier "hei", og\nlinje to'}, "B": {"added": "1"}},
               "W03": {"B": {"nb_en": "0", "note": "enkel"}}}
        js = code + "\nconsole.log(JSON.stringify(buildCsv('R7'," + json.dumps(ans) + ",['W01','W02','W03']," + \
            json.dumps([k for k, _ in mcs.QUESTIONS]) + ")));"
        f = self.tmp / "csv_check.js"
        f.write_text(js, encoding="utf-8")
        res = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        text = json.loads(res.stdout)
        rows = list(csv.reader(io.StringIO(text, newline="")))
        self.assertEqual(rows[0], HEADER)
        self.assertEqual(len(rows), 1 + 2 * 3)
        self.assertEqual([r[:3] for r in rows[1:]], [[w, t, "R7"] for w in ("W01", "W02", "W03") for t in "AB"])
        self.assertEqual(rows[1], ["W01", "A", "R7", "2", "", "5", "", "", 'sier "hei", og\nlinje to'])
        self.assertEqual(rows[2], ["W01", "B", "R7", "", "1", "", "", "", ""])
        self.assertEqual(rows[3], ["W02", "A", "R7", "", "", "", "", "", ""])
        self.assertEqual(rows[6], ["W03", "B", "R7", "", "", "", "", "0", "enkel"])
        self.assertIn('"sier ""hei"", og\nlinje to"', text)
        # what the page returns is accepted by add_ratings (here for a one-warning sheet)
        out = self.sheet("one", n=1)
        ids = [w["id"] for w in self.page_data(out)["warnings"]]
        js2 = code + "\nconsole.log(JSON.stringify(buildCsv('R2',{},['" + ids[0] + "'],[" + \
            ",".join(json.dumps(k) for k, _ in mcs.QUESTIONS) + "])));"
        f.write_text(js2, encoding="utf-8")
        res = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        back = out / "pasted.txt"
        back.write_text(json.loads(res.stdout), encoding="utf-8", newline="")
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            add_ratings.main([str(out), str(back)])
        self.assertIn("R2: 0 of 10 answers filled in", buf.getvalue())


class AddRatingsTests(Synthetic):
    def setUp(self):
        super().setUp()
        self.out = self.sheet()
        (self.out / "KEY.json").unlink()   # add_ratings must not need the key

    def add(self, *files, replace=False):
        args = [str(self.out)] + [str(f) for f in files] + (["--replace"] if replace else [])
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            add_ratings.main(args)
        return buf.getvalue()

    def rows(self):
        with (self.out / "ratings.csv").open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def test_accepts_valid_file_and_drops_empty_rows(self):
        said = self.add(self.returned(self.out, "R1"))
        rows = self.rows()
        self.assertEqual(len(rows), 12)
        self.assertEqual({r["rater"] for r in rows}, {"R1"})
        self.assertEqual(rows[1]["note"], 'a "b", c\nd')
        self.assertRegex(said, r"R1: \d+ of 60 answers filled in")
        self.add(self.returned(self.out, "R2"))
        self.assertEqual(len(self.rows()), 24)

    def test_pasted_text_file_with_bom_and_blank_lines(self):
        p = self.returned(self.out, "R3")
        txt = self.out / "pasted.txt"
        txt.write_bytes(b"\xef\xbb\xbf" + p.read_bytes().replace(b"\r\n", b"\n") + b"\n\n")
        self.add(txt)
        self.assertEqual({r["rater"] for r in self.rows()}, {"R3"})

    def test_rejects_bad_values_and_leaves_ratings_untouched(self):
        before = (self.out / "ratings.csv").read_bytes()
        for field, value in (("advice", "3"), ("added", "2"), ("clear", "0"), ("useful", "6"), ("nb_en", "-1"),
                             ("clear", "2.5"), ("useful", "abc")):
            with self.subTest(field=field, value=value), self.assertRaises(SystemExit) as cm:
                self.add(self.returned(self.out, "R9", **{field: value}))
            self.assertIn(field, str(cm.exception))
        self.assertEqual((self.out / "ratings.csv").read_bytes(), before)

    def test_rejects_unknown_id_wrong_header_missing_and_repeated_rows(self):
        good = self.returned(self.out, "R4")
        lines = good.read_text(encoding="utf-8").splitlines(keepends=True)
        cases = {
            "unknown id": [lines[0], lines[1].replace(lines[1].split(",")[0], "W99", 1)] + lines[2:],
            "wrong header": [lines[0].replace("nb_en", "nben")] + lines[1:],
            "missing row": lines[:-1],
            "repeated row": lines + [lines[1]],
            "empty file": [],
        }
        for name, content in cases.items():
            p = self.out / "bad.csv"
            p.write_text("".join(content), encoding="utf-8", newline="")
            with self.subTest(name), self.assertRaises(SystemExit):
                self.add(p)
        self.assertEqual(self.rows()[0]["rater"], "")

    def test_exactly_one_rater_per_file(self):
        good = self.returned(self.out, "R5", at={3: {"rater": "R6"}})
        with self.assertRaises(SystemExit) as cm:
            self.add(good)
        self.assertIn("one rater", str(cm.exception))

    def test_duplicate_rater_refused_unless_replace(self):
        self.add(self.returned(self.out, "R1"))
        again = self.returned(self.out, "R1", name="again.csv", advice="2", clear="4")
        with self.assertRaises(SystemExit) as cm:
            self.add(again)
        self.assertIn("already", str(cm.exception))
        with self.assertRaises(SystemExit):
            self.add(self.returned(self.out, "r1", name="lower.csv"))        # the same code in another case
        self.add(again, replace=True)
        rows = self.rows()
        self.assertEqual(len(rows), 12)
        self.assertEqual((rows[0]["advice"], rows[0]["clear"]), ("2", "4"))

    def test_same_code_twice_in_one_call_refused(self):
        a = self.returned(self.out, "R1")
        b = self.out / "copy.csv"
        b.write_bytes(a.read_bytes())
        with self.assertRaises(SystemExit):
            self.add(a, b)


def old_sign_flip_p(diffs, scale=12):
    """The formula before the change, kept here to show that two raters give the same value."""
    from collections import defaultdict
    xs = [round(abs(x) * scale) for x in diffs if round(x * scale) != 0]
    if not xs:
        return 1.0
    counts = {0: 1}
    for x in xs:
        nxt = defaultdict(int)
        for total, c in counts.items():
            nxt[total + x] += c
            nxt[total - x] += c
        counts = nxt
    observed = abs(sum(round(x * scale) for x in diffs))
    return sum(c for total, c in counts.items() if abs(total) >= observed) / 2 ** len(xs)


class SignFlipTests(unittest.TestCase):
    def test_three_raters(self):
        # means 1/3, -1/3, 2/3, 1/3 -> integers 1, -1, 2, 1 (scale 3). Observed |sum| = 3. Of the 16 sign patterns,
        # |+-1 +-1 +-2 +-1| >= 3 happens for 8 (total = 5 - 2s, s = sum of the flipped values: s in {0,1} gives 1+3, s in {4,5} gives 3+1).
        diffs = [1 / 3, -1 / 3, 2 / 3, 1 / 3]
        self.assertEqual(sc.sign_flip_p(diffs), 8 / 16)

    def test_five_raters(self):
        # means 2/5, 2/5, -1/5, -1/5 -> integers 2, 2, -1, -1 (scale 5). Observed |sum| = 2. If the two 2s have the
        # same sign (8 of 16 patterns) |total| is at least 4 - 2 = 2; if they differ (8 patterns) the total is +-1 +-1,
        # which reaches 2 in half of them (4 patterns). 12 of 16 = 0.75. The old scale 12 rounds 1/5 to 2/12 and
        # 2/5 to 5/12 and gets 0.5, which is why it is only exact when the raters divide 12.
        diffs = [2 / 5, 2 / 5, -1 / 5, -1 / 5]
        self.assertEqual(sc.sign_flip_p(diffs), 12 / 16)
        self.assertEqual(old_sign_flip_p(diffs), 8 / 16)

    def test_mixed_rater_counts_and_all_zero(self):
        # 2 raters (1/2), 5 raters (1/5), 3 raters (1/3): scale 30, integers 15, 6, 10; only all-equal signs reach 31
        self.assertEqual(sc.sign_flip_p([1 / 2, 1 / 5, 1 / 3]), 2 / 8)
        self.assertEqual(sc.sign_flip_p([0.0, 0.0]), 1.0)

    def test_two_raters_same_as_before(self):
        for diffs in ([0.5, -0.5, 1.0, 0.0, 1.5], [1.0, 1.0, 1.0, 1.0], [0.5, 0.5, -0.5, 2.0, -1.0, 0.5]):
            self.assertEqual(sc.sign_flip_p(diffs), old_sign_flip_p(diffs))
        self.assertEqual(sc.sign_flip_p([1.0, 1.0, 1.0, 1.0]), 2 / 16)

    def test_matches_brute_force_for_many_rater_counts(self):
        for raters in (2, 3, 4, 5, 7):
            diffs = [Fraction(k, raters) for k in (1, -2, 3, 1, -1)]
            obs = abs(sum(diffs))
            hits = sum(abs(sum(s * d for s, d in zip(signs, diffs))) >= obs for signs in product((1, -1), repeat=5))
            self.assertEqual(sc.sign_flip_p([float(d) for d in diffs]), hits / 32, raters)

    def test_end_to_end_five_raters(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        wids = ["W01", "W02", "W03", "W04"]
        (d / "KEY.json").write_text(json.dumps({w: {"case": "c", "item": w, "agent": "A"} for w in wids}), encoding="utf-8")
        # agent minus template per rater; the warning means are 2/5, 2/5, -1/5, -1/5
        diffs = {"W01": (1, 1, 0, 0, 0), "W02": (0, 0, 1, 1, 0), "W03": (0, 0, 0, 0, -1), "W04": (0, 0, 0, -1, 0)}
        rows = []
        for w in wids:
            for r, dv in enumerate(diffs[w]):
                for text, base in (("A", 3 + dv), ("B", 3)):
                    rows.append({"id": w, "text": text, "rater": f"R{r + 1}", "advice": "1", "added": "0",
                                 "clear": str(base), "useful": str(base), "nb_en": "2", "note": ""})
        with (d / "ratings.csv").open("w", newline="", encoding="utf-8") as f:
            w_ = csv.DictWriter(f, fieldnames=HEADER)
            w_.writeheader()
            w_.writerows(rows)
        with contextlib.redirect_stdout(io.StringIO()):
            sc.main(d)
        res = (d / "RESULTS.md").read_text(encoding="utf-8")
        self.assertIn("exact sign-flip p = 0.7500", res)
        self.assertEqual(res.count("exact sign-flip p = 0.7500"), 2)


if __name__ == "__main__":
    unittest.main()
