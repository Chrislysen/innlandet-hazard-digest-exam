"""The quick preference test: sampling, pages, form text, key and plan files, and the scorer with its exact sign test.

Everything runs on a small synthetic run built in a temp folder, with a made-up key and made-up answers. No browser is
started (the pictures are not made here) and nothing outside the temp folder is written; the real PROTOCOL.md is only
read, for its hash. One test reads the published counts per respondent of the real test and its stored results.json
(PublishedCountsTests); the real key and the real answers are not in the repository and no test needs them.
"""
import contextlib
import csv
import hashlib
import html
import io
import json
import random
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import make_preference_form as mpf  # noqa: E402
import score_preference as sp  # noqa: E402

RUN_NAME = "20260101_000000_claude_synthetic"
REAL = "real archived NVE data"
REAL_CASES = [f"real-case-{c}" for c in range(8)]
OTHER_CASES = {"altered-case": "real data altered by the team (synthetic fault)", "fixture-case": "synthetic fixture",
               "degraded-case": REAL}   # the last one is real but its stored draft is the template's
PER_CASE = 3
SHA = hashlib.sha256((ROOT / "eval" / "preference" / "PROTOCOL.md").read_bytes()).hexdigest()


def ai_text(ci, k):
    return f"Modelltekst fra gruppe {ci} nummer {k}."


def make_run(base: Path) -> Path:
    """A run folder in the shape the script reads: results.json with provenance, cases.zip with drafts and items."""
    run = base / RUN_NAME
    run.mkdir(parents=True)
    cases = {c: REAL for c in REAL_CASES} | OTHER_CASES
    (run / "results.json").write_text(json.dumps({"cases": [{"id": c, "provenance": p} for c, p in cases.items()]}),
                                      encoding="utf-8")
    with zipfile.ZipFile(run / "cases.zip", "w") as z:
        for ci, case in enumerate(cases):
            items, entries = [], []
            for k in (2, 0, 1):   # not in id order: the script must sort
                iid = f"{3400 + ci}{k}-{'flood' if k % 2 == 0 else 'landslide'}"
                haz = "flood" if k % 2 == 0 else "landslide"
                items.append({"id": iid, "municipality_id": f"{3400 + ci}{k}", "municipality_name": f"Sted{ci}{k}",
                              "hazard": haz, "max_level": 2 + k, "days": [{"date": "2019-07-25", "level": 2 + k}],
                              "texts": ["x"],
                              "official": [{"dates": ["2019-07-25"], "main": "Hovedtekst", "warning": "Situasjon",
                                            "advice": f"Offisielt råd {ci}{k}", "consequence": "Konsekvens",
                                            "level_meaning": "Nivå"}]})
                entries.append({"id": iid, "municipality_id": f"{3400 + ci}{k}", "hazard": haz, "max_level": 2 + k,
                                "text_nb": ai_text(ci, k) + " Æ & <b>", "text_en": f"Model text from group {ci} number {k}."})
            z.writestr(f"cases/{case}/run/items.json", json.dumps(items))
            backend = "template" if case == "degraded-case" else "claude"
            z.writestr(f"cases/{case}/run/draft.json", json.dumps({"backend": backend, "entries": entries}))
    return run


