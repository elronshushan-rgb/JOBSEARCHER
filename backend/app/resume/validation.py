"""Content-based file type detection (magic bytes), not trusting the filename."""

from __future__ import annotations

import io
import zipfile
from typing import Literal

from app.errors import AppError

FileKind = Literal["pdf", "docx"]

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
ALLOWED_EXTENSIONS: dict[str, FileKind] = {".pdf": "pdf", ".docx": "docx"}

# Zip-bomb guard: a 5 MB DOCX should never expand beyond this.
MAX_DOCX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_DOCX_ENTRIES = 2000


def _is_docx(data: bytes) -> bool:
    if not data.startswith(ZIP_MAGIC):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
            names = {i.filename for i in infos}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                return False
            if len(infos) > MAX_DOCX_ENTRIES:
                return False
            if sum(i.file_size for i in infos) > MAX_DOCX_UNCOMPRESSED_BYTES:
                return False
    except zipfile.BadZipFile:
        return False
    return True


def sniff_kind(data: bytes) -> FileKind | None:
    # Some PDF writers put a few junk bytes before the header; the spec allows the header
    # within the first 1024 bytes.
    if PDF_MAGIC in data[:1024]:
        return "pdf"
    if _is_docx(data):
        return "docx"
    return None


def validate_resume_file(filename: str | None, data: bytes, max_bytes: int) -> FileKind:
    """Return the detected kind or raise AppError with a Hebrew-mapped code."""
    if not data:
        raise AppError("RESUME_EMPTY_FILE")
    if len(data) > max_bytes:
        raise AppError("RESUME_TOO_LARGE", status_code=413, max_mb=max_bytes // (1024 * 1024))
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if filename and "." in filename else ""
    expected = ALLOWED_EXTENSIONS.get(ext)
    actual = sniff_kind(data)
    if actual is None or expected is None or actual != expected:
        raise AppError("RESUME_BAD_TYPE", status_code=415)
    return actual
