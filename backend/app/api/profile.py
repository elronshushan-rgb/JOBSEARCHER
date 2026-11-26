"""Profile endpoints: generate from the current resume, read, and save user edits."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Profile, Resume
from app.db.session import DbSession
from app.errors import AppError
from app.llm.client import LLM, get_llm
from app.llm.profile import generate_profile
from app.schemas.profile import CandidateProfile

logger = logging.getLogger(__name__)
router = APIRouter(tags=["profile"])


class ProfileOut(BaseModel):
    profile: CandidateProfile
    edited: bool
    updated_at: datetime


def _current_resume(session: Session) -> Resume:
    resume = session.scalars(select(Resume).order_by(Resume.created_at.desc())).first()
    if resume is None:
        raise AppError("RESUME_MISSING", status_code=404)
    return resume


def _current_profile(session: Session) -> Profile:
    resume = _current_resume(session)
    if resume.profile is None:
        raise AppError("PROFILE_MISSING", status_code=404)
    return resume.profile


def _out(p: Profile) -> ProfileOut:
    return ProfileOut(profile=CandidateProfile.model_validate(p.data), edited=p.edited, updated_at=p.updated_at)


@router.post("/profile/generate", response_model=ProfileOut)
async def generate(session: DbSession, llm: Annotated[LLM, Depends(get_llm)]) -> ProfileOut:
    """(Re)generate the profile from the current resume. Replaces any existing profile."""
    resume = _current_resume(session)
    extracted = await generate_profile(llm, resume.text)
    profile = CandidateProfile.from_extracted(extracted)
    if resume.profile is None:
        resume.profile = Profile(data=profile.model_dump(mode="json"))
    else:
        resume.profile.data = profile.model_dump(mode="json")
        resume.profile.edited = False
    session.commit()
    logger.info("Profile generated resume_id=%s roles=%d", resume.id, len(profile.roles))
    return _out(resume.profile)


@router.get("/profile", response_model=ProfileOut)
def get_profile(session: DbSession) -> ProfileOut:
    return _out(_current_profile(session))


@router.put("/profile", response_model=ProfileOut)
def update_profile(body: CandidateProfile, session: DbSession) -> ProfileOut:
    p = _current_profile(session)
    p.data = body.model_dump(mode="json")
    p.edited = True
    session.commit()
    return _out(p)