def run_main(module, args):
    """(exit value or SystemExit message, printed text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = module.main(args)
        except SystemExit as e:
            code = e.code
    return code, buf.getvalue()


class FormTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.run_dir = make_run(self.tmp)

    def make(self, name="out", *extra):
        out = self.tmp / name
        code, text = run_main(mpf, [str(self.run_dir), "--out", str(out), "--no-png", *extra])
        self.assertEqual(code, 0, text)
        return out, text

    def key(self, out):
        return json.loads((out / "KEY.json").read_text(encoding="utf-8"))

    def test_sample_follows_the_protocol(self):
        out, _ = self.make()
        rng = random.Random(2026)
        cases = rng.sample(sorted(REAL_CASES), 6)   # the pool is only the real-archive cases with an AI draft
        items = {c: sorted(f"{3400 + ci}{k}-{'flood' if k % 2 == 0 else 'landslide'}" for k in range(PER_CASE))
                 for ci, c in enumerate(REAL_CASES)}
        picked = [rng.choice(items[c]) for c in cases]
        a_first = set(rng.sample(range(6), 3))   # the AI's version is A for these examples, B for the others
        agents = ["A" if i in a_first else "B" for i in range(6)]
        expected = {f"V{i}": {"case": c, "item": it, "agent": a}
                    for i, (c, it, a) in enumerate(zip(cases, picked, agents), 1)}
        self.assertEqual(self.key(out), expected)
        self.assertEqual(list(self.key(out)), [f"V{i}" for i in range(1, 7)])   # in the order drawn
        for k in self.key(out).values():
            self.assertIn(k["case"], REAL_CASES)   # not the altered, made-up or template-drafted cases

    # The cases and warnings of the first draw, before the positions were balanced: that change must not move them.
    FIRST_DRAW = {6: [("real-case-1", "34012-flood"), ("real-case-2", "34022-flood"), ("real-case-4", "34042-flood"),
                      ("real-case-5", "34051-landslide"), ("real-case-0", "34002-flood"), ("real-case-3", "34032-flood")],
                  5: [("real-case-1", "34010-flood"), ("real-case-2", "34022-flood"), ("real-case-4", "34042-flood"),
                      ("real-case-5", "34052-flood"), ("real-case-0", "34001-landslide")]}

    def test_cases_and_warnings_are_those_of_the_first_draw(self):
        for n, want in self.FIRST_DRAW.items():
            out, _ = self.make(f"n{n}", "--n", str(n))
            self.assertEqual([(v["case"], v["item"]) for v in self.key(out).values()], want)

    def test_positions_are_balanced_and_deterministic(self):
        for n, ai_in_a in ((6, 3), (5, 2), (4, 2), (3, 1), (2, 1), (1, 0)):
            out, _ = self.make(f"n{n}", "--n", str(n))
            agents = [v["agent"] for v in self.key(out).values()]
            self.assertEqual((agents.count("A"), agents.count("B")), (ai_in_a, n - ai_in_a), n)
        for seed in range(1, 21):   # whatever the seed, six examples give three and three
            out, _ = self.make(f"s{seed}", "--seed", str(seed))
            agents = [v["agent"] for v in self.key(out).values()]
            self.assertEqual(agents.count("A"), 3, seed)
        a, _ = self.make("same1", "--n", "5")
        b, _ = self.make("same2", "--n", "5")
        self.assertEqual(self.key(a), self.key(b))

    def test_deterministic_and_seed_changes_it(self):
        a, _ = self.make("a")
        b, _ = self.make("b")
        c, _ = self.make("c", "--seed", "7")
        for name in ("KEY.json", "plan.json", "FORM.md"):
            self.assertEqual((a / name).read_bytes(), (b / name).read_bytes(), name)
        for k in range(1, 7):
            self.assertEqual((a / "pages" / f"varsel_{k}.html").read_bytes(), (b / "pages" / f"varsel_{k}.html").read_bytes())
        self.assertNotEqual((a / "KEY.json").read_bytes(), (c / "KEY.json").read_bytes())

    def test_fewer_cases_in_the_pool_than_n(self):
        out, _ = self.make("many", "--n", "20")
        self.assertEqual(sorted(k["case"] for k in self.key(out).values()), sorted(REAL_CASES))
        out, _ = self.make("three", "--n", "3")
        self.assertEqual(len(self.key(out)), 3)
        self.assertEqual(len(list((out / "pages").glob("*.html"))), 3)

    def test_pages_hold_both_summaries_labels_and_nothing_about_the_source(self):
        out, _ = self.make()
        for k, v in self.key(out).items():
            n = int(k[1:])
            page = (out / "pages" / f"varsel_{n}.html").read_text(encoding="utf-8")
            low = page.lower()
            i = int(v["item"].split("-")[0][-1])
            ai = html.escape(ai_text(REAL_CASES.index(v["case"]), i) + " Æ & <b>")
            tmpl = "NVE varsler fare for"
            self.assertIn(f"Varsel {n} av 6 · gammelt varsel fra NVE-arkivet, gjelder ikke nå", page)
            self.assertIn('<div class="pf-label">A</div>', page)
            self.assertIn('<div class="pf-label">B</div>', page)
            self.assertEqual(page.count("<section>"), 2)
            self.assertIn(ai, page)
            self.assertIn(tmpl, page)
            # the AI's text sits on the side the key says
            a_part, b_part = page.split('<div class="pf-label">B</div>')
            self.assertEqual((ai in a_part, tmpl in b_part) if v["agent"] == "A" else (ai in b_part, tmpl in a_part),
                             (True, True))
            # the official text is in the page but folded away
            self.assertEqual(page.count("<details>"), 2)
            self.assertNotIn("<details open", page)
            # the two entries differ only in the two summary paragraphs
            sec_a, sec_b = re.findall(r"<section>.*?</section>", page, re.S)
            self.assertEqual(mpf.summaries_removed(sec_a), mpf.summaries_removed(sec_b))
            self.assertNotEqual(sec_a, sec_b)
            for word in ("claude", "backend", "agent", "template", RUN_NAME.lower(), v["case"], v["item"], "key.json",
                         "http://", "https://", "<script", "<img"):
                self.assertFalse(word in low, word)   # not assertNotIn: a failure would print the whole page
        for f in (out / "pages").iterdir():
            self.assertRegex(f.name, r"^varsel_\d+\.html$")   # nothing about the source in a file name

    def test_page_has_the_digest_pages_own_style(self):
        out, _ = self.make()
        page = (out / "pages" / "varsel_1.html").read_text(encoding="utf-8")
        reference = mpf.render_entry(json.loads(zipfile.ZipFile(self.run_dir / "cases.zip").read(
            "cases/real-case-0/run/items.json"))[0], {"id": "34002-flood", "text_nb": "a", "text_en": "b"})[1]
        self.assertIn(reference, page)   # the <style> of pipeline.render_html, unchanged
        self.assertIn(".b{font-size:.7em", page)

    def test_form_text(self):
        out, _ = self.make()
        form = (out / "FORM.md").read_text(encoding="utf-8")
        self.assertIn("To versjoner av samme farevarsel: hvilken er best?", form)
        self.assertIn("Du får se seks varsler fra NVE fra tidligere år.", form)
        self.assertIn("Det tar omtrent tre minutter. Vi lagrer ikke navn eller e-postadresse.", form)
        for k in range(1, 7):
            self.assertIn(f"`Varsel {k} av 6: Hvilken er best, A eller B?`", form)
            self.assertIn(f"`varsel_{k}.png`", form)
        self.assertIn("`Hva gjorde at du valgte som du gjorde? (valgfritt)`", form)
        self.assertIn("Takk for hjelpen!", form)
        for s in ("`Like gode`", "Do not collect", "Limit to 1 response", "responses.csv", "score_preference.py"):
            self.assertIn(s, form)
        # nothing in it says which version is which
        for case, item in ((v["case"], v["item"]) for v in self.key(out).values()):
            self.assertNotIn(case, form)
            self.assertNotIn(item, form)
        for word in ("claude", "KEY.json", "agent"):
            self.assertFalse(word.lower() in form.lower(), word)
        out3, _ = self.make("three", "--n", "3")
        self.assertIn("Du får se tre varsler", (out3 / "FORM.md").read_text(encoding="utf-8"))

    def test_key_and_plan(self):
        out, text = self.make()
        key, plan = self.key(out), json.loads((out / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(set(key), {f"V{i}" for i in range(1, 7)})
        for v in key.values():
            self.assertEqual(set(v), {"case", "item", "agent"})
            self.assertIn(v["agent"], ("A", "B"))
        self.assertEqual(plan["run"], RUN_NAME)
        self.assertEqual((plan["seed"], plan["n"]), (2026, 6))
        self.assertEqual(plan["protocol_sha256"], SHA)
        self.assertEqual([(e["example"], e["case"], e["item"]) for e in plan["examples"]],
                         [(i, v["case"], v["item"]) for i, v in enumerate(key.values(), 1)])
        raw = (out / "plan.json").read_text(encoding="utf-8")
        for word in ('"agent"', "ai_is_a", '"A"', '"B"'):
            self.assertNotIn(word, raw)   # the plan does not say which version is the AI's
        self.assertNotIn("agent", text.lower())   # nor does what is printed
        self.assertFalse((out / "KEY.json").read_bytes().count(b"\r"))   # LF line endings

    def test_existing_key_stops_the_run_unless_forced_and_responses_are_kept(self):
        out, _ = self.make()
        (out / "responses.csv").write_text("keep me", encoding="utf-8")
        before = (out / "KEY.json").read_bytes()
        code, text = run_main(mpf, [str(self.run_dir), "--out", str(out), "--no-png", "--seed", "9"])
        self.assertEqual(code, 1)
        self.assertIn("--force", text)
        self.assertEqual((out / "KEY.json").read_bytes(), before)
        code, _ = run_main(mpf, [str(self.run_dir), "--out", str(out), "--no-png", "--seed", "9", "--force"])
        self.assertEqual(code, 0)
        self.assertNotEqual((out / "KEY.json").read_bytes(), before)
        self.assertEqual((out / "responses.csv").read_text(encoding="utf-8"), "keep me")

    def test_no_browser_still_writes_pages_and_exits_2(self):
        out = self.tmp / "nobrowser"
        with mock.patch.object(mpf, "find_browser", return_value=None):
            code, text = run_main(mpf, [str(self.run_dir), "--out", str(out)])
        self.assertEqual(code, 2)
        self.assertIn("no Chrome or Edge found", text)
        self.assertEqual(len(list((out / "pages").glob("varsel_*.html"))), 6)
        self.assertEqual(list(out.glob("*.png")), [])

    def test_png_size_reads_the_header(self):
        p = self.tmp / "x.png"
        p.write_bytes(b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR" + (1000).to_bytes(4, "big")
                      + (2344).to_bytes(4, "big"))
        self.assertEqual(mpf.png_size(p), (1000, 2344))


def csv_text(rows, sep=",", ts="Tidsmerke", drop=None):
    """A Google Forms export. `rows` are (answers, free text); `drop` removes the column of that example from the header.
    The writer quotes what needs it, so with a semicolon the commas in the titles stay unquoted, as in a real export."""
    head = [ts] + [f"Varsel {k} av 6: Hvilken er best, A eller B?" for k in range(1, 7)] +            ["Hva gjorde at du valgte som du gjorde? (valgfritt)"]
    if drop:
        del head[drop]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=sep, lineterminator="\r\n")
    w.writerow(head)
    for i, (answers, free) in enumerate(rows):
        w.writerow([f"2026/12/0{1 + i % 9} 10:00:00 CET", *answers, free])
    return buf.getvalue()


class ScoreTests(unittest.TestCase):
    AGENTS = ["A", "B", "A", "A", "B", "B"]   # which of A/B is the AI's, per example

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "KEY.json").write_text(json.dumps({f"V{i}": {"case": f"c{i}", "item": f"{3400 + i}-flood", "agent": a}
                                                     for i, a in enumerate(self.AGENTS, 1)}), encoding="utf-8")
        (self.d / "plan.json").write_text(json.dumps({"protocol_sha256": SHA}), encoding="utf-8")

    def pick(self, spec):
        """Answers from a string with one letter per example: a = the AI's version, t = the template's, l = Like gode,
        . = no answer."""
        other = {"A": "B", "B": "A"}
        out = []
        for ch, agent in zip(spec, self.AGENTS):
            out.append({"a": agent, "t": other[agent], "l": "Like gode", ".": ""}[ch])
        return out

    def score(self, specs, sep=",", free=None, name="responses.csv", **kw):
        rows = [(self.pick(s), (free or {}).get(i, "")) for i, s in enumerate(specs)]
        (self.d / name).write_text(csv_text(rows, sep, kw.get("ts", "Tidsmerke")), encoding="utf-8-sig", newline="")
        return run_main(sp, [str(self.d)])

    def result(self):
        return json.loads((self.d / "results.json").read_text(encoding="utf-8"))

    def test_six_respondents_all_for_the_ai_version(self):
        code, text = self.score(["aaaaaa"] * 6)
        self.assertEqual(code, 0)
        r = self.result()
        self.assertEqual(r["respondents"], 6)
        self.assertEqual(r["lean"], {"ai": 6, "template": 0, "neither": 0})
        self.assertEqual(r["totals"], {"ai": 36, "template": 0, "like_gode": 0, "no_answer": 0})
        self.assertEqual((r["sign_test"]["p_fraction"], r["sign_test"]["p_value"]), ("1/32", 1 / 32))
        self.assertEqual(r["verdict"], "AI version preferred")
        self.assertIn("**Verdict: AI version preferred.**", (self.d / "RESULTS.md").read_text(encoding="utf-8"))
        self.assertIn("p = 0.0312 (1/32)", text)
        self.assertTrue(r["protocol_unchanged"])

    def test_five_respondents_are_not_tested(self):
        self.score(["aaaaaa"] * 5)
        r = self.result()
        self.assertFalse(r["sign_test"]["tested"])
        self.assertIsNone(r["sign_test"]["p_value"])
        self.assertEqual(r["verdict"], "no clear preference")
        md = (self.d / "RESULTS.md").read_text(encoding="utf-8")
        self.assertIn("Not tested: 5 respondents lean one way or the other, fewer than 6", md)
        self.assertEqual(r["lean"]["ai"], 5)

    def test_template_preferred_just_under_the_limit(self):
        # 8 lean to the template, 1 to the AI: 9 leaning, p = 2 * (1 + 9) / 512 = 5/128 = 0.039
        self.score(["tttttt"] * 8 + ["aaaaaa"])
        r = self.result()
        self.assertEqual(r["sign_test"]["p_fraction"], "5/128")
        self.assertEqual(r["verdict"], "Template version preferred")

    def test_no_clear_preference_when_p_is_above_the_limit(self):
        # 7 lean to the AI, 1 to the template: 8 leaning, p = 2 * (1 + 8) / 256 = 9/128 = 0.070
        self.score(["aaaaaa"] * 7 + ["tttttt"])
        r = self.result()
        self.assertEqual(r["sign_test"]["p_fraction"], "9/128")
        self.assertEqual(r["verdict"], "no clear preference")
        # 5 against 2 (7 leaning): 2 * (1 + 7 + 21) / 128 = 29/64
        self.score(["aaaaaa"] * 5 + ["tttttt"] * 2)
        self.assertEqual(self.result()["sign_test"]["p_fraction"], "29/64")
        # a tie in the count: p = 1
        self.score(["aaaaaa"] * 3 + ["tttttt"] * 3)
        self.assertEqual((self.result()["sign_test"]["p_fraction"], self.result()["verdict"]), ("1/1", "no clear preference"))

    def test_ties_empty_cells_and_per_example_counts(self):
        # r1: ai in 3, template in 3 -> neither; r2: all Like gode -> neither; r3: ai 2, tmpl 1, 3 empty -> AI;
        # r4: template 2, like 1, 3 empty -> template
        self.score(["aaattt", "llllll", "aat...", "tt.l.."])
        r = self.result()
        self.assertEqual(r["lean"], {"ai": 1, "template": 1, "neither": 2})
        self.assertEqual(r["respondents"], 4)
        ex = {e["example"]: e for e in r["examples"]}
        for n, want in {1: (2, 1, 1, 0), 2: (2, 1, 1, 0), 3: (1, 1, 1, 1), 4: (0, 1, 2, 1), 5: (0, 1, 1, 2),
                        6: (0, 1, 1, 2)}.items():   # AI, template, Like gode, no answer
            self.assertEqual((ex[n]["ai"], ex[n]["template"], ex[n]["like_gode"], ex[n]["no_answer"]), want, n)
        self.assertEqual(r["totals"], {"ai": 5, "template": 6, "like_gode": 7, "no_answer": 6})
        self.assertEqual(r["verdict"], "no clear preference")

    def test_semicolon_separator_and_timestamp_header_and_odd_spacing(self):
        self.score(["aaaaaa"] * 6, sep=";", ts="Timestamp")
        self.assertEqual(self.result()["verdict"], "AI version preferred")
        # case and surrounding spaces are ignored
        text = (self.d / "responses.csv").read_text(encoding="utf-8-sig")
        text = text.replace("A;", " a ;")
        (self.d / "responses.csv").write_text(text, encoding="utf-8", newline="")
        code, _ = run_main(sp, [str(self.d)])
        self.assertEqual(code, 0)
        self.assertEqual(self.result()["respondents"], 6)

    def test_free_text_is_counted_and_never_printed(self):
        secret = "Jeg likte den lengste teksten fordi den er tydelig"
        code, text = self.score(["aaaaaa"] * 3, free={0: secret, 1: "  ", 2: 'sa "hei", og\nlinje to'})
        self.assertEqual(self.result()["free_text_answers"], 2)
        self.assertEqual(self.result()["respondents"], 3)
        for out in (text, (self.d / "RESULTS.md").read_text(encoding="utf-8"), (self.d / "results.json").read_text(encoding="utf-8")):
            self.assertNotIn("lengste", out)
            self.assertNotIn("linje to", out)

    def test_invalid_answer_is_an_error_naming_row_and_column_and_writes_nothing(self):
        rows = [(self.pick("aaaaaa"), ""), (self.pick("aaaaaa"), "")]
        rows[1][0][2] = "C"
        (self.d / "responses.csv").write_text(csv_text(rows), encoding="utf-8-sig", newline="")
        code, _ = run_main(sp, [str(self.d)])
        self.assertIsInstance(code, str)
        self.assertIn("row 3", code)
        self.assertIn("Varsel 3 av 6", code)
        self.assertIn("'C'", code)
        self.assertFalse((self.d / "RESULTS.md").exists())
        self.assertFalse((self.d / "results.json").exists())

    def test_missing_or_repeated_example_column_is_an_error(self):
        rows = [(self.pick("aaaaaa")[:5], "")]   # five answers: the column for Varsel 6 is dropped from the header
        (self.d / "responses.csv").write_text(csv_text(rows, drop=6), encoding="utf-8-sig", newline="")
        code, _ = run_main(sp, [str(self.d)])
        self.assertIsInstance(code, str)
        self.assertIn("'Varsel 6'", code)
        text = csv_text([(self.pick("aaaaaa"), "")]).replace("Varsel 6 av 6", "Varsel 5 av 6")
        (self.d / "responses.csv").write_text(text, encoding="utf-8-sig", newline="")
        code, _ = run_main(sp, [str(self.d)])
        self.assertIn("appears 2 times", code)
        self.assertFalse((self.d / "RESULTS.md").exists())

    def test_no_answers_yet(self):
        (self.d / "responses.csv").write_text(csv_text([]), encoding="utf-8-sig", newline="")
        code, text = run_main(sp, [str(self.d)])
        self.assertEqual(code, 0)
        self.assertIn("No answers yet", text)
        self.assertFalse((self.d / "RESULTS.md").exists())
        self.score(["......"] * 3)   # rows but no answer at all
        self.assertFalse((self.d / "RESULTS.md").exists())

    def test_protocol_hash_is_compared_with_plan_json(self):
        (self.d / "plan.json").write_text(json.dumps({"protocol_sha256": "0" * 64}), encoding="utf-8")
        self.score(["aaaaaa"] * 6)
        r = self.result()
        self.assertFalse(r["protocol_unchanged"])
        self.assertIn("differs from the one in plan.json", (self.d / "RESULTS.md").read_text(encoding="utf-8"))
        (self.d / "plan.json").unlink()
        self.score(["aaaaaa"] * 6)
        self.assertIsNone(self.result()["protocol_unchanged"])

    def test_results_md_content(self):
        self.score(["aaaaaa"] * 6)
        md = (self.d / "RESULTS.md").read_text(encoding="utf-8")
        for s in ("Respondents: 6", "| Example | Warning | AI's version | Template's version | Like gode | No answer |",
                  "| Total | | 36 | 0 | 0 | 0 |", "Lean to the AI's version: 6", "Lean to the template's version: 0",
                  "Neither (difference zero, left out of the test): 0", "Respondents who wrote a free-text answer: 0",
                  "Limits:", "Preference is not correctness", "convenience sample"):
            self.assertIn(s, md)
        self.assertFalse("\r" in md)

    def test_generated_key_works_with_the_scorer(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        run = make_run(base)
        out = base / "form"
        run_main(mpf, [str(run), "--out", str(out), "--no-png"])
        key = json.loads((out / "KEY.json").read_text(encoding="utf-8"))
        ai = [key[f"V{i}"]["agent"] for i in range(1, 7)]
        rows = [(ai, "")] * 6   # everyone chooses the AI's version everywhere
        (out / "responses.csv").write_text(csv_text(rows), encoding="utf-8-sig", newline="")
        code, _ = run_main(sp, [str(out)])
        self.assertEqual(code, 0)
        r = json.loads((out / "results.json").read_text(encoding="utf-8"))
        self.assertEqual((r["verdict"], r["protocol_unchanged"]), ("AI version preferred", True))


class CountsTests(unittest.TestCase):
    """respondent_counts.csv: written by the scorer, and enough to compute the totals, the leaning and the sign test again
    without the key and without the answers. Key and answers here are made up, as everywhere in this file."""

    AGENTS = ScoreTests.AGENTS          # the made-up key and the helpers of ScoreTests, without running its tests twice
    setUp = ScoreTests.setUp
    pick = ScoreTests.pick
    score = ScoreTests.score
    result = ScoreTests.result
    SETS = (["aaaaaa"] * 7 + ["aaaaat", "aaattt", "tttaaa"],          # made up to give 53 and 7 of 60, 8 leaning, 2 ties
            ["tttttt"] * 6 + ["aaattt"],                               # leaning to the template's version, one tie
            ["aaaaaa", "tttttt", "aaattt", "aall..", "......", "lllll."],   # ties, "Like gode" and empty cells
            ["aaaaaa"] * 5)                                            # too few to test

    def counts_file(self):
        return self.d / sp.COUNTS_NAME

    def test_counts_file_is_written_sorted_and_holds_only_counts(self):
        specs = ["tttttt", "aaattt", "aaaaaa", "aall..", "aaaaat"]
        code, _ = self.score(specs, free={0: "fordi den var kortest", 2: "tydeligere"})
        self.assertEqual(code, 0)
        raw = self.counts_file().read_bytes()
        self.assertNotIn(b"\r", raw)
        lines = raw.decode("utf-8").splitlines()
        self.assertEqual(lines[0], "respondent,ai,template,like_gode,no_answer")
        self.assertEqual(lines[1:], ["R01,6,0,0,0", "R02,5,1,0,0", "R03,3,3,0,0", "R04,2,0,2,2", "R05,0,6,0,0"])
        text = raw.decode("utf-8")
        for absent in ("fordi", "tydeligere", "2026", "CET", "Varsel", "A", "B"):   # no time, no free text, no single choice
            self.assertNotIn(absent, text.replace("R0", ""))

    def test_counts_give_the_same_numbers_as_the_scorer(self):
        for specs in self.SETS:
            code, _ = self.score(specs)
            self.assertEqual(code, 0)
            scored = self.result()
            again = sp.from_counts(sp.read_counts(self.counts_file()))
            for k in ("respondents", "totals", "lean", "sign_test", "verdict"):
                self.assertEqual(again[k], scored[k], (specs, k))
            self.assertEqual(again["examples_per_respondent"], 6)
            code, text = run_main(sp, ["--counts", str(self.counts_file())])
            self.assertEqual(code, 0, text)
            self.assertIn("These numbers equal those in results.json", text)
            self.assertIn("already scored", text)
            self.assertIn(f"Verdict: {scored['verdict']}.", text)

    def test_counts_give_the_same_numbers_for_random_answers(self):
        rng = random.Random(7)
        for _ in range(40):
            specs = ["".join(rng.choice("aatl.") for _ in range(6)) for _ in range(rng.randint(1, 14))]
            if all(set(s) == {"."} for s in specs):
                continue   # no answers at all: the scorer writes nothing
            self.assertEqual(self.score(specs)[0], 0)
            scored, again = self.result(), sp.from_counts(sp.read_counts(self.counts_file()))
            self.assertEqual({k: again[k] for k in ("respondents", "totals", "lean", "sign_test", "verdict")},
                             {k: scored[k] for k in ("respondents", "totals", "lean", "sign_test", "verdict")}, specs)

    def test_counts_mode_needs_neither_key_nor_answers_and_writes_nothing(self):
        self.score(self.SETS[0])
        (self.d / "KEY.json").unlink()
        (self.d / "responses.csv").unlink()
        before = {p.name: p.read_bytes() for p in self.d.iterdir()}
        code, text = run_main(sp, ["--counts", str(self.counts_file())])
        self.assertEqual(code, 0, text)
        self.assertIn("the AI's version 53, the template's version 7", text)
        self.assertIn("lean to the AI's version: 8; to the template's: 0; neither: 2", text)
        self.assertIn("p = 0.0078 (1/128)", text)
        self.assertEqual({p.name: p.read_bytes() for p in self.d.iterdir()}, before)

    def test_counts_that_differ_from_results_json_give_exit_code_1(self):
        self.score(self.SETS[0])
        text = self.counts_file().read_text(encoding="utf-8").replace("R08,5,1,0,0", "R08,6,0,0,0")
        self.counts_file().write_text(text, encoding="utf-8", newline="\n")
        code, out = run_main(sp, ["--counts", str(self.counts_file())])
        self.assertEqual(code, 1)
        self.assertIn("DIFFERS from results.json in: totals", out)

    def test_counts_without_results_json_are_reported_and_not_compared(self):
        self.score(self.SETS[1])
        (self.d / "results.json").unlink()
        code, out = run_main(sp, ["--counts", str(self.counts_file())])
        self.assertEqual(code, 0)
        self.assertIn("Verdict: Template version preferred.", out)
        self.assertNotIn("results.json (", out)

    def test_bad_counts_file_is_an_error(self):
        good = "respondent,ai,template,like_gode,no_answer\nR01,6,0,0,0\nR02,3,3,0,0\n"
        for bad, said in ((good.replace("respondent,ai", "who,ai"), "must start with the header line"),
                          (good.replace("R02,3,3,0,0", "R02,3,-3,0,0"), "line 3"),
                          (good.replace("R02,3,3,0,0", "R02,3,x,0,0"), "line 3"),
                          (good.replace("R02,3,3,0,0", "R02,3,3,0"), "line 3"),
                          (good.replace("R02", "R01"), "used twice"),
                          (good.replace("R02,3,3,0,0", "R02,3,2,0,0"), "same number of examples"),
                          ("", "must start with the header line")):
            self.counts_file().write_text(bad, encoding="utf-8", newline="\n")
            code, _ = run_main(sp, ["--counts", str(self.counts_file())])
            self.assertIn(said, str(code), bad)
        code, _ = run_main(sp, ["--counts", str(self.d / "missing.csv")])
        self.assertIn("not found", str(code))
        for args in (["--counts"], ["--counts", "a", "b"], ["--other", "x"]):
            code, _ = run_main(sp, args)
            self.assertIn("usage:", str(code))


class PublishedCountsTests(unittest.TestCase):
    """The counts per respondent published for the test of 2 December 2026. They were scored with the real key and the
    real answers, which are not in the repository, so this only checks that they give the stored result again."""
    FOLDER = ROOT / "eval" / "preference" / "20261028_222423_claude_dev"

    def test_published_counts_give_the_stored_result(self):
        counts_file = self.FOLDER / sp.COUNTS_NAME
        if not counts_file.is_file():
            self.skipTest(f"{sp.COUNTS_NAME} is not in this copy of the repository")
        stored = json.loads((self.FOLDER / "results.json").read_text(encoding="utf-8"))
        again = sp.from_counts(sp.read_counts(counts_file))
        for k in ("respondents", "totals", "lean", "sign_test", "verdict"):
            self.assertEqual(again[k], stored[k], k)
        self.assertEqual(again["examples_per_respondent"], len(stored["examples"]))
        self.assertEqual((again["totals"]["ai"], sum(again["totals"].values())), (53, 60))   # as reported in the paper
        self.assertEqual((again["lean"], again["sign_test"]["p_fraction"]), ({"ai": 8, "template": 0, "neither": 2}, "1/128"))
        code, text = run_main(sp, ["--counts", str(counts_file)])
        self.assertEqual(code, 0, text)


class SignTestTests(unittest.TestCase):
    def test_exact_values(self):
        from fractions import Fraction
        self.assertEqual(sp.sign_test_p(6, 0), Fraction(1, 32))
        self.assertEqual(sp.sign_test_p(0, 6), Fraction(1, 32))
        self.assertEqual(sp.sign_test_p(3, 3), Fraction(1))
        self.assertEqual(sp.sign_test_p(8, 1), Fraction(5, 128))
        self.assertEqual(sp.sign_test_p(10, 0), Fraction(1, 512))
        self.assertEqual(sp.sign_test_p(2, 8), sp.sign_test_p(8, 2))


if __name__ == "__main__":
    unittest.main()
