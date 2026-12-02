"""The appendices of the white paper (report/appendix/*.tex, scripts/make_paper_appendix.py) equal their sources.

No LaTeX is needed. What is checked: the converter for each Markdown construct and for escaping; that the words of
every converted source are the words of the generated LaTeX (nothing lost, nothing added); that every verbatim
block equals its source file; that the files in report/appendix/ equal what the generator produces now (so the
appendix cannot drift from the logs, nor from report/material/tables: run the generator again when those change);
and that the failure index lists every entry of logs/failures.md once.
"""
import html
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import make_paper_appendix as mpa  # noqa: E402

APPENDIX = ROOT / "report" / "appendix"
FILES = ["preamble.tex", "A_prompt_log.tex", "B_evaluation_log.tex", "C_meeting_reports.tex", "D_context_files.tex",
         "E_tables_figures.tex", "F_failure_index.tex"]
BS = "\\"


def read(path):
    """Text of a file with LF line ends, read here and not through the generator."""
    return Path(path).read_bytes().decode("utf-8").replace("\r\n", "\n")


def words(text):
    """Word tokens: runs of letters and digits."""
    return re.findall(r"[^\W_]+", text)


def source_words(md):
    """Word tokens of a Markdown source; the numbers of numbered list items are markers, not words."""
    return words("\n".join(re.sub(r"^\s*\d+[.)]\s+", "", ln) for ln in md.split("\n")))


def detex(tex):
    """The text a reader sees, roughly: commands, braces, options and escapes removed. Punctuation becomes a space,
    which does not matter for word tokens."""
    s = re.sub(r"(?m)^%.*$", "", tex)
    s = s.replace(BS * 2, " ")
    s = re.sub(r"\\(textbackslash|textasciitilde|textasciicircum|textless|textgreater|textbar|textquotedbl|"
               r"textquotesingle|textasciigrave|allowbreak)\{\}", " ", s)
    s = re.sub(r"\\[&%$#_{}]", " ", s)
    s = re.sub(r"\\begin\{[^}]*\}(\[[^\]]*\])?", " ", s)
    s = re.sub(r"\\end\{[^}]*\}", " ", s)
    s = re.sub(r"\\[A-Za-z]+\*?", " ", s)
    return s


def between(text, begin, end):
    i = text.index(begin) + len(begin)
    return text[i:text.index(end, i)]


def converted(file_text, name):
    return between(file_text, f"% BEGIN converted {name}\n", f"\n% END converted {name}")


def verbatim_blocks(file_text):
    """(path, content) of every '% BEGIN verbatim PATH' block."""
    pat = re.compile(r"% BEGIN verbatim (\S+)\n\\begin\{Verbatim\}\[[^\n]*\]\n(.*?)\n\\end\{Verbatim\}\n% END verbatim \1",
                     re.S)
    return pat.findall(file_text)


def expected_block(src):
    return src[:-1] if src.endswith("\n") else src


