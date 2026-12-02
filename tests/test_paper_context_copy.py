"""The context files printed in Appendix F of the paper equal the files in context/.

Each printed copy sits between the line `% BEGIN verbatim context/<file>` and the end of its `Verbatim`
environment in report/appendix_written/H_supplement.tex. The test fails if a copy differs from its file
(line ends are compared as LF, and one final newline is ignored).
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEX = ROOT / "report" / "appendix_written" / "H_supplement.tex"
EXPECTED = ("system_prompt.md", "style_guide.md", "glossary.md", "judge_prompt.md", "judge_prompt_v2.md")
BLOCK = re.compile(
    r"^% BEGIN verbatim context/(?P<name>[\w.]+)\n"
    r"\\begin\{Verbatim\}\[[^\n]*\]\n"
    r"(?P<body>.*?)\n"
    r"\\end\{Verbatim\}\n"
    r"% END verbatim context/(?P=name)$",
    re.S | re.M,
)


def printed_copies() -> dict[str, str]:
    text = TEX.read_text(encoding="utf-8").replace("\r\n", "\n")
    return {m.group("name"): m.group("body") for m in BLOCK.finditer(text)}


def file_text(name: str) -> str:
    text = (ROOT / "context" / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    return text[:-1] if text.endswith("\n") else text


class PrintedContextFilesTests(unittest.TestCase):
    def test_every_expected_file_is_printed_once(self):
        copies = printed_copies()
        self.assertEqual(sorted(copies), sorted(EXPECTED))
        marks = re.findall(r"^% BEGIN verbatim context/([\w.]+)$", TEX.read_text(encoding="utf-8"), re.M)
        self.assertEqual(sorted(marks), sorted(EXPECTED))

    def test_each_printed_copy_equals_its_file(self):
        for name, body in printed_copies().items():
            with self.subTest(file=name):
                self.assertEqual(body, file_text(name))


if __name__ == "__main__":
    unittest.main()
