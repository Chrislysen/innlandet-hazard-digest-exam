#!/usr/bin/env python
"""Regenerate the appendices of the white paper (report/appendix/*.tex) from the project's own logs.

Standard library only; no network, no model call, no timestamps: two runs give identical files, written as UTF-8
with LF line ends, from any working directory.

    python scripts/make_paper_appendix.py            # writes report/appendix/
    python scripts/make_paper_appendix.py --out DIR  # somewhere else (used by tests/test_paper_appendix.py)

Files written (the paper inputs them after \\appendix, in this order; paths inside them are relative to report/):

  preamble.tex           \\DeclareUnicodeCharacter lines and macros the other files need (input in the preamble)
  A_prompt_log.tex       logs/prompts.md, converted from Markdown
  B_evaluation_log.tex   the console output and summary.md of one full development evaluation, verbatim, and the
                         summary.md of the held-out run with the AI backend, verbatim
  C_meeting_reports.tex  logs/meetings/2026-*_meeting-01..08.md and the individual working session, converted
  D_context_files.tex    context/*.md, verbatim
  E_tables_figures.tex   every table of report/material/tables with a caption line in captions.txt, and the figures
  F_failure_index.tex    one row per entry of logs/failures.md

The generator reads report/material/tables, so it has to be run again whenever that folder or captions.txt changes
(tests/test_paper_appendix.py fails until it is). Anything it does not know how to convert stops it with an error
naming the file and the construct: nothing is dropped or changed silently.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "report" / "appendix"
GENERATOR = "scripts/make_paper_appendix.py"

DEV_RUN = "20261202_154205_template_dev"
HELDOUT_RUN = "20261202_132618_claude_heldout"
CONSOLE_FILE = "report/material/evaluation_console_20261202_154205.txt"
CONTEXT_FILES = ["system_prompt.md", "style_guide.md", "glossary.md", "judge_prompt.md", "judge_prompt_v2.md"]
INDIVIDUAL_SESSION = "2026-10-28_individual-working-session.md"
LONG_TABLE_ROWS = 40          # a table with more rows than this becomes a longtable

# What a reader of each context file is, as the documents say it (document, phrase that must occur in it).
RECIPIENTS = {
    "system_prompt.md": (
        "Received by the drafting agent, the model without tools that writes the summary; it holds the summary contract.",
        [("docs/ARCHITECTURE.md", "the summary contract in `context/system_prompt.md`"),
         ("README.md", "| 3 Draft | AI agent through the Claude Code CLI with **no tools**")]),
    "judge_prompt.md": (
        "Received by the advisory judge, a second model call that flags sentences NVE's text does not support.",
        [("docs/ARCHITECTURE.md", "`judge.py`, a second model call that flags sentences NVE's text does not support"),
         ("docs/ARCHITECTURE.md", "the summary contract and the judge prompts")]),
    "judge_prompt_v2.md": (
        "Received by the advisory judge, a second model call that flags sentences NVE's text does not support.",
        [("docs/ARCHITECTURE.md", "`judge.py`, a second model call that flags sentences NVE's text does not support"),
         ("docs/ARCHITECTURE.md", "the summary contract and the judge prompts")]),
}

# Non-ASCII characters LaTeX (pdflatex, inputenc utf8, T1) handles without a declaration, and those the preamble declares.
NATIVE_CHARS = set("æøåÆØÅäöüÄÖÜéèêëáàâóòôúùûíìîñçÇß\u2013\u2014\u2018\u2019\u201c\u201d\u2026\u00b7\u00d7\u00b1\u00a0")
DECLARED_CHARS = {
    "\u2192": r"\ensuremath{\rightarrow}",
    "\u2190": r"\ensuremath{\leftarrow}",
    "\u2265": r"\ensuremath{\geq}",
    "\u2264": r"\ensuremath{\leq}",
    "\u2248": r"\ensuremath{\approx}",
    "\u2212": r"\ensuremath{-}",
    "\u2717": r"\ensuremath{\times}",
    "\u2713": r"\ensuremath{\surd}",
}

LIST_OPTS = "leftmargin=1.5em,itemsep=0.15em,topsep=0.25em,parsep=0pt"
VERB_OPTS = ("fontsize=\\scriptsize,breaklines=true,breakafter=/\\\\_,frame=lines,framesep=2mm,"
             "rulecolor=\\color{black!40}")


class ConvertError(Exception):
    """A source holds something the converter does not know how to turn into LaTeX."""


# ------------------------------------------------------------------------------------------------ reading
def read_text(path: Path) -> str:
    """UTF-8 text with LF line ends. A BOM, a stray CR or a character that cannot be decoded stops the run."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ConvertError(f"{path}: not valid UTF-8 ({e})") from e
    if text.startswith("\ufeff"):
        raise ConvertError(f"{path}: starts with a byte order mark")
    text = text.replace("\r\n", "\n")
    if "\r" in text:
        raise ConvertError(f"{path}: a carriage return that is not part of a CRLF line end")
    return text


# ------------------------------------------------------------------------------------------------ escaping
SPECIAL = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "%": r"\%", "&": r"\&", "#": r"\#",
    "_": r"\_", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}",
    ">": r"\textgreater{}", "|": r"\textbar{}",
}
TT_SPECIAL = dict(SPECIAL)
TT_SPECIAL.update({'"': r"\textquotedbl{}", "'": r"\textquotesingle{}", "`": r"\textasciigrave{}"})
TT_BREAK_AFTER = set("/_-:=,")


def check_char(c: str, where: str = "") -> None:
    if c in "\n\t":
        return
    o = ord(c)
    if o < 32 or o == 127:
        raise ConvertError(f"{where}control character U+{o:04X} cannot be converted")
    if o > 127 and c not in NATIVE_CHARS and c not in DECLARED_CHARS:
        raise ConvertError(f"{where}no LaTeX rule for the character {c!r} (U+{o:04X}); add it to NATIVE_CHARS or "
                           "DECLARED_CHARS in scripts/make_paper_appendix.py")