class EscapingTests(unittest.TestCase):
    def test_every_special_character_in_running_text(self):
        got = mpa.esc_plain(BS + " { } $ % & # _ ~ ^ < > |")
        self.assertEqual(got, r"\textbackslash{} \{ \} \$ \% \& \# \_ \textasciitilde{} \textasciicircum{} "
                              r"\textless{} \textgreater{} \textbar{}")

    def test_straight_quotes_become_latex_quotes(self):
        self.assertEqual(mpa.esc_plain('say "hi" now'), "say ``hi'' now")
        self.assertEqual(mpa.esc_plain('("a")'), "(``a'')")
        self.assertEqual(mpa.esc_plain("NVE's text"), "NVE's text")
        self.assertEqual(mpa.esc_plain("the 'unable' case"), "the `unable' case")

    def test_curly_quotes_dashes_and_letters_pass_through(self):
        s = "\u201cq\u201d \u2018a\u2019 \u2013 \u2014 \u00e6\u00f8\u00e5\u00c6\u00d8\u00c5"
        self.assertEqual(mpa.esc_plain(s), s)

    def test_arrow_is_kept_and_declared_in_the_preamble(self):
        self.assertEqual(mpa.esc_plain("a \u2192 b"), "a \u2192 b")
        self.assertIn(r"\DeclareUnicodeCharacter{2192}", mpa.preamble({"\u2192"}))
        self.assertNotIn("DeclareUnicodeCharacter", mpa.preamble({"\u00e5"}))

    def test_hyphen_and_comma_runs_do_not_become_ligatures(self):
        self.assertEqual(mpa.esc_plain("a--b---c"), "a-{}-b-{}-{}-c")
        self.assertEqual(mpa.esc_plain("a,,b"), "a,{},b")

    def test_unknown_character_stops_the_run(self):
        with self.assertRaises(mpa.ConvertError):
            mpa.esc_plain("snowman \u2603")
        with self.assertRaises(mpa.ConvertError):
            mpa.esc_plain("control \x07")

    def test_code_span_specials_and_break_points(self):
        got = mpa.tt(r'a_b/c.d\e{f}$g%h&i#j~k^l<m>n|o"p' + "'q")
        for frag in (r"\_", r"\textbackslash{}", r"\{", r"\}", r"\$", r"\%", r"\&", r"\#", r"\textasciitilde{}",
                     r"\textasciicircum{}", r"\textless{}", r"\textgreater{}", r"\textbar{}", r"\textquotedbl{}",
                     r"\textquotesingle{}"):
            self.assertIn(frag, got)
        self.assertEqual(mpa.tt("a/b_c"), r"\texttt{a/\allowbreak{}b\_\allowbreak{}c}")

    def test_code_span_keeps_double_hyphen_apart_and_numbers_whole(self):
        self.assertEqual(mpa.tt("--tools"), r"\texttt{-{}-tools}")
        self.assertNotIn("allowbreak", mpa.tt("0.003"))

    def test_paths_in_captions_become_breakable_code(self):
        got = mpa.esc_with_paths("source: eval/results/x_y/results.json; more")
        self.assertIn(r"\texttt{eval/\allowbreak{}results/\allowbreak{}x\_\allowbreak{}y/\allowbreak{}results.\allowbreak{}json}", got)
        self.assertTrue(got.endswith("; more"))


class InlineTests(unittest.TestCase):
    def test_bold_italic_code(self):
        self.assertEqual(mpa.inline("**bold**"), r"\textbf{bold}")
        self.assertEqual(mpa.inline("*it*"), r"\emph{it}")
        self.assertEqual(mpa.inline("_it_"), r"\emph{it}")
        self.assertEqual(mpa.inline("`code`"), r"\texttt{code}")
        self.assertEqual(mpa.inline("**a `b` c**"), r"\textbf{a \texttt{b} c}")

    def test_underscores_inside_words_stay_literal(self):
        self.assertEqual(mpa.inline("snake_case_word"), r"snake\_case\_word")
        self.assertEqual(mpa.inline("a * b"), "a * b")

    def test_markdown_escapes(self):
        self.assertEqual(mpa.inline(r"\*not bold\*"), "*not bold*")

    def test_double_backtick_span(self):
        self.assertEqual(mpa.inline("`` a`b ``"), r"\texttt{a\textasciigrave{}b}")

    def test_links(self):
        self.assertEqual(mpa.inline("[text](https://example.org/a_b)"), r"\href{https://example.org/a_b}{text}")
        self.assertEqual(mpa.inline("[https://x.org](https://x.org)"), r"\url{https://x.org}")
        self.assertEqual(mpa.inline("<https://x.org/p>"), r"\url{https://x.org/p}")
        self.assertEqual(mpa.inline("see https://x.org/p_q."), r"see \url{https://x.org/p_q}.")
        self.assertEqual(mpa.inline("[a](https://x.org/50%)"), r"\href{https://x.org/50\%}{a}")

    def test_square_brackets_without_a_target_are_text(self):
        self.assertEqual(mpa.inline("a [b] c"), "a [b] c")

    def test_quotes_after_a_marker_open_correctly(self):
        self.assertEqual(mpa.inline('**"x"** y'), r"\textbf{``x''} y")

    def test_what_is_not_supported_stops_the_run(self):
        for bad in ("![img](a.png)", "`unclosed", "**unclosed", "text[^1]", "[a][ref]", "[a](https://x.org"):
            with self.assertRaises(mpa.ConvertError, msg=bad):
                mpa.inline(bad)


