"""Resume upload endpoint.

Single-user app: uploading a new resume replaces the previous one (file + row).
"""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db.models import Resume
from app.db.session import DbSession
from app.errors import AppError
from app.resume.extract import detect_language, extract_text
from app.resume.storage import delete_file, save_file
from app.resume.validation import validate_resume_file
from app.settings import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["resume"])

READ_CHUNK = 64 * 1024


class ResumeOut(BaseModel):
    id: str
    file_kind: str
    language: str
    char_count: int
    created_at: datetime


def _to_out(r: Resume) -> ResumeOut:
    return ResumeOut(
        id=r.id, file_kind=r.file_kind, language=r.language,
        char_count=len(r.text), created_at=r.created_at,
    )


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read the upload in chunks, stopping as soon as it exceeds the limit."""
    buf = bytearray()
    while chunk := await file.read(READ_CHUNK):
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise AppError("RESUME_TOO_LARGE", status_code=413, max_mb=max_bytes // (1024 * 1024))
    return bytes(buf)


def remove_all_resumes(session: Session) -> None:
    settings = get_settings()
    for old in session.scalars(select(Resume)).all():
        delete_file(settings.upload_path, old.stored_filename)
        session.delete(old)


def _store_resume(session: Session, filename: str | None, data: bytes) -> ResumeOut:
    """CPU-bound parsing + DB writes; run in a worker thread."""
    settings = get_settings()
    kind = validate_resume_file(filename, data, settings.max_upload_bytes)
    text = extract_text(kind, data)  # raises Hebrew-mapped AppError on failure

    remove_all_resumes(session)
    stored = save_file(settings.upload_path, data, kind)
    resume = Resume(stored_filename=stored, file_kind=kind, language=detect_language(text), text=text)
    session.add(resume)
    session.commit()
    # Log metadata only — never the content or the original filename (may contain a name).
    logger.info("Resume stored id=%s kind=%s chars=%d", resume.id, kind, len(text))
    return _to_out(resume)


@router.post("/resume", response_model=ResumeOut, status_code=201)
async def upload_resume(file: UploadFile, session: DbSession) -> ResumeOut:
    data = await _read_limited(file, get_settings().max_upload_bytes)
    return await run_in_threadpool(_store_resume, session, file.filename, data)


@router.get("/resume", response_model=ResumeOut)
def get_resume(session: DbSession) -> ResumeOut:
    resume = session.scalars(select(Resume).order_by(Resume.created_at.desc())).first()
    if resume is None:
        raise AppError("NOT_FOUND", status_code=404)
    return _to_out(resume)