def esc_plain(s: str, prev: str = "") -> str:
    """Running text: LaTeX specials escaped; straight quotes become LaTeX quotes (opening or closing by context);
    dash and comma runs are kept literally instead of turning into ligatures."""
    out = []
    for i, c in enumerate(s):
        p = s[i - 1] if i else prev
        nxt = s[i + 1] if i + 1 < len(s) else ""
        check_char(c)
        if c == '"':
            out.append("``" if (p == "" or p.isspace() or p in "([{-\u2013\u2014/") else "''")
        elif c == "'":
            opening = (p == "" or p.isspace() or p in "([{\u2013\u2014/") and nxt.isalnum()
            out.append("`" if opening else "'")
        elif c == "`":
            raise ConvertError("a backtick outside a code span")
        elif c == "-" and nxt == "-":
            out.append("-{}")
        elif c == "," and nxt == ",":
            out.append(",{}")
        elif c == "\n":
            out.append(" ")
        elif c in SPECIAL:
            out.append(SPECIAL[c])
        else:
            out.append(c)
    return "".join(out)


def tt(s: str) -> str:
    """Inline code: \\texttt with break opportunities after slashes, underscores, dots, hyphens and the like."""
    out = []
    for i, c in enumerate(s):
        check_char(c)
        out.append(TT_SPECIAL.get(c, c))
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if c == "-":
            if nxt == "-":
                out.append("{}")        # keep -- as two hyphens (T1 typewriter fonts have an en-dash ligature)
            elif nxt.isalnum() and s[i - 1:i].isalnum():
                out.append(r"\allowbreak{}")
        elif c == "," and nxt == ",":
            out.append("{}")
        elif c in TT_BREAK_AFTER and nxt and not nxt.isspace():
            out.append(r"\allowbreak{}")
        elif c == "." and nxt and not nxt.isspace() and not (s[i - 1:i].isdigit() and nxt.isdigit()):
            out.append(r"\allowbreak{}")
    return r"\texttt{" + "".join(out) + "}"


PATH_RE = re.compile(r"(?<![\w/.-])[\w.\-]+(?:/[\w.\-]+)+")


def esc_with_paths(s: str) -> str:
    """Plain text in which path-like tokens (a/b.c) are set as breakable code, for captions and headers."""
    out, pos = [], 0
    for m in PATH_RE.finditer(s):
        tok = m.group(0)
        trail = ""
        while tok and tok[-1] in ".,;:":
            trail = tok[-1] + trail
            tok = tok[:-1]
        out.append(esc_plain(s[pos:m.start()], s[pos - 1] if pos else ""))
        out.append(tt(tok))
        pos = m.end() - len(trail)
    out.append(esc_plain(s[pos:], s[pos - 1] if pos else ""))
    return "".join(out)


# ------------------------------------------------------------------------------------------------ inline Markdown
PUNCT = set("\\`*_{}[]()#+-.!|<>~\"'&$%^=:;,/@")
URL_RE = re.compile(r"https?://[^\s<>\]\)`]+")
AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>")


def _skip_code(s: str, i: int) -> int:
    """If a code span starts at s[i], return the index after it, else i."""
    m = re.match(r"`+", s[i:])
    if not m:
        return i
    k = len(m.group(0))
    c = re.compile(r"(?<!`)" + "`" * k + r"(?!`)").search(s, i + k)
    return c.end() if c else i


def _find_close(s: str, start: int, delim: str) -> int:
    j = start
    while j < len(s):
        if s[j] == "`":
            k = _skip_code(s, j)
            j = k if k > j else j + 1
            continue
        if s[j] == "\\" and j + 1 < len(s):
            j += 2
            continue
        if s.startswith(delim, j) and j > start and not s[j - 1].isspace():
            if delim == "*" and s.startswith("**", j):
                j += 2
                continue
            if delim == "_" and j + 1 < len(s) and s[j + 1].isalnum():
                j += 1
                continue
            return j
        j += 1
    return -1


def _find_bracket_end(s: str, i: int) -> int:
    depth = 0
    j = i
    while j < len(s):
        c = s[j]
        if c == "`":
            k = _skip_code(s, j)
            j = k if k > j else j + 1
            continue
        if c == "\\":
            j += 2
            continue
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return -1


def _url_arg(u: str) -> str:
    return u.replace("%", r"\%").replace("#", r"\#")


