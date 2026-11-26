"""Regenerate the fictional resume fixtures.

Run from backend/:  .venv/bin/python -m tests.fixtures.generate_resumes

Generated files are committed, so tests don't depend on system fonts. Requires a TTF font
with Hebrew glyphs (DejaVu Sans by default; override with FIXTURE_FONT=/path/to/font.ttf).

The Hebrew PDF is written in *visual* order (as Word/Google Docs do), which is what makes
naive extraction come out reversed. This reproduces the real-world problem in tests.
"""

from __future__ import annotations

import os
from pathlib import Path

import docx
from bidi import get_display  # type: ignore[import-untyped]
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from tests.fixtures.resume_content import EN_LINES, EN_SKILLS_TABLE, HE_LINES

OUT = Path(__file__).resolve().parent
FONT = os.environ.get("FIXTURE_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _pdf(path: Path, lines: list[str], rtl: bool) -> None:
    pdfmetrics.registerFont(TTFont("Body", FONT))
    width, height = A4
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Sample resume")
    c.setFont("Body", 11)
    y = height - 60
    for line in lines:
        if rtl:
            c.drawRightString(width - 50, y, get_display(line, base_dir="R"))
        else:
            c.drawString(50, y, line)
        y -= 20
    c.save()


def _rtl_paragraph(p: docx.text.paragraph.Paragraph) -> None:
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_pr = p._p.get_or_add_pPr()
    bidi = p_pr.makeelement(qn("w:bidi"), {})
    p_pr.append(bidi)


def _docx(path: Path, lines: list[str], rtl: bool, table: list[tuple[str, str]] | None) -> None:
    d = docx.Document()
    for line in lines:
        p = d.add_paragraph(line)
        if rtl:
            _rtl_paragraph(p)
    if table:
        t = d.add_table(rows=0, cols=2)
        for k, v in table:
            row = t.add_row().cells
            row[0].text, row[1].text = k, v
    d.core_properties.author = "fixture"
    d.save(str(path))


def _scanned_pdf(path: Path) -> None:
    """A PDF with only shapes and no text layer, standing in for a scanned image."""
    c = canvas.Canvas(str(path), pagesize=A4)
    for i in range(30):
        c.rect(50, 780 - i * 22, 300 + (i % 5) * 40, 10, fill=1)
    c.save()


def main() -> None:
    _pdf(OUT / "resume_he.pdf", HE_LINES, rtl=True)
    _pdf(OUT / "resume_en.pdf", EN_LINES, rtl=False)
    _docx(OUT / "resume_he.docx", HE_LINES, rtl=True, table=None)
    _docx(OUT / "resume_en.docx", EN_LINES, rtl=False, table=EN_SKILLS_TABLE)
    _scanned_pdf(OUT / "scanned.pdf")
    print("fixtures written to", OUT)


if __name__ == "__main__":
    main()
