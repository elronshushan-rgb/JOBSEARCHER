from __future__ import annotations

from pathlib import Path

import pytest

from app.errors import AppError
from app.resume.bidi_fix import fix_hebrew_order, is_visual_order
from app.resume.extract import detect_language, extract_text
from tests.fixtures.resume_content import EN_LINES, EN_SKILLS_TABLE, HE_LINES

FIX = Path(__file__).parent / "fixtures"


def _read(name: str) -> bytes:
    return (FIX / name).read_bytes()


# Known limitation: on a line with two adjacent LTR runs separated only by a neutral
# character (e.g. "050-... | name@example.com"), the bidi algorithm cannot tell their
# original order apart, so they may come back swapped. All tokens are still intact.
HE_CONTACT_LINE = HE_LINES[2]


def test_hebrew_pdf_comes_out_in_logical_order() -> None:
    text = extract_text("pdf", _read("resume_he.pdf"))
    for line in HE_LINES:
        if line == HE_CONTACT_LINE:
            continue
        assert line in text, f"missing or misordered: {line!r}"
    assert detect_language(text) == "he"


def test_hebrew_pdf_contact_line_keeps_all_tokens() -> None:
    text = extract_text("pdf", _read("resume_he.pdf"))
    line = next(ln for ln in text.split("\n") if "050-0000000" in ln)
    assert line.startswith("טלפון:")
    assert sorted(line.split()) == sorted(HE_CONTACT_LINE.split())


def test_hebrew_docx_extracts_in_logical_order() -> None:
    text = extract_text("docx", _read("resume_he.docx"))
    for line in HE_LINES:
        assert line in text
    assert detect_language(text) == "he"


def test_english_pdf() -> None:
    text = extract_text("pdf", _read("resume_en.pdf"))
    for line in EN_LINES:
        assert line in text
    assert detect_language(text) == "en"


def test_english_docx_includes_table_cells() -> None:
    text = extract_text("docx", _read("resume_en.docx"))
    for line in EN_LINES:
        assert line in text
    for k, v in EN_SKILLS_TABLE:
        assert k in text and v in text


def test_scanned_pdf_raises_no_text() -> None:
    with pytest.raises(AppError) as exc:
        extract_text("pdf", _read("scanned.pdf"))
    assert exc.value.code == "RESUME_NO_TEXT"


def test_corrupt_pdf_raises_unreadable() -> None:
    with pytest.raises(AppError) as exc:
        extract_text("pdf", b"%PDF-1.4\n garbage without structure")
    assert exc.value.code == "RESUME_UNREADABLE"


class TestBidiFix:
    def test_reversed_line_is_restored(self) -> None:
        visual = "Python-ו React-ב ןויסינ תונש 5"
        assert is_visual_order(visual)
        assert fix_hebrew_order(visual) == "5 שנות ניסיון ב-React ו-Python"

    def test_logical_text_is_untouched(self) -> None:
        logical = "\n".join(HE_LINES)
        assert not is_visual_order(logical)
        assert fix_hebrew_order(logical) == logical

    def test_english_only_text_is_untouched(self) -> None:
        text = "\n".join(EN_LINES)
        assert fix_hebrew_order(text) == text

    def test_english_lines_inside_reversed_hebrew_doc_are_untouched(self) -> None:
        doc = "ןויסינ םע תחתפמ םולש\nSkills: Python, Django"
        fixed = fix_hebrew_order(doc).split("\n")
        assert fixed == ["שלום מפתחת עם ניסיון", "Skills: Python, Django"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("שלום עולם, אני מפתח תוכנה", "he"), ("Hello world, I am a developer", "en"),
     ("Senior Python developer מפתח בכיר", "mixed"), ("", "en")],
)
def test_detect_language(text: str, expected: str) -> None:
    assert detect_language(text) == expected