def inline(s: str, prev: str = "") -> str:
    out: list[str] = []
    run: list[str] = []
    run_prev = prev
    last = prev

    def flush():
        nonlocal run, run_prev
        if run:
            out.append(esc_plain("".join(run), run_prev))
            run = []
        run_prev = last

    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n and s[i + 1] in PUNCT:
            run.append(s[i + 1])
            last = s[i + 1]
            i += 2
            continue
        if c == "`":
            end = _skip_code(s, i)
            if end == i:
                raise ConvertError(f"unclosed code span in: {s!r}")
            k = len(re.match(r"`+", s[i:]).group(0))
            body = s[i + k:end - k]
            if len(body) > 1 and body.startswith(" ") and body.endswith(" ") and body.strip():
                body = body[1:-1]
            flush()
            out.append(tt(body))
            last = "`"
            run_prev = last
            i = end
            continue
        if s.startswith("![", i):
            raise ConvertError(f"images are not supported: {s!r}")
        if c == "[":
            if s.startswith("[^", i):
                raise ConvertError(f"footnotes are not supported: {s!r}")
            e = _find_bracket_end(s, i)
            if e != -1 and s.startswith("(", e + 1):
                depth, j = 0, e + 1
                close = -1
                while j < n:
                    if s[j] == "(":
                        depth += 1
                    elif s[j] == ")":
                        depth -= 1
                        if depth == 0:
                            close = j
                            break
                    j += 1
                if close == -1:
                    raise ConvertError(f"unclosed link target in: {s!r}")
                target = s[e + 2:close].strip()
                url = target.split(" ", 1)[0].strip("<>")
                label = s[i + 1:e]
                flush()
                if label == url:
                    out.append(r"\url{" + url + "}")
                else:
                    out.append(r"\href{" + _url_arg(url) + "}{" + inline(label, "") + "}")
                last = ")"
                run_prev = last
                i = close + 1
                continue
            if e != -1 and (s.startswith("[", e + 1) or s.startswith(":", e + 1)):
                raise ConvertError(f"reference-style links are not supported: {s!r}")
        if c == "<":
            m = AUTOLINK_RE.match(s, i)
            if m:
                flush()
                out.append(r"\url{" + m.group(1) + "}")
                last = ">"
                run_prev = last
                i = m.end()
                continue
        if c == "h" and (i == 0 or not s[i - 1].isalnum()) and URL_RE.match(s, i):
            m = URL_RE.match(s, i)
            url = m.group(0)
            while url and url[-1] in ".,;:!?":
                url = url[:-1]
            flush()
            out.append(r"\url{" + url + "}")
            last = url[-1]
            run_prev = last
            i += len(url)
            continue
        if s.startswith("**", i) or s.startswith("__", i):
            d = s[i:i + 2]
            if i + 2 < n and not s[i + 2].isspace():
                j = _find_close(s, i + 2, d)
                if j == -1:
                    raise ConvertError(f"unclosed {d} in: {s!r}")
                flush()
                out.append(r"\textbf{" + inline(s[i + 2:j], last) + "}")
                last = d[0]
                run_prev = last
                i = j + 2
                continue
        if c in "*_" and i + 1 < n and not s[i + 1].isspace():
            ok = True
            if c == "_" and i > 0 and s[i - 1].isalnum():
                ok = False
            if ok:
                j = _find_close(s, i + 1, c)
                if j != -1:
                    flush()
                    out.append(r"\emph{" + inline(s[i + 1:j], last) + "}")
                    last = c
                    run_prev = last
                    i = j + 1
                    continue
        run.append(c)
        last = c
        i += 1
    flush()
    return "".join(out)


# ------------------------------------------------------------------------------------------------ block Markdown
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
BULLET_RE = re.compile(r"^(\s*)([-*+])\s+(.*)$")
NUMBER_RE = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
HR_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)\s*(\S*)\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")
REFDEF_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s")
HEAD_CMDS = ("subsection*", "subsubsection*", "paragraph*", "subparagraph*")


def verbatim_block(text: str, where: str = "") -> str:
    """A fvextra Verbatim block holding `text` exactly (one final line end dropped)."""
    if "\\end{Verbatim}" in text:
        raise ConvertError(f"{where}contains \\end{{Verbatim}}")
    if "\t" in text:
        raise ConvertError(f"{where}contains a tab character, which a verbatim block would expand")
    for c in set(text):
        check_char(c, where)
    body = text[:-1] if text.endswith("\n") else text
    return "\\begin{Verbatim}[" + VERB_OPTS + "]\n" + body + "\n\\end{Verbatim}"


def _is_block_start(line: str, nxt: str | None) -> bool:
    if HEADING_RE.match(line) or FENCE_RE.match(line) or HR_RE.match(line) or line.lstrip().startswith(">"):
        return True
    if BULLET_RE.match(line) or NUMBER_RE.match(line):
        return True
    if "|" in line and nxt is not None and TABLE_SEP_RE.match(nxt) and "-" in nxt:
        return True
    return False


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells, cur, i = [], [], 0
    while i < len(line):
        c = line[i]
        if c == "`":
            k = _skip_code(line, i)
            if k > i:
                cur.append(line[i:k])
                i = k
                continue
        if c == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            cur.append("|")
            i += 2
            continue
        if c == "|":
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def _table(rows: list[str]) -> str:
    head = _split_row(rows[0])
    seps = _split_row(rows[1])
    body = [_split_row(r) for r in rows[2:]]
    ncol = len(head)
    if len(seps) != ncol or any(len(r) != ncol for r in body):
        raise ConvertError(f"table rows with a different number of cells than the header: {rows!r}")
    cols = []
    for sp in seps:
        al = (sp.startswith(":"), sp.endswith(":"))
        cols.append(">{\\raggedleft\\arraybackslash}X" if al == (False, True)
                    else ">{\\centering\\arraybackslash}X" if al == (True, True)
                    else ">{\\raggedright\\arraybackslash}X")
    lines = ["\\begin{tabularx}{\\linewidth}{" + "".join(cols) + "}", "\\toprule",
             " & ".join(inline(c) for c in head) + " \\\\", "\\midrule"]
    lines += [" & ".join(inline(c) for c in r) + " \\\\" for r in body]
    lines += ["\\bottomrule", "\\end{tabularx}"]
    return "\n".join(lines)


def _paragraph_text(lines: list[str]) -> str:
    """Join the lines of a paragraph: a soft line break is a space; a line that starts with a bold label (a header
    line such as '**Basis:** ...') starts a new line; two trailing spaces or a backslash make a hard break."""
    parts: list[str] = []
    parts_hard = False
    for k, ln in enumerate(lines):
        raw = ln.rstrip("\n")
        hard = raw.endswith("  ") or raw.endswith("\\")
        text = raw.strip()
        if raw.endswith("\\"):
            text = text[:-1].rstrip()
        if k > 0:
            parts.append(" \\\\\n" if lines[k].lstrip().startswith("**") or parts_hard else " ")
        parts.append(inline(text))
        parts_hard = hard
        if hard and k + 1 == len(lines):
            raise ConvertError("a hard line break at the end of a paragraph")
    return "".join(parts)


