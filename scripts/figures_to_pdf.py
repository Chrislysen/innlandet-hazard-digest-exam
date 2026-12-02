#!/usr/bin/env python
"""Convert the SVG figures of the paper material to vector PDF, next to the SVG files, for pdflatex.

PyMuPDF (`pip install pymupdf`, imported as `fitz`) is needed for this step only. The generator
scripts/make_paper_material.py, the tests and the rest of the repository use the standard library alone.

    python scripts/figures_to_pdf.py                 # report/material/figures/*.svg -> *.pdf
    python scripts/figures_to_pdf.py --dir DIR       # another folder of SVG files

Each SVG page is converted to a one-page PDF whose page has the size of the SVG (its width and height in points are the
pixel size of the SVG). Text and lines stay vector; nothing is rasterised.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "report" / "material" / "figures"


def convert(svg: Path) -> Path:
    import fitz  # PyMuPDF

    out = svg.with_suffix(".pdf")
    with fitz.open(svg) as doc:
        data = doc.convert_to_pdf()
    out.write_bytes(data)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="folder with the SVG files (default report/material/figures)")
    args = ap.parse_args(argv)
    try:
        import fitz  # noqa: F401
    except ImportError:
        print("PyMuPDF is not installed: pip install pymupdf", file=sys.stderr)
        return 2
    svgs = sorted(args.dir.glob("*.svg"))
    if not svgs:
        print(f"no SVG files in {args.dir}", file=sys.stderr)
        return 1
    for svg in svgs:
        out = convert(svg)
        print(f"{svg.name} -> {out.name} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
