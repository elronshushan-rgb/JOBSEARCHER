from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from app.errors import AppError
from app.resume.validation import sniff_kind, validate_resume_file

FIX = Path(__file__).parent / "fixtures"
MB = 1024 * 1024


def test_sniff_by_content() -> None:
    assert sniff_kind((FIX / "resume_en.pdf").read_bytes()) == "pdf"
    assert sniff_kind((FIX / "resume_en.docx").read_bytes()) == "docx"
    assert sniff_kind(b"hello") is None


def test_plain_zip_is_not_docx() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "hi")
    assert sniff_kind(buf.getvalue()) is None


def test_zip_bomb_like_docx_rejected() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<x/>")
        zf.writestr("word/document.xml", "<x/>")
        zf.writestr("word/huge.bin", b"\0" * (101 * MB))
    assert len(buf.getvalue()) < 5 * MB
    assert sniff_kind(buf.getvalue()) is None


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("resume.pdf", b"MZ\x90\x00 an exe renamed to pdf"),
        ("resume.docx", (FIX / "resume_en.pdf").read_bytes()),  # extension/content mismatch
        ("resume.txt", (FIX / "resume_en.pdf").read_bytes()),   # disallowed extension
        ("resume", (FIX / "resume_en.pdf").read_bytes()),
    ],
)
def test_bad_type_rejected(filename: str, data: bytes) -> None:
    with pytest.raises(AppError) as exc:
        validate_resume_file(filename, data, 5 * MB)
    assert exc.value.code == "RESUME_BAD_TYPE"
    assert exc.value.status_code == 415


def test_too_large_and_empty() -> None:
    with pytest.raises(AppError) as exc:
        validate_resume_file("a.pdf", b"%PDF-" + b"0" * (5 * MB), 5 * MB)
    assert exc.value.code == "RESUME_TOO_LARGE"
    assert "5" in exc.value.message
    with pytest.raises(AppError) as exc:
        validate_resume_file("a.pdf", b"", 5 * MB)
    assert exc.value.code == "RESUME_EMPTY_FILE"


def test_uppercase_extension_ok() -> None:
    assert validate_resume_file("CV.PDF", (FIX / "resume_en.pdf").read_bytes(), 5 * MB) == "pdf"