def _list_item_marker(line: str):
    m = BULLET_RE.match(line)
    if m:
        return ("bullet", len(m.group(1).expandtabs(4)), m.group(3), None)
    m = NUMBER_RE.match(line)
    if m:
        return ("number", len(m.group(1).expandtabs(4)), m.group(3), int(m.group(2)))
    return None


def _parse_list(lines: list[str], i: int, top: str) -> tuple[str, int]:
    first = _list_item_marker(lines[i])
    kind, indent = first[0], first[1]
    items: list[tuple[str, list[str]]] = []   # (text, nested blocks)
    numbers: list[int] = []
    n = len(lines)
    while i < n:
        mk = _list_item_marker(lines[i])
        if mk is None or mk[1] != indent or mk[0] != kind:
            break
        text_lines = [mk[2]]
        if kind == "number":
            numbers.append(mk[3])
        nested: list[str] = []
        i += 1
        while i < n:
            ln = lines[i]
            if ln.strip() == "":
                j = i
                while j < n and lines[j].strip() == "":
                    j += 1
                if j < n and (len(lines[j]) - len(lines[j].lstrip())) > indent and _list_item_marker(lines[j]) is None:
                    raise ConvertError(f"a second paragraph inside a list item is not supported: {lines[j]!r}")
                if j < n and _list_item_marker(lines[j]) and _list_item_marker(lines[j])[1] > indent:
                    i = j
                    continue
                break
            m2 = _list_item_marker(ln)
            if m2 and m2[1] > indent:
                sub, i = _parse_list(lines, i, top)
                nested.append(sub)
                continue
            if m2 and m2[1] <= indent:
                break
            if _is_block_start(ln, lines[i + 1] if i + 1 < n else None):
                break
            if nested:
                raise ConvertError(f"text after a nested list inside a list item: {ln!r}")
            text_lines.append(ln.strip())
            i += 1
        items.append((_paragraph_text(text_lines), nested))
    if kind == "number":
        for a, b in zip(numbers, numbers[1:]):
            if b != a + 1:
                raise ConvertError(f"numbered list that does not count up by one: {numbers}")
    env = "itemize" if kind == "bullet" else "enumerate"
    opts = LIST_OPTS if kind == "bullet" else (
        "label=\\arabic*.," + (f"start={numbers[0]}," if numbers[0] != 1 else "") + LIST_OPTS)
    out = ["\\begin{" + env + "}[" + opts + "]"]
    for text, nested in items:
        out.append("\\item " + text)
        out.extend(nested)
    out.append("\\end{" + env + "}")
    return "\n".join(out), i


def md_to_latex(md: str, heading_cmds: tuple[str, ...] = HEAD_CMDS, source: str = "") -> str:
    """Convert Markdown to LaTeX. Heading level 1 uses heading_cmds[0], level 2 heading_cmds[1], and so on.
    Supported: headings, paragraphs, bold, italics, inline code, links and bare URLs, bullet and numbered lists
    (nested, wrapped lines), pipe tables, block quotes, horizontal rules, fenced code. Anything else stops with
    a ConvertError."""
    where = f"{source}: " if source else ""
    try:
        return _convert(md.replace("\r\n", "\n").split("\n"), heading_cmds)
    except ConvertError as e:
        raise ConvertError(where + str(e)) from None


def _convert(lines: list[str], heading_cmds: tuple[str, ...]) -> str:
    blocks: list[str] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < n else None
        if line.strip() == "":
            i += 1
            continue
        if REFDEF_RE.match(line):
            raise ConvertError(f"reference-style link definitions are not supported: {line!r}")
        m = HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            if level > len(heading_cmds):
                raise ConvertError(f"heading level {level} is deeper than the converter maps: {line!r}")
            blocks.append("\\" + heading_cmds[level - 1] + "{" + inline(m.group(2)) + "}")
            i += 1
            continue
        m = FENCE_RE.match(line)
        if m:
            fence = m.group(1)
            j = i + 1
            body = []
            while j < n and not lines[j].strip().startswith(fence):
                body.append(lines[j])
                j += 1
            if j >= n:
                raise ConvertError(f"unclosed code fence at: {line!r}")
            blocks.append(verbatim_block("\n".join(body)))
            i = j + 1
            continue
        if HR_RE.match(line):
            blocks.append("\\par\\noindent\\rule{\\linewidth}{0.4pt}\\par")
            i += 1
            continue
        if line.lstrip().startswith(">"):
            quoted = []
            while i < n and lines[i].lstrip().startswith(">"):
                quoted.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            if any(q.lstrip().startswith(">") for q in quoted):
                raise ConvertError("nested block quotes are not supported")
            blocks.append("\\begin{quote}\n" + _convert(quoted, heading_cmds) + "\n\\end{quote}")
            continue
        if "|" in line and nxt is not None and TABLE_SEP_RE.match(nxt) and "-" in nxt:
            rows = [line, nxt]
            j = i + 2
            while j < n and lines[j].strip() != "" and "|" in lines[j]:
                rows.append(lines[j])
                j += 1
            blocks.append(_table(rows))
            i = j
            continue
        if _list_item_marker(line):
            text, i = _parse_list(lines, i, "")
            blocks.append(text)
            continue
        if line.startswith("    ") or line.startswith("\t"):
            raise ConvertError(f"indented code blocks are not supported: {line!r}")
        if line.lstrip().startswith("<") and re.match(r"^\s*</?[A-Za-z!]", line):
            raise ConvertError(f"raw HTML is not supported: {line!r}")
        if re.match(r"^\s*(=+|-+)\s*$", nxt or "x"):
            raise ConvertError(f"setext headings are not supported: {line!r}")
        para = [line]
        i += 1
        while i < n and lines[i].strip() != "" and not _is_block_start(lines[i], lines[i + 1] if i + 1 < n else None):
            para.append(lines[i])
            i += 1
        blocks.append(_paragraph_text(para))
    return "\n\n".join(blocks)


