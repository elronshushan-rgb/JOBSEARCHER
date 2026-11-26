"""Search endpoints. A search runs in the background; the UI polls its status."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.profile import _current_profile
from app.db.models import Search
from app.db.session import DbSession
from app.errors import AppError
from app.pipeline.search import execute_search, filters_from_profile, linkedin_links
from app.schemas.profile import CandidateProfile
from app.settings import get_settings

router = APIRouter(tags=["search"])


class JobOut(BaseModel):
    id: str  # search-result id
    job_id: str
    fingerprint: str
    title: str
    company: str
    location: str
    description: str
    url: str
    source: str
    posted_date: datetime | None
    salary: str | None
    is_remote: bool | None
    employment_type: str | None
    publisher: str | None
    score: int | None
    reasons: list[str]
    gaps: list[str]
    unsuitable: bool
    unsuitable_reason: str | None


class SearchOut(BaseModel):
    id: str
    status: str
    error_code: str | None
    created_at: datetime
    finished_at: datetime | None
    sources: list[dict[str, Any]]
    linkedin_links: list[dict[str, str]]
    jobs: list[JobOut]


def _out(search: Search) -> SearchOut:
    jobs: list[JobOut] = []
    if search.status == "done":
        for r in search.results:
            j = r.job
            jobs.append(JobOut(
                id=r.id, job_id=j.id, fingerprint=j.fingerprint, title=j.title, company=j.company,
                location=j.location, description=j.description, url=j.url, source=j.source,
                posted_date=j.posted_date, salary=j.salary, is_remote=j.is_remote,
                employment_type=j.employment_type, publisher=j.publisher, score=r.score, reasons=r.reasons, gaps=r.gaps,
                unsuitable=r.unsuitable, unsuitable_reason=r.unsuitable_reason,
            ))
        # Until ranking exists: newest first.
        jobs.sort(key=lambda x: (x.score is None, -(x.score or 0),
                                 -(x.posted_date.timestamp() if x.posted_date else 0)))
    return SearchOut(
        id=search.id, status=search.status, error_code=search.error_code,
        created_at=search.created_at, finished_at=search.finished_at,
        sources=search.source_status, linkedin_links=search.linkedin_links, jobs=jobs,
    )


@router.post("/search", response_model=SearchOut, status_code=202)
def start_search(session: DbSession, background: BackgroundTasks) -> SearchOut:
    settings = get_settings()
    profile_row = _current_profile(session)
    profile = CandidateProfile.model_validate(profile_row.data)
    search = Search(
        profile_id=profile_row.id,
        params={"filters": filters_from_profile(profile, settings).model_dump(mode="json"),
                "roles": [r.model_dump() for r in profile.roles],
                "locations": profile.preferences.locations},
        linkedin_links=linkedin_links(profile, settings),
    )
    session.add(search)
    session.commit()
    background.add_task(execute_search, search.id)
    return _out(search)


def _latest(session: Session) -> Search:
    profile_row = _current_profile(session)
    search = session.scalars(
        select(Search).where(Search.profile_id == profile_row.id).order_by(Search.created_at.desc())
    ).first()
    if search is None:
        raise AppError("SEARCH_MISSING", status_code=404)
    return search


@router.get("/search/latest", response_model=SearchOut)
def latest_search(session: DbSession) -> SearchOut:
    return _out(_latest(session))


@router.get("/search/{search_id}", response_model=SearchOut)
def get_search(search_id: str, session: DbSession) -> SearchOut:
    search = session.get(Search, search_id)
    if search is None:
        raise AppError("SEARCH_MISSING", status_code=404)
    return _out(search)
