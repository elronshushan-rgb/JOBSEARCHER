"""Text extraction from PDF (pdfplumber) and DOCX (python-docx)."""

from __future__ import annotations

import io
import logging
import re
from typing import Literal

import docx
import pdfplumber

from app.errors import AppError
from app.logging_conf import silence_content_loggers
from app.resume.bidi_fix import fix_hebrew_order
from app.resume.validation import FileKind

logger = logging.getLogger(__name__)
# Enforced at import too, so the guarantee holds even if logging is configured elsewhere.
silence_content_loggers()

# Below this many letters we treat the document as having no usable text (e.g. scanned PDF).
MIN_LETTERS = 50
MAX_PDF_PAGES = 30

Language = Literal["he", "en", "mixed"]

_LETTER = re.compile(r"[A-Za-zא-ת]")
_HEB = re.compile(r"[א-ת]")
_LAT = re.compile(r"[A-Za-z]")


def extract_pdf(data: bytes) -> str:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = pdf.pages[:MAX_PDF_PAGES]
            text = "\n".join((p.extract_text() or "") for p in pages)
    except Exception as exc:  # pdfminer raises many types for corrupt/encrypted files
        logger.info("PDF could not be parsed: %s", type(exc).__name__)
        raise AppError("RESUME_UNREADABLE", status_code=422) from exc
    return fix_hebrew_order(text)


def extract_docx(data: bytes) -> str:
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        logger.info("DOCX could not be parsed: %s", type(exc).__name__)
        raise AppError("RESUME_UNREADABLE", status_code=422) from exc
    parts: list[str] = [p.text for p in document.paragraphs]
    # Many resumes are laid out in tables (two-column templates).
    for table in document.tables:
        for row in table.rows:
            seen: set[int] = set()
            for cell in row.cells:
                # Merged cells repeat the same object; dedupe by identity of the XML element.
                if id(cell._tc) in seen:
                    continue
                seen.add(id(cell._tc))
                parts.append(cell.text)
    # DOCX stores text in logical order, so no bidi fix is needed.
    return "\n".join(parts)


def normalize_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in text.split("\n")]
    out = "\n".join(ln for ln in lines if ln)
    return out


def detect_language(text: str) -> Language:
    heb = len(_HEB.findall(text))
    lat = len(_LAT.findall(text))
    total = heb + lat
    if total == 0:
        return "en"
    if heb / total >= 0.6:
        return "he"
    if lat / total >= 0.8:
        return "en"
    return "mixed"


def extract_text(kind: FileKind, data: bytes) -> str:
    raw = extract_pdf(data) if kind == "pdf" else extract_docx(data)
    text = normalize_text(raw)
    if len(_LETTER.findall(text)) < MIN_LETTERS:
        raise AppError("RESUME_NO_TEXT", status_code=422)
    return text