# ------------------------------------------------------------------------------------------------ small helpers
def rel(p: Path, root: Path) -> str:
    return p.resolve().relative_to(root.resolve()).as_posix()


def header_comment(name: str, sources: list[str]) -> str:
    return (f"% Generated by {GENERATOR} from {', '.join(sources)}. Generated file: run the script again to change it.")


def code_path(p: str) -> str:
    return tt(p)


def natural_table_key(name: str):
    m = re.match(r"^T(\d+)([a-z]*)_", name)
    if not m:
        raise ConvertError(f"table file name does not start with T<number>[letter]_: {name}")
    return (int(m.group(1)), m.group(2), name)


def table_id(name: str) -> str:
    return re.match(r"^(T\d+[a-z]*)_", name).group(1)


def read_json(p: Path):
    return json.loads(read_text(p))


# ------------------------------------------------------------------------------------------------ appendix A, C
def appendix_a(root: Path) -> str:
    src = root / "logs" / "prompts.md"
    body = md_to_latex(read_text(src), source="logs/prompts.md")
    return (header_comment("A", ["logs/prompts.md"])
            + "\n\\section{Prompt log}\\label{app:prompts}\n\n"
            + "The prompt log of the project (representative excerpts) is the file " + code_path("logs/prompts.md")
            + "; it is reproduced below with its Markdown converted to \\LaTeX{} and no word changed.\n\n"
            + "% BEGIN converted logs/prompts.md\n" + body + "\n% END converted logs/prompts.md\n")


def meeting_files(root: Path) -> list[Path]:
    folder = root / "logs" / "meetings"
    files = sorted(folder.glob("2026-*_meeting-[0-9][0-9].md"))
    nums = [int(re.search(r"_meeting-(\d\d)\.md$", f.name).group(1)) for f in files]
    if nums != list(range(1, len(nums) + 1)) or not nums:
        raise ConvertError(f"meeting reports are not numbered 01..NN without a gap: {[f.name for f in files]}")
    return files


def appendix_c(root: Path) -> str:
    files = meeting_files(root)
    session = root / "logs" / "meetings" / INDIVIDUAL_SESSION
    if not session.exists():
        raise ConvertError(f"missing {session}")
    names = [f.name for f in files] + [session.name]
    words = {8: "eight"}
    count = words.get(len(files), str(len(files)))
    out = [header_comment("C", [f"logs/meetings/{n}" for n in names])]
    out.append("\\section{Meeting reports}\\label{app:meetings}\n")
    out.append(f"The {count} team meeting reports, {code_path('logs/meetings/' + files[0].name)} to "
               f"{code_path('logs/meetings/' + files[-1].name)}, and the record of one individual working session, "
               f"{code_path('logs/meetings/' + session.name)}, are reproduced below with their Markdown converted to "
               "\\LaTeX{} and no word changed; the file " + code_path("TEMPLATE_team-meeting.md")
               + " in the same folder is not included.\n")
    for f in files + [session]:
        out.append(f"% BEGIN converted logs/meetings/{f.name}")
        out.append(md_to_latex(read_text(f), source=f"logs/meetings/{f.name}"))
        out.append(f"% END converted logs/meetings/{f.name}\n")
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ appendix B
def run_meta(root: Path, run: str) -> dict:
    return read_json(root / "eval" / "results" / run / "results.json")["meta"]


def models_in(root: Path, run: str) -> list[str]:
    found = set()
    with zipfile.ZipFile(root / "eval" / "results" / run / "cases.zip") as z:
        for name in z.namelist():
            if re.fullmatch(r"cases/[^/]+/run/attempts/attempt_[^/]+\.json", name):
                for call in json.loads(z.read(name).decode("utf-8")).get("call_log") or []:
                    found.update(call.get("models_observed") or [])
    return sorted(found)


def tree_word(meta: dict) -> str:
    if "git_dirty" not in meta:
        raise ConvertError("results.json meta has no git_dirty")
    return "not clean (uncommitted changes)" if meta["git_dirty"] else "clean (no uncommitted changes)"