class BlockTests(unittest.TestCase):
    OPTS = mpa.LIST_OPTS

    def test_headings_map_to_starred_sections(self):
        got = mpa.md_to_latex("# One\n\n## Two\n\n### Three")
        self.assertEqual(got, "\\subsection*{One}\n\n\\subsubsection*{Two}\n\n\\paragraph*{Three}")
        with self.assertRaises(mpa.ConvertError):
            mpa.md_to_latex("##### Five")

    def test_paragraph_lines_join_with_a_space(self):
        self.assertEqual(mpa.md_to_latex("one\ntwo\n\nthree"), "one two\n\nthree")

    def test_bold_label_lines_start_a_new_line(self):
        got = mpa.md_to_latex("**Present:** A, B\n**Basis:** C")
        self.assertEqual(got, "\\textbf{Present:} A, B \\\\\n\\textbf{Basis:} C")

    def test_trailing_two_spaces_make_a_line_break(self):
        self.assertEqual(mpa.md_to_latex("one  \ntwo"), "one \\\\\ntwo")

    def test_bullet_list_with_wrapped_lines_and_nesting(self):
        got = mpa.md_to_latex("- one\n  wrapped\n  - nested a\n  - nested b\n- two")
        o = self.OPTS
        want = (f"\\begin{{itemize}}[{o}]\n\\item one wrapped\n\\begin{{itemize}}[{o}]\n\\item nested a\n"
                f"\\item nested b\n\\end{{itemize}}\n\\item two\n\\end{{itemize}}")
        self.assertEqual(got, want)

    def test_numbered_list_keeps_its_start_and_counts_up(self):
        got = mpa.md_to_latex("1. a\n2. b")
        self.assertTrue(got.startswith("\\begin{enumerate}[label=\\arabic*.," + self.OPTS + "]"))
        self.assertNotIn("start=", got)
        self.assertIn("start=3,", mpa.md_to_latex("3. a\n4. b"))
        with self.assertRaises(mpa.ConvertError):
            mpa.md_to_latex("1. a\n3. b")

    def test_lists_break_a_paragraph_and_end_at_a_heading(self):
        got = mpa.md_to_latex("text\n- a\n- b\n## H")
        self.assertEqual(got.count("\\item"), 2)
        self.assertTrue(got.startswith("text\n\n\\begin{itemize}"))
        self.assertTrue(got.endswith("\\subsubsection*{H}"))

    def test_block_quote(self):
        self.assertEqual(mpa.md_to_latex("> quoted\n> more"), "\\begin{quote}\nquoted more\n\\end{quote}")

    def test_horizontal_rule(self):
        self.assertEqual(mpa.md_to_latex("a\n\n---\n\nb"), "a\n\n\\par\\noindent\\rule{\\linewidth}{0.4pt}\\par\n\nb")

    def test_pipe_table(self):
        got = mpa.md_to_latex("| A | B |\n|---|--:|\n| x | `y|z` |\n| 1 | 2 |")
        self.assertIn("\\begin{tabularx}{\\linewidth}{>{\\raggedright\\arraybackslash}X>{\\raggedleft\\arraybackslash}X}", got)
        self.assertIn("A & B \\\\", got)
        self.assertIn("x & \\texttt{y\\textbar{}z} \\\\", got)
        self.assertTrue(got.endswith("\\bottomrule\n\\end{tabularx}"))
        with self.assertRaises(mpa.ConvertError):
            mpa.md_to_latex("| A | B |\n|---|---|\n| only one |")

    def test_fenced_code_is_verbatim(self):
        got = mpa.md_to_latex("```\na  b\n\\x\n```")
        self.assertIn("\\begin{Verbatim}[", got)
        self.assertIn("\na  b\n\\x\n\\end{Verbatim}", got)

    def test_unsupported_blocks_stop_the_run(self):
        for bad in ("    indented code", "<div>html</div>", "[ref]: https://x.org", "Title\n=====", "```\nunclosed",
                    "> a\n> > nested", "- a\n\n  second paragraph"):
            with self.assertRaises(mpa.ConvertError, msg=bad):
                mpa.md_to_latex(bad)

    def test_error_names_the_source(self):
        with self.assertRaises(mpa.ConvertError) as cm:
            mpa.md_to_latex("![x](y)", source="logs/x.md")
        self.assertIn("logs/x.md", str(cm.exception))

    def test_verbatim_block_is_exact(self):
        got = mpa.verbatim_block("a  b\n\n  c\n")
        self.assertTrue(got.endswith("]\na  b\n\n  c\n\\end{Verbatim}"))
        with self.assertRaises(mpa.ConvertError):
            mpa.verbatim_block("x\\end{Verbatim}")
        with self.assertRaises(mpa.ConvertError):
            mpa.verbatim_block("a\tb")

    def test_table_names_sort_naturally(self):
        names = ["T10_x", "T1b_y", "T2_z", "T1_a", "T7c_q", "T7_p", "T13_w", "T11_v"]
        self.assertEqual([n.split("_")[0] for n in sorted(names, key=mpa.natural_table_key)],
                         ["T1", "T1b", "T2", "T7", "T7c", "T10", "T11", "T13"])

    def test_tabular_becomes_a_longtable_body_with_group_rows_spanning(self):
        tex = ("% c\n\\begin{tabular}{@{}lr@{}}\n\\toprule\nA & B \\\\\n\\midrule\nGroup &  \\\\\nx & 1 \\\\\n"
               "\\bottomrule\n\\end{tabular}\n")
        spec, header, body = mpa._tabular_to_longtable(tex, "t.tex")
        self.assertEqual(spec, "@{}lr@{}")
        self.assertEqual(header, "A & B \\\\\n\\midrule\n")
        self.assertEqual(body, "\\multicolumn{2}{@{}l}{Group} \\\\\nx & 1 \\\\")
        with self.assertRaises(mpa.ConvertError):
            mpa._tabular_to_longtable("\\begin{tabular}{l}\nx \\\\\n\\end{tabular}\n", "t.tex")


class GeneratedFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name).resolve()
        cls.written = mpa.build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_files_in_the_repository_equal_what_the_generator_produces_now(self):
        """If this fails, run: python scripts/make_paper_appendix.py (also needed after report/material/tables changes)."""
        self.assertEqual(sorted(p.name for p in self.written), sorted(FILES))
        self.assertEqual(sorted(p.name for p in APPENDIX.glob("*.tex")), sorted(FILES))
        for name in FILES:
            self.assertEqual((self.out / name).read_bytes(), (APPENDIX / name).read_bytes(), name)

    def test_generation_is_deterministic(self):
        self.assertEqual(mpa.render_all(ROOT), mpa.render_all(ROOT))

    def test_command_line_from_another_directory(self):
        with tempfile.TemporaryDirectory() as other, tempfile.TemporaryDirectory() as dest:
            proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_paper_appendix.py"),
                                   "--out", str(Path(dest).resolve())], cwd=Path(other).resolve(),
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for name in FILES:
                self.assertEqual((Path(dest).resolve() / name).read_bytes(), (APPENDIX / name).read_bytes(), name)

    def test_format_of_every_file(self):
        for name in FILES:
            raw = (APPENDIX / name).read_bytes()
            self.assertNotIn(b"\r", raw, name)
            self.assertTrue(raw.endswith(b"\n") and not raw.endswith(b"\n\n"), name)
            text = raw.decode("utf-8")
            self.assertTrue(text.startswith("% Generated by scripts/make_paper_appendix.py from "), name)
            self.assertEqual(text.split("\n", 1)[0].count("%"), 1, name)

    def test_each_appendix_starts_its_own_section(self):
        want = {"A_prompt_log.tex": r"\section{Prompt log}\label{app:prompts}",
                "B_evaluation_log.tex": r"\section{Evaluation log: raw output of one full evaluation run}\label{app:evallog}",
                "C_meeting_reports.tex": r"\section{Meeting reports}\label{app:meetings}",
                "D_context_files.tex": r"\section{Context files}\label{app:context}",
                "E_tables_figures.tex": r"\section{Full tables and figures}\label{app:tables}",
                "F_failure_index.tex": r"\section{Index of the failure log}\label{app:failures}"}
        for name, line in want.items():
            lines = read(APPENDIX / name).split("\n")
            self.assertEqual(lines[1], line, name)
            self.assertEqual(sum(ln.startswith("\\section{") for ln in lines), 1, name)

    def test_only_files_inside_report_are_input(self):
        report = ROOT / "report"
        for name in FILES:
            for target in re.findall(r"\\input\{([^}]*)\}", read(APPENDIX / name)):
                self.assertTrue(target.startswith("material/"), (name, target))
                self.assertTrue((report / (target + ".tex")).exists(), (name, target))
            self.assertNotIn("..", "".join(re.findall(r"\\(?:input|includegraphics)[^{]*\{([^}]*)\}", read(APPENDIX / name))))

    def test_every_non_ascii_character_is_native_or_declared(self):
        declared = {chr(int(h, 16)) for h in re.findall(r"\\DeclareUnicodeCharacter\{([0-9A-F]+)\}", read(APPENDIX / "preamble.tex"))}
        used = set()
        for name in FILES[1:]:
            used.update(c for c in read(APPENDIX / name) if ord(c) > 127)
        for c in used:
            self.assertTrue(c in mpa.NATIVE_CHARS or c in declared, f"U+{ord(c):04X}")
        self.assertTrue({c for c in used if c in mpa.DECLARED_CHARS} <= declared)
        # the characters the sources really hold
        self.assertIn("\u2717", declared)

    def test_every_converted_source_keeps_its_words(self):
        a = read(APPENDIX / "A_prompt_log.tex")
        src = read(ROOT / "logs" / "prompts.md")
        self.assertEqual(words(detex(converted(a, "logs/prompts.md"))), source_words(src))
        c = read(APPENDIX / "C_meeting_reports.tex")
        files = sorted((ROOT / "logs" / "meetings").glob("2026-*_meeting-[0-9][0-9].md"))
        self.assertEqual(len(files), 8)
        session = ROOT / "logs" / "meetings" / "2026-10-28_individual-working-session.md"
        pos = 0
        for f in files + [session]:
            name = f"logs/meetings/{f.name}"
            self.assertIn(f"% BEGIN converted {name}\n", c)
            self.assertGreater(c.index(f"% BEGIN converted {name}\n"), pos, "order")
            pos = c.index(f"% BEGIN converted {name}\n")
            self.assertEqual(words(detex(converted(c, name))), source_words(read(f)), name)
        self.assertEqual(c.count("% BEGIN converted "), 9)
        self.assertNotIn("Meeting report NN", c)

    def test_individual_session_has_the_title_its_file_gives(self):
        c = read(APPENDIX / "C_meeting_reports.tex")
        title = read(ROOT / "logs" / "meetings" / "2026-10-28_individual-working-session.md").split("\n")[0]
        self.assertEqual(title, "# Individual working session 2026-10-28 (not a team meeting)")
        self.assertIn("\\subsection*{Individual working session 2026-10-28 (not a team meeting)}", c)
        for k in range(1, 9):
            self.assertEqual(len(re.findall(rf"\\subsection\*\{{Meeting report 0{k}: ", c)), 1)

    def test_every_verbatim_block_equals_its_source(self):
        want = {
            "B_evaluation_log.tex": ["report/material/evaluation_console_20261202_154205.txt",
                                     "eval/results/20261202_154205_template_dev/summary.md",
                                     "eval/results/20261202_132618_claude_heldout/summary.md"],
            "D_context_files.tex": [f"context/{n}" for n in ("system_prompt.md", "style_guide.md", "glossary.md",
                                                             "judge_prompt.md", "judge_prompt_v2.md")],
        }
        for name, paths in want.items():
            text = read(APPENDIX / name)
            blocks = verbatim_blocks(text)
            self.assertEqual([p for p, _ in blocks], paths, name)
            self.assertEqual(text.count("\\begin{Verbatim}"), len(paths), name)
            self.assertEqual(text.count("\\end{Verbatim}"), len(paths), name)
            for path, content in blocks:
                self.assertEqual(content, expected_block(read(ROOT / path)), path)

    def test_console_file_is_the_output_of_the_dev_run(self):
        console = read(ROOT / "report" / "material" / "evaluation_console_20261202_154205.txt")
        summary = read(ROOT / "eval" / "results" / "20261202_154205_template_dev" / "summary.md")
        wrote = [ln for ln in console.split("\n") if ln.startswith("WROTE ")]
        self.assertEqual(len(wrote), 1)
        self.assertTrue(wrote[0].endswith("20261202_154205_template_dev"))
        self.assertTrue(summary.startswith(console[:console.index("| Measure")]))
        self.assertIn("## Cases", summary)
        self.assertNotIn("## Cases", console)
        b = read(APPENDIX / "B_evaluation_log.tex")
        self.assertIn("python -m hazard eval-verify eval/", b.replace("\\allowbreak{}", "").replace("\\_", "_"))

    def test_run_header_is_read_from_results_json(self):
        import json
        meta = json.loads(read(ROOT / "eval" / "results" / "20261202_154205_template_dev" / "results.json"))["meta"]
        b = read(APPENDIX / "B_evaluation_log.tex").replace("\\allowbreak{}", "")
        self.assertIn(meta["git_commit"], b)
        self.assertIn(meta["started"].replace("_", "\\_"), b)
        self.assertFalse(meta["git_dirty"])
        self.assertIn("working tree clean", b)
        self.assertIn("-{}-backend template -{}-split dev", b)

    def test_context_recipients_are_stated_only_where_the_documents_say(self):
        d = read(APPENDIX / "D_context_files.tex")
        self.assertEqual(d.count("Received by"), 3)   # system prompt and the two judge prompts
        for doc, phrase in sum((v[1] for v in mpa.RECIPIENTS.values()), []):
            self.assertIn(phrase, read(ROOT / doc))
        for name in ("style_guide.md", "glossary.md"):
            self.assertNotIn(name, mpa.RECIPIENTS)


