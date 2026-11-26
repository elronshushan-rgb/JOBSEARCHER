"""Repair Hebrew text that a PDF extractor returned in visual (reversed) order.

Background: most PDF producers (Word, Google Docs, LaTeX) place Hebrew glyphs in *visual*
order, i.e. left to right as they appear on the page. Extractors such as pdfplumber read
glyphs by x-position, so Hebrew comes out reversed ("םולש" instead of "שלום"), while
embedded Latin words and numbers keep their order.

Detection uses Hebrew final letters (ך ם ן ף ץ), which only appear at the *end* of a word
in correct (logical) text. In reversed text they appear at the *start* of words, and the
non-final forms (כ מ נ פ צ) appear at the end. The decision is made once per document,
since a PDF is consistently either visual or logical.

Fix: re-running the Unicode bidi algorithm with an RTL base direction on a visual line
turns it back into logical order while keeping LTR runs (React, 050-1234567) intact.
"""

from __future__ import annotations

import re

from bidi import get_display  # type: ignore[import-untyped]

HEBREW_CHAR = re.compile(r"[֐-׿]")
HEBREW_WORD = re.compile(r"[א-ת]{2,}")
FINAL_FORMS = set("ךםןףץ")
NONFINAL_OF_FINALS = set("כמנפצ")


def has_hebrew(text: str) -> bool:
    return HEBREW_CHAR.search(text) is not None


def visual_order_score(text: str) -> int:
    """Positive => looks reversed (visual order); negative => looks logical; 0 => unknown."""
    logical = visual = 0
    for word in HEBREW_WORD.findall(text):
        first, last = word[0], word[-1]
        if last in FINAL_FORMS:
            logical += 1
        if first in FINAL_FORMS:
            visual += 1
        if last in NONFINAL_OF_FINALS:
            visual += 1
    return visual - logical


def is_visual_order(text: str) -> bool:
    return visual_order_score(text) > 0


def visual_line_to_logical(line: str) -> str:
    if not has_hebrew(line):
        return line
    result: str = get_display(line, base_dir="R")
    return result


def fix_hebrew_order(text: str) -> str:
    """Return text in logical order. No-op if the text has no Hebrew or is already logical."""
    if not has_hebrew(text) or not is_visual_order(text):
        return text
    return "\n".join(visual_line_to_logical(line) for line in text.split("\n"))