def appendix_b(root: Path) -> str:
    dev_dir = root / "eval" / "results" / DEV_RUN
    held_dir = root / "eval" / "results" / HELDOUT_RUN
    for d in (dev_dir, held_dir):
        for f in ("results.json", "summary.md", "manifest.json"):
            if not (d / f).exists():
                raise ConvertError(f"missing {d / f}")
    main_py = read_text(root / "src" / "hazard" / "__main__.py")
    if '"eval-verify"' not in main_py or "against its manifest.json" not in main_py:
        raise ConvertError("src/hazard/__main__.py no longer describes eval-verify as expected")
    meta = run_meta(root, DEV_RUN)
    hmeta = run_meta(root, HELDOUT_RUN)
    console_path = root / CONSOLE_FILE
    console = read_text(console_path)
    dev_summary = read_text(dev_dir / "summary.md")
    held_summary = read_text(held_dir / "summary.md")
    command = f"python -m hazard eval --backend {meta['backend']} --split {meta['split']}"
    folder = f"eval/results/{DEV_RUN}"

    wrote = [ln for ln in console.split("\n") if ln.startswith("WROTE ")]
    if len(wrote) != 1:
        raise ConvertError(f"{CONSOLE_FILE}: expected exactly one WROTE line, found {len(wrote)}")
    console_body = console[:console.index(wrote[0])]
    head, sep, _ = dev_summary.partition("## Cases")
    if console_body.rstrip() == dev_summary.rstrip():
        relation = ("The console output is identical to summary.md apart from the final line beginning WROTE, "
                    "so summary.md is not printed again.")
        print_summary = False
    elif sep and console_body.rstrip() == head.rstrip():
        relation = ("The console shows the part of " + tt("summary.md") + " before its heading ``Cases'', then one line "
                    "beginning WROTE with the result folder. The complete " + tt("summary.md") + " follows.")
        print_summary = True
    else:
        relation = "The complete " + tt("summary.md") + " of the result folder follows."
        print_summary = True

    n_sel = len(meta["selected"])
    if meta["attempted"] != meta["selected"]:
        raise ConvertError(f"{folder}: not every selected case was attempted")
    out = [header_comment("B", [CONSOLE_FILE, f"{folder}/results.json", f"{folder}/summary.md",
                                f"eval/results/{HELDOUT_RUN}/results.json", f"eval/results/{HELDOUT_RUN}/summary.md",
                                "src/hazard/__main__.py"])]
    out.append("\\section{Evaluation log: raw output of one full evaluation run}\\label{app:evallog}\n")
    out.append("\\subsection*{The run}\n")
    out.append("\\begin{itemize}[" + LIST_OPTS + "]")
    out.append("\\item Command: " + tt(command) + " (all " + str(n_sel) + " selected cases of the " + tt(meta["split"])
               + " split were run).")
    out.append("\\item Started: " + tt(meta["started"]) + ".")
    out.append("\\item Code: commit " + tt(meta["git_commit"]) + "; working tree " + esc_plain(tree_word(meta)) + ".")
    out.append("\\item Result folder: " + tt(folder) + ", with " + tt("results.json") + ", " + tt("summary.md") + ", "
               + tt("manifest.json") + " and " + tt("cases.zip") + ".")
    out.append("\\item To verify the folder against its manifest: " + tt(f"python -m hazard eval-verify {folder}")
               + ".")
    out.append("\\end{itemize}\n")
    out.append("\\subsection*{Console output, unedited}\n")
    out.append("The text below is the console output of the command above, stored as " + tt(CONSOLE_FILE) + ". "
               + relation + "\n")
    out.append("% BEGIN verbatim " + CONSOLE_FILE)
    out.append(verbatim_block(console, CONSOLE_FILE + ": "))
    out.append("% END verbatim " + CONSOLE_FILE + "\n")
    if print_summary:
        out.append("\\subsection*{" + tt(f"{folder}/summary.md") + "}\n")
        out.append("% BEGIN verbatim " + f"{folder}/summary.md")
        out.append(verbatim_block(dev_summary, f"{folder}/summary.md: "))
        out.append("% END verbatim " + f"{folder}/summary.md\n")
    hfolder = f"eval/results/{HELDOUT_RUN}"
    models = models_in(root, HELDOUT_RUN)
    if not models:
        raise ConvertError(f"{hfolder}/cases.zip records no model")
    out.append("\\subsection*{Held-out set with the AI backend: " + tt(hfolder) + "}\n")
    out.append("\\begin{itemize}[" + LIST_OPTS + "]")
    out.append("\\item Backend " + tt(hmeta["backend"]) + ", split " + tt(hmeta["split"]) + ", started "
               + tt(hmeta["started"]) + ", " + str(len(hmeta["selected"])) + " cases selected.")
    out.append("\\item Code: commit " + tt(hmeta["git_commit"]) + "; working tree " + esc_plain(tree_word(hmeta)) + ".")
    out.append("\\item Model recorded in the call logs of " + tt("cases.zip") + ": "
               + ", ".join(tt(m) for m in models) + ".")
    out.append("\\item To verify the folder against its manifest: " + tt(f"python -m hazard eval-verify {hfolder}") + ".")
    out.append("\\end{itemize}\n")
    out.append("The complete " + tt("summary.md") + " of that folder follows.\n")
    out.append("% BEGIN verbatim " + f"{hfolder}/summary.md")
    out.append(verbatim_block(held_summary, f"{hfolder}/summary.md: "))
    out.append("% END verbatim " + f"{hfolder}/summary.md")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------ appendix D
def appendix_d(root: Path) -> str:
    folder = root / "context"
    present = sorted(p.name for p in folder.iterdir() if p.is_file())
    if present != sorted(CONTEXT_FILES):
        raise ConvertError(f"context/ holds {present}, the appendix expects {sorted(CONTEXT_FILES)}")
    out = [header_comment("D", [f"context/{n}" for n in CONTEXT_FILES] + ["docs/ARCHITECTURE.md", "README.md"])]
    out.append("\\section{Context files}\\label{app:context}\n")
    out.append(f"The {len(CONTEXT_FILES)} files in " + code_path("context/")
               + " are reproduced below without change, each under its path.\n")
    docs = {}
    for name in CONTEXT_FILES:
        path = f"context/{name}"
        out.append("\\subsection*{" + code_path(path) + "}\n")
        if name in RECIPIENTS:
            sentence, checks = RECIPIENTS[name]
            for doc, phrase in checks:
                docs.setdefault(doc, read_text(root / doc))
                if phrase not in docs[doc]:
                    raise ConvertError(f"{doc} no longer contains the phrase that supports the recipient of {path}: "
                                       f"{phrase!r}")
            out.append(esc_plain(sentence) + "\n")
        out.append("% BEGIN verbatim " + path)
        out.append(verbatim_block(read_text(folder / name), path + ": "))
        out.append("% END verbatim " + path + "\n")
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ appendix E
def read_captions(root: Path) -> dict[str, tuple[str, str]]:
    caps: dict[str, tuple[str, str]] = {}
    for ln in read_text(root / "report" / "material" / "tables" / "captions.txt").split("\n"):
        if not ln.strip():
            continue
        parts = ln.split("\t")
        if len(parts) != 3 or not parts[0] or not parts[1]:
            raise ConvertError(f"captions.txt: expected name, caption, source separated by tabs: {ln!r}")
        if parts[0] in caps:
            raise ConvertError(f"captions.txt: {parts[0]} appears twice")
        caps[parts[0]] = (parts[1], parts[2])
    return caps


AMP_RE = re.compile(r"(?<!\\)&")