class TablesAndFiguresTests(unittest.TestCase):
    def test_every_captioned_table_is_there_in_natural_order_with_its_caption(self):
        tdir = ROOT / "report" / "material" / "tables"
        caps = {}
        for ln in read(tdir / "captions.txt").split("\n"):
            if ln.strip():
                name, caption, _src = ln.split("\t")
                caps[name] = caption
        self.assertGreaterEqual(len(caps), 12)

        def key(n):
            m = re.match(r"T(\d+)([a-z]*)_", n)
            return (int(m.group(1)), m.group(2))

        order = sorted(caps, key=key)
        e = read(APPENDIX / "E_tables_figures.tex")
        labels = re.findall(r"\\label\{app:tab:(T\d+[a-z]*)\}", e)
        self.assertEqual(labels, [re.match(r"(T\d+[a-z]*)_", n).group(1) for n in order])
        captions = re.findall(r"\\caption\{(.*?)\}\\label\{app:tab:", e)
        self.assertEqual(len(captions), len(order))
        for n, cap in zip(order, captions):
            self.assertEqual(words(detex(cap)), words(caps[n]), n)
            self.assertTrue((tdir / f"{n}.tex").exists())
            body = (tdir / f"{n}.tex").read_text(encoding="utf-8")
            if f"\\input{{material/tables/{n}}}" not in e:      # a longtable: its rows are written out
                rows = [ln for ln in body.split("\n") if ln.rstrip().endswith("\\\\")]
                self.assertGreater(len(rows), mpa.LONG_TABLE_ROWS, n)
        self.assertEqual(len(re.findall(r"\\input\{material/tables/", e)) + e.count("\\begin{longtable}"), len(order))

    def test_tables_without_a_caption_line_are_not_included(self):
        tdir = ROOT / "report" / "material" / "tables"
        caps = {ln.split("\t")[0] for ln in read(tdir / "captions.txt").split("\n") if ln.strip()}
        e = read(APPENDIX / "E_tables_figures.tex")
        for p in tdir.glob("*.tex"):
            if p.stem not in caps:
                self.assertNotIn(p.stem, e)

    def test_three_figures_are_included_as_pdf_with_a_fallback(self):
        svgs = sorted((ROOT / "report" / "material" / "figures").glob("*.svg"))
        self.assertEqual(len(svgs), 3)
        e = read(APPENDIX / "E_tables_figures.tex")
        for s in svgs:
            self.assertIn(f"\\IfFileExists{{material/figures/{s.stem}.pdf}}{{\\includegraphics", e)
            title = html.unescape(re.search(r"<title>(.*?)</title>", read(s)).group(1))
            cap = re.search(r"\\caption\{(.*?)\}\\label\{app:fig:" + s.stem + r"\}", e).group(1)
            self.assertIn(" ".join(words(title)), " ".join(words(detex(cap))))
        self.assertEqual(e.count("\\begin{figure}"), 3)

    def test_caption_generation_from_an_svg(self):
        svg = ("<svg><title>Plot of a &amp; b</title><text>x</text><text>Source: a/b.json.</text>"
               "<text>Labels: k / n.</text></svg>")
        self.assertEqual(mpa.svg_caption(svg, "f.svg"), "Plot of a & b. Source: a/b.json. Labels: k / n.")
        with self.assertRaises(mpa.ConvertError):
            mpa.svg_caption("<svg><title>T</title></svg>", "f.svg")
        with self.assertRaises(mpa.ConvertError):
            mpa.svg_caption("<svg></svg>", "f.svg")


