"""Build the white paper (report/main.pdf) and report what matters about the result.

Runs, inside report/: pdflatex, bibtex, pdflatex, pdflatex (pdflatex with -interaction=nonstopmode -halt-on-error).
Then prints
  - errors,
  - undefined references and citations,
  - overfull hboxes wider than 2 pt, with file and line numbers,
  - commands in the sources that lost their backslash to a control character (a tab followed by "exttt" typesets the
    word "exttt" and gives no LaTeX error),
  - the page on which the main text ends (the label end:maintext in main.tex) and how far down the text area of that
    page it ends, and whether that meets "no fewer than seven and no more than eight pages" of main text,
  - the total number of pages.

The position on the page is measured with \\pdfsavepos in main.tex (marktextend), which writes one line to main.aux.
Text floats that sit at the bottom of the same page are not part of that position.

Exit code 1 on any error, undefined reference or damaged command. The length verdict is printed but does not change the
exit code.

  python scripts/build_paper.py [--keep-aux]

Standard library only. The PDF stays at report/main.pdf. Without --keep-aux the build files (aux, log, out, bbl, blg,
toc, fls, fdb_latexmk, synctex.gz) are removed after a build without errors.
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
MAIN = "main"
BUILD_SUFFIXES = (".aux", ".log", ".out", ".bbl", ".blg", ".toc", ".fls", ".fdb_latexmk", ".synctex.gz")
OVERFULL_MIN_PT = 2.0
MAIN_TEXT_LAST_PAGE = 8   # the main text must end on this page: at least seven full pages, at most eight
LATEX_ARGS = ["-interaction=nonstopmode", "-halt-on-error", "--max-print-line=1000"]
TIMEOUT_S = 600
# A control character that never belongs in a source; a tab or carriage return directly before the rest of a command
# name; a line that starts with the rest of a command whose backslash-n became a line break.
DAMAGED = re.compile(
    rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
    rb"|[\t\r](?=exttt|extbf|extit|extsc|extsuperscript|extwidth|abularnewline|oprule|imes\b|ef\{|ule\b|aggedright"
    rb"|enewcommand)"
    rb"|^(?:oindent|ewline|ewpage|ewcommand|ormalsize|ocite)\b", re.M)


def run(cmd: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=REPORT, capture_output=True, timeout=TIMEOUT_S)
    except FileNotFoundError:
        return 127, f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {TIMEOUT_S} s: {' '.join(cmd)}"
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", errors="replace")


def run_retry(cmd: list[str]) -> tuple[int, str]:
    """One retry when the failure looks like a lock or a package that was being installed."""
    code, out = run(cmd)
    if code != 0 and re.search(r"lock|not found|install|can't find file", out, re.I) and not re.search(r"^!", out, re.M):
        print(f"  retrying once: {' '.join(cmd[:1])}")
        code, out = run(cmd)
    return code, out


def sources_cite() -> bool:
    files = [REPORT / f"{MAIN}.tex", *REPORT.glob("sections/*.tex"), *REPORT.glob("appendix/*.tex"),
             *REPORT.glob("floats/*.tex")]
    for f in files:
        try:
            if re.search(r"\\cite[a-z]*\s*[\[{]", f.read_text(encoding="utf-8", errors="replace")):
                return True
        except OSError:
            pass
    return False


def damaged_commands(files=None) -> list[str]:
    """Places in the sources where a command lost its backslash to a control character."""
    if files is None:
        files = [REPORT / f"{MAIN}.tex", REPORT / "references.bib", *REPORT.glob("sections/*.tex"),
                 *REPORT.glob("appendix/*.tex"), *REPORT.glob("appendix_written/*.tex"), *REPORT.glob("floats/*.tex"),
                 *REPORT.glob("material/tables/*.tex")]
    found = []
    for f in sorted(files):
        try:
            data = f.read_bytes()
        except OSError:
            continue
        for m in DAMAGED.finditer(data):
            line = data.count(b"\n", 0, m.start()) + 1
            text = data[m.start():m.start() + 24].decode("utf-8", errors="replace").split("\n")[0]
            text = "".join({"\t": "<TAB>", "\r": "<CR>"}.get(c, c if c.isprintable() else f"<0x{ord(c):02x}>")
                           for c in text)
            try:
                name = f.relative_to(ROOT).as_posix()
            except ValueError:
                name = str(f)
            found.append(f"{name} line {line}: {text}")
    return found


def to_pt(s: str) -> float:
    m = re.fullmatch(r"\s*(-?[\d.]+)\s*(sp|pt|bp|in|cm|mm|pc)?\s*", s)   # a bare number is in sp (what pdflastypos gives)
    if not m:
        raise ValueError(s)
    v, unit = float(m.group(1)), m.group(2) or "sp"
    return v * {"sp": 1 / 65536, "pt": 1.0, "bp": 72.27 / 72, "in": 72.27, "cm": 72.27 / 2.54, "mm": 72.27 / 25.4,
                "pc": 12.0}[unit]


def parse_log(log: str) -> dict:
    """Errors, undefined references and citations, overfull hboxes (with the source file) from main.log."""
    res = {"errors": [], "undefined": [], "overfull": [], "pages": None}
    lines = log.splitlines()
    stack: list[str] = []
    file_open = re.compile(r"\((\.?[^\s()]*?\.(?:tex|sty|cls|def|cfg|fd|bbl|aux|clo|ldf|cnf|dfu|out|toc|code\.tex))(?=[\s()]|$)")
    message_start = re.compile(r"^(Overfull|Underfull|LaTeX|Package|Class|!|l\.\d)")
    for i, line in enumerate(lines):
        if line.startswith("!"):
            ctx = next((l for l in lines[i + 1:i + 8] if l.startswith("l.")), "")
            res["errors"].append((line.strip() + (f"   [{ctx.strip()}]" if ctx else "")))
        m = re.match(r"Overfull \\hbox \(([\d.]+)pt too wide\)(.*)", line)
        if m and float(m.group(1)) > OVERFULL_MIN_PT:
            where = re.search(r"lines? (\d+)(?:--(\d+))?", m.group(2))
            snippet = lines[i + 1].strip()[:90] if i + 1 < len(lines) else ""
            res["overfull"].append((stack[-1] if stack else "?", where.group(0) if where else m.group(2).strip(),
                                    float(m.group(1)), snippet))
        m = re.search(r"(Reference|Citation) `([^']*)' on page (\d+) undefined", line)
        if m:
            res["undefined"].append(f"{m.group(1).lower()} {m.group(2)} (page {m.group(3)})")
        m = re.search(r"Output written on .*\((\d+) pages?", line)
        if m:
            res["pages"] = int(m.group(1))
        if message_start.match(line):
            continue
        # follow the files TeX opens and closes, to say in which file an overfull box is
        pos = 0
        while pos < len(line):
            c = line[pos]
            if c == "(":
                fm = file_open.match(line, pos)
                if fm:
                    stack.append(fm.group(1).replace("\\", "/").replace("./", ""))
                    pos = fm.end()
                    continue
            elif c == ")" and stack:
                stack.pop()
            pos += 1
    res["undefined"] = sorted(set(res["undefined"]))
    return res


def main_text_end(aux: Path) -> tuple[int, float | None] | None:
    """Page of the label end:maintext and the fraction of the text area above that point (0 = top, 1 = bottom)."""
    if not aux.exists():
        return None
    text = aux.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\\savedmaintextend\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}\{(\d+)\}",
                  text)
    if m:
        try:
            ypos, pageh, texth, topm, headh, heads, voff = (to_pt(m.group(k)) for k in range(1, 8))
            top_of_text = 72.27 + voff + topm + headh + heads    # distance from the top of the page
            frac = ((pageh - ypos) - top_of_text) / texth
            return int(m.group(8)), frac
        except ValueError:
            return int(m.group(8)), None
    m = re.search(r"\\newlabel\{end:maintext\}\{\{[^}]*\}\{(\d+)\}", text)
    return (int(m.group(1)), None) if m else None


def clean():
    for suf in BUILD_SUFFIXES:
        f = REPORT / f"{MAIN}{suf}"
        if f.exists():
            f.unlink()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build report/main.pdf and report errors, references, boxes and length.")
    ap.add_argument("--keep-aux", action="store_true", help="keep aux, log, bbl and the other build files")
    args = ap.parse_args(argv)

    pdflatex, bibtex = shutil.which("pdflatex"), shutil.which("bibtex")
    if not pdflatex or not bibtex:
        print("ERROR: pdflatex and bibtex must be on the PATH")
        return 1
    if not (REPORT / f"{MAIN}.tex").exists():
        print(f"ERROR: {REPORT / (MAIN + '.tex')} not found")
        return 1

    failed = False
    steps = [("pdflatex", [pdflatex, *LATEX_ARGS, MAIN]), ("bibtex", [bibtex, MAIN]),
             ("pdflatex", [pdflatex, *LATEX_ARGS, MAIN]), ("pdflatex", [pdflatex, *LATEX_ARGS, MAIN])]
    notes: list[str] = []
    for n, (name, cmd) in enumerate(steps, 1):
        print(f"[{n}/{len(steps)}] {name}")
        code, out = run_retry(cmd)
        if name == "bibtex":
            no_cite = bool(re.search(r"no \\citation commands|did not find any \\citation", out)) or \
                "I found no \\citation" in out
            if code != 0 and no_cite and not sources_cite():
                notes.append("bibtex: no citations in the sources (tolerated)")
            elif code != 0:
                failed = True
                notes.append(f"bibtex failed (exit {code}): " + " | ".join(
                    l.strip() for l in out.splitlines() if l.strip())[-400:])
            for l in out.splitlines():
                if l.startswith(("Warning--", "I was expecting", "I couldn't open")):
                    notes.append("bibtex: " + l.strip())
        elif code != 0:
            failed = True
            tail = [l for l in out.splitlines() if l.strip()][-8:]
            print(f"  exit {code}; last lines:\n    " + "\n    ".join(tail))
            break   # an error stops the build; the log is parsed below

    log_path = REPORT / f"{MAIN}.log"
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    info = parse_log(log)
    end = main_text_end(REPORT / f"{MAIN}.aux")

    print("\n== Result ==")
    errors = info["errors"]
    print(f"errors: {len(errors)}")
    for e in errors:
        print("  " + e)
    for n_ in notes:
        print("note: " + n_)
    print(f"undefined references and citations: {len(info['undefined'])}")
    for u in info["undefined"]:
        print("  " + u)
    print(f"overfull hboxes above {OVERFULL_MIN_PT:g} pt: {len(info['overfull'])}")
    for f, where, pt, snippet in info["overfull"]:
        print(f"  {f} {where}: {pt:g} pt too wide   {snippet}")
    damaged = damaged_commands()
    print(f"commands that lost their backslash: {len(damaged)}")
    for d in damaged:
        print("  " + d)

    length_ok = False
    if end is None:
        print("main text end: not found (label end:maintext missing or no successful build)")
    else:
        page, frac = end
        where = f"page {page}" + (f", {frac * 100:.0f}% down the text area" if frac is not None else
                                  " (position on the page could not be read)")
        length_ok = page == MAIN_TEXT_LAST_PAGE
        verdict = ("meets" if length_ok else "does NOT meet") + \
            f" 'no fewer than seven and no more than eight pages' (the main text must end on page {MAIN_TEXT_LAST_PAGE})"
        print(f"main text ends: {where}; {verdict}")
        print("  (floats at the bottom of that page are not counted in the percentage)")
    print(f"total pages: {info['pages'] if info['pages'] is not None else 'unknown'}")

    ok = not (failed or errors or info["undefined"] or damaged)
    if ok:
        if not args.keep_aux:
            clean()
    else:
        print("\nbuild files kept for inspection (see report/main.log)")
    print("\nBUILD " + ("OK" if ok else "NOT OK"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