def _span_single_cell(row: str, ncol: int) -> str:
    """A group row such as 'Mechanical faults (17 families) &  &  & \\' becomes one cell spanning all columns, so
    that its text does not widen the first column of a longtable."""
    if not row.rstrip().endswith("\\\\"):
        return row
    cells = AMP_RE.split(row.rstrip()[:-2])
    if len(cells) == ncol and ncol > 1 and cells[0].strip() and all(not c.strip() for c in cells[1:]):
        return "\\multicolumn{%d}{@{}l}{%s} \\\\" % (ncol, cells[0].strip())
    return row


def _tabular_to_longtable(tex: str, spec_where: str) -> tuple[str, str, str]:
    """Split a booktabs tabular into (column spec, body lines) for a longtable: header, midrule, rows."""
    lines = [ln for ln in tex.split("\n") if ln.strip() and not ln.lstrip().startswith("%")]
    m = re.match(r"^\\begin\{tabular\}\{(.*)\}\s*$", lines[0]) if lines else None
    if not m or lines[-1].strip() != "\\end{tabular}" or lines[1].strip() != "\\toprule" or lines[-2].strip() != "\\bottomrule":
        raise ConvertError(f"{spec_where}: not a booktabs tabular of the expected shape")
    try:
        mid = next(k for k, ln in enumerate(lines) if ln.strip() == "\\midrule")
    except StopIteration:
        raise ConvertError(f"{spec_where}: no \\midrule") from None
    header = lines[2:mid]
    ncol = len(AMP_RE.split(header[-1].rstrip()[:-2]))
    rows = [_span_single_cell(r, ncol) for r in lines[mid + 1:-2]]
    return m.group(1), "\n".join(header) + "\n\\midrule\n", "\n".join(rows)


def tables_in(root: Path) -> list[tuple[str, str, str]]:
    """(file stem, caption, tex source) of every table that has a caption line, in natural order."""
    tdir = root / "report" / "material" / "tables"
    caps = read_captions(root)
    stems = {p.stem for p in tdir.glob("*.tex")}
    missing = sorted(set(caps) - stems)
    if missing:
        raise ConvertError(f"captions.txt names tables without a .tex file: {missing}")
    names = sorted((s for s in caps), key=natural_table_key)
    out = []
    for name in names:
        out.append((name, caps[name][0], read_text(tdir / f"{name}.tex")))
    return out


def svg_caption(svg: str, where: str) -> str:
    m = re.search(r"<title>(.*?)</title>", svg, re.S)
    if not m:
        raise ConvertError(f"{where}: no <title>")
    title = html.unescape(m.group(1)).strip()
    extra = []
    for t in re.findall(r"<text[^>]*>(.*?)</text>", svg, re.S):
        t = html.unescape(t).strip()
        if t.startswith("Source:") or t.startswith("Labels:"):
            extra.append(t)
    if not any(e.startswith("Source:") for e in extra):
        raise ConvertError(f"{where}: no line starting with 'Source:'")
    return (title if title.endswith(".") else title + ".") + " " + " ".join(extra)


def appendix_e(root: Path) -> str:
    tables = tables_in(root)
    figs = sorted((root / "report" / "material" / "figures").glob("*.svg"))
    if not tables or not figs:
        raise ConvertError("no tables or no figures found under report/material")
    out = [header_comment("E", ["report/material/tables/captions.txt"]
                          + [f"report/material/tables/{n}.tex" for n, _, _ in tables]
                          + [f"report/material/figures/{f.name}" for f in figs])]
    out.append("\\section{Full tables and figures}\\label{app:tables}\n")
    out.append(f"The {len(tables)} tables below are the files in " + code_path("report/material/tables/")
               + " that have a caption in " + code_path("captions.txt") + ", numbered as in their file names, followed by the "
               + f"{len(figs)} figures in " + code_path("report/material/figures/")
               + "; " + code_path("scripts/make_paper_material.py") + " writes them from the result files.\n")
    for name, caption, tex in tables:
        tid = table_id(name)
        cap = esc_with_paths(caption)
        rows = sum(1 for ln in tex.split("\n") if ln.rstrip().endswith("\\\\"))
        if rows > LONG_TABLE_ROWS:
            spec, header, body = _tabular_to_longtable(tex, f"{name}.tex")
            out.append("\\clearpage")
            out.append("{\\scriptsize\\setlength{\\tabcolsep}{4pt}")
            out.append("\\begin{longtable}{" + spec + "}")
            out.append("\\caption{" + cap + "}\\label{app:tab:" + tid + "}\\\\")
            out.append("\\toprule\n" + header.rstrip("\n") + "\n\\endfirsthead")
            out.append("\\toprule\n" + header.rstrip("\n") + "\n\\endhead")
            out.append("\\bottomrule\n\\endfoot")
            out.append(body)
            out.append("\\end{longtable}")
            out.append("}")
            out.append("\\clearpage\n")
        else:
            out.append("\\begin{table}[htbp]")
            out.append("\\centering\\footnotesize")
            out.append("\\caption{" + cap + "}\\label{app:tab:" + tid + "}")
            out.append("\\appfitwidth{\\input{material/tables/" + name + "}}")
            out.append("\\end{table}\n")
    for f in figs:
        cap = esc_with_paths(svg_caption(read_text(f), f.name))
        pdf = f"material/figures/{f.stem}.pdf"
        out.append("\\begin{figure}[htbp]")
        out.append("\\centering")
        out.append("\\IfFileExists{" + pdf + "}{\\includegraphics[width=\\linewidth,height=0.7\\textheight,"
                   "keepaspectratio]{" + pdf + "}}{\\fbox{\\parbox{0.9\\linewidth}{" + tt(pdf) + " not found}}}")
        out.append("\\caption{" + cap + "}\\label{app:fig:" + f.stem + "}")
        out.append("\\end{figure}\n")
    out.append("\\clearpage")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------ appendix F