class FailureIndexTests(unittest.TestCase):
    def setUp(self):
        self.log = read(ROOT / "logs" / "failures.md")
        self.tex = read(APPENDIX / "F_failure_index.tex")
        self.rows = {}
        for m in re.finditer(r"(?m)^F(\d+) & (.*) & (.*) \\\\$", self.tex):
            n = int(m.group(1))
            self.assertNotIn(n, self.rows, f"F{n} listed twice")
            self.rows[n] = (m.group(2), m.group(3))

    def test_every_number_is_listed_once_except_those_the_log_does_not_have(self):
        highest = max(int(n) for n in re.findall(r"(?m)^## F(\d+) ", self.log))
        self.assertGreaterEqual(highest, 37)
        self.assertEqual(max(self.rows), highest)
        missing = [k for k in range(1, highest + 1) if k not in self.rows]
        # F19 has no entry of its own in the log: the index says so instead of inventing a row
        self.assertEqual(missing, [19])
        self.assertIn("The log has no entry F19.", self.tex)
        self.assertEqual(len(self.rows), highest - len(missing))
        self.assertIn(f"has {len(self.rows)} entries numbered F1 to F{highest}", self.tex)

    def test_titles_and_dates_are_the_headings_as_written(self):
        heads = re.findall(r"(?m)^## F(\d+) \u2014 (.+) \u2014 (\S.*)$", self.log)
        self.assertEqual(len(heads), len(self.rows) - 1)
        for num, title, date in heads:
            t, d = self.rows[int(num)]
            self.assertEqual(words(detex(t)), words(title), num)
            self.assertEqual(words(detex(d)), words(date), num)
            self.assertEqual(re.search(r"\d{4}-\d{2}-\d{2}", d).group(0), re.search(r"\d{4}-\d{2}-\d{2}", date).group(0))

    def test_f24_is_taken_from_its_bullet_and_said_so(self):
        bullet = re.search(r"(?m)^- \*\*F24 (\(.+?\):.+?)\*\*", self.log).group(1)
        t, d = self.rows[24]
        self.assertEqual(words(detex(t)), words(bullet))
        self.assertEqual(d, "2026-10-28")
        self.assertIn("F24 has no heading of its own", self.tex)

    def test_longtable_without_status_column(self):
        self.assertIn("\\begin{longtable}", self.tex)
        head = re.search(r"No\. & .*? \\\\", self.tex).group(0)
        self.assertEqual(head.count("&"), 2)
        self.assertNotIn("tatus", head)

    def test_parsing_rules(self):
        text = ("# Failure log\n\n## F1 \u2014 first \u2014 2026-10-28\n- x\n## F2 \u2014 second one \u2014 2026-11-01 (extra)\n"
                "## Stress tests\n\n## Second run \u2014 2026-11-02\n- **F3 (area): odd thing.** body\n"
                "- **F2 follow-up (x):** ignored\n")
        got = mpa.failure_entries(text)
        self.assertEqual([(e["number"], e["title"], e["date"], e["kind"]) for e in got],
                         [(1, "first", "2026-10-28", "heading"), (2, "second one", "2026-11-01 (extra)", "heading"),
                          (3, "(area): odd thing.", "2026-11-02", "bullet")])
        with self.assertRaises(mpa.ConvertError):
            mpa.failure_entries("## F1 \u2014 a \u2014 2026-10-28\n## F1 \u2014 b \u2014 2026-10-28\n")


if __name__ == "__main__":
    unittest.main()