FAIL_HEAD_RE = re.compile(r"^## F(\d+) \u2014 (.+) \u2014 (\S.*)$")
FAIL_BULLET_RE = re.compile(r"^- \*\*F(\d+) (\(.+?\):.+?)\*\*")


def failure_entries(text: str) -> list[dict]:
    """Entries of the failure log: every heading '## Fn — title — date', and a bullet '- **Fn (...): ...**' whose
    number has no heading of its own (taken with the date of the heading it sits under)."""
    entries: dict[int, dict] = {}
    current_heading = None
    current_date = None
    bullets = []
    for ln in text.split("\n"):
        if ln.startswith("## "):
            current_heading = ln[3:]
            hm = re.search(r" \u2014 (\d{4}-\d{2}-\d{2}.*)$", ln)
            current_date = hm.group(1) if hm else None
            m = FAIL_HEAD_RE.match(ln)
            if m:
                num = int(m.group(1))
                if num in entries:
                    raise ConvertError(f"logs/failures.md: F{num} has two headings")
                entries[num] = {"number": num, "title": m.group(2), "date": m.group(3), "kind": "heading"}
            continue
        m = FAIL_BULLET_RE.match(ln)
        if m:
            bullets.append((int(m.group(1)), m.group(2), current_heading, current_date))
    for num, title, heading, date in bullets:
        if num in entries:
            continue
        if date is None:
            raise ConvertError(f"logs/failures.md: F{num} is a bullet under a heading without a date: {heading!r}")
        entries[num] = {"number": num, "title": title, "date": date, "kind": "bullet", "heading": heading}
    return [entries[k] for k in sorted(entries)]


def appendix_f(root: Path) -> str:
    entries = failure_entries(read_text(root / "logs" / "failures.md"))
    nums = [e["number"] for e in entries]
    highest = max(nums)
    gaps = [k for k in range(1, highest + 1) if k not in nums]
    bullets = [e for e in entries if e["kind"] == "bullet"]
    lead = (f"The failure log, {code_path('logs/failures.md')}, has {len(entries)} entries numbered F1 to F{highest}; "
            "this table gives the number, the title and the date as each entry heading states them.")
    if gaps:
        lead += " The log has no entry " + ", ".join(f"F{g}" for g in gaps) + "."
    for b in bullets:
        lead += (f" F{b['number']} has no heading of its own: it is a bullet under the heading ``"
                 + esc_plain(b["heading"].split(" \u2014 ")[0]) + f"'', and its row gives the bold lead of that bullet "
                 f"and the date of that heading.")
    out = [header_comment("F", ["logs/failures.md"])]
    out.append("\\section{Index of the failure log}\\label{app:failures}\n")
    out.append(lead + "\n")
    out.append("{\\footnotesize")
    out.append("\\begin{longtable}{@{}rp{0.56\\linewidth}p{0.28\\linewidth}@{}}")
    head = "No. & Title (as in the heading) & Date (as in the heading) \\\\"
    out.append("\\toprule\n" + head + "\n\\midrule\n\\endfirsthead")
    out.append("\\toprule\n" + head + "\n\\midrule\n\\endhead")
    out.append("\\bottomrule\n\\endfoot")
    for e in entries:
        out.append(f"F{e['number']} & {inline(e['title'])} & {inline(e['date'])} \\\\")
    out.append("\\end{longtable}")
    out.append("}")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------ preamble, build
PREAMBLE_MACROS = r"""% Appendix E: set a table at its natural width, scaled down to the line width only when it is wider than the line.
% Inside it an underscore and a slash allow a line break after them, so that paths in narrow columns can wrap.
\begingroup\catcode`\/=\active
\gdef\appslashbreak{\catcode`\/=\active \let/\slash}
\endgroup
\providecommand{\appfitwidth}[1]{\begingroup\renewcommand{\_}{\textunderscore\hspace{0pt}}\appslashbreak
  \setbox0\hbox{#1}\ifdim\wd0>\linewidth\resizebox{\linewidth}{!}{\unhbox0}\else\box0\fi\endgroup}
"""


def preamble(used: set[str]) -> str:
    lines = [header_comment("preamble", ["the characters found in the appendix sources"]).rstrip("\n")]
    lines.append("% Characters that inputenc (utf8, T1) does not know; the appendix files keep them as they are in the sources.")
    for ch in sorted(c for c in used if c in DECLARED_CHARS):
        lines.append("\\DeclareUnicodeCharacter{%04X}{%s}" % (ord(ch), DECLARED_CHARS[ch]))
    lines.append(PREAMBLE_MACROS.rstrip("\n"))
    return "\n".join(lines) + "\n"


FILES = {
    "A_prompt_log.tex": appendix_a,
    "B_evaluation_log.tex": appendix_b,
    "C_meeting_reports.tex": appendix_c,
    "D_context_files.tex": appendix_d,
    "E_tables_figures.tex": appendix_e,
    "F_failure_index.tex": appendix_f,
}


def render_all(root: Path = ROOT) -> dict[str, str]:
    """The content of every appendix file, as a dict of file name to text. Nothing is written."""
    root = Path(root)
    result = {name: fn(root) for name, fn in FILES.items()}
    used = set()
    for text in result.values():
        used.update(c for c in text if ord(c) > 127)
    # the table files are input from E: their characters count as well
    for name, _, tex in tables_in(root):
        used.update(c for c in tex if ord(c) > 127)
        for c in tex:
            check_char(c, f"{name}.tex: ")
    for c in used:
        check_char(c)
    return {"preamble.tex": preamble(used), **result}


def build(out: Path = DEFAULT_OUT, root: Path = ROOT) -> list[Path]:
    files = render_all(root)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in files.items():
        p = out / name
        with p.open("w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        written.append(p)
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder (default: report/appendix)")
    args = ap.parse_args(argv)
    try:
        written = build(args.out)
    except ConvertError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    for p in written:
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
