"""Search endpoints. A search runs in the background; the UI polls its status."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.profile import _current_profile
from app.db.models import JobMark, Search
from app.db.session import DbSession
from app.errors import AppError
from app.llm.client import LLM, get_llm_optional
from app.pipeline.search import execute_search, filters_from_profile
from app.schemas.profile import CandidateProfile
from app.settings import get_settings
from app.sources.registry import enabled_search_links, load_config
from app.sources.search_links import build_search_links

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
    also_on: list[dict[str, Any]]
    prefilter_score: float | None
    score: int | None
    reasons: list[str]
    gaps: list[str]
    unsuitable: bool
    unsuitable_reason: str | None
    mark: Literal["saved", "not_relevant"] | None


class SearchOut(BaseModel):
    id: str
    status: str
    error_code: str | None
    created_at: datetime
    finished_at: datetime | None
    ranking_status: str | None
    ranking_error: str | None
    total_found: int
    cleanup: dict[str, int]
    sources: list[dict[str, Any]]
    search_links: list[dict[str, str]]
    jobs: list[JobOut]


def sort_key(j: JobOut) -> tuple[bool, bool, float, float]:
    """Suitable before unsuitable; Claude-scored before unscored; then score; then Stage A."""
    return (j.unsuitable, j.score is None, -(j.score or 0), -(j.prefilter_score or 0))


def _out(search: Search, session: Session) -> SearchOut:
    jobs: list[JobOut] = []
    if search.status == "done":
        fps = [r.job.fingerprint for r in search.results]
        marks = {m.fingerprint: m.status for m in session.scalars(select(JobMark).where(JobMark.fingerprint.in_(fps)))}
        for r in search.results:
            j = r.job
            jobs.append(JobOut(
                id=r.id, job_id=j.id, fingerprint=j.fingerprint, title=j.title, company=j.company,
                location=j.location, description=j.description, url=j.url, source=j.source,
                posted_date=j.posted_date, salary=j.salary, is_remote=j.is_remote,
                employment_type=j.employment_type, publisher=j.publisher, also_on=j.also_on or [],
                prefilter_score=r.prefilter_score, score=r.score, reasons=r.reasons, gaps=r.gaps,
                unsuitable=r.unsuitable, unsuitable_reason=r.unsuitable_reason,
                mark=marks.get(j.fingerprint),
            ))
        jobs.sort(key=sort_key)
    return SearchOut(
        id=search.id, status=search.status, error_code=search.error_code,
        created_at=search.created_at, finished_at=search.finished_at,
        ranking_status=search.ranking_status, ranking_error=search.ranking_error,
        total_found=search.total_found, cleanup=search.cleanup or {}, sources=search.source_status, search_links=search.search_links, jobs=jobs,
    )


@router.post("/search", response_model=SearchOut, status_code=202)
def start_search(
    session: DbSession, background: BackgroundTasks, llm: Annotated[LLM | None, Depends(get_llm_optional)]
) -> SearchOut:
    settings = get_settings()
    profile_row = _current_profile(session)
    profile = CandidateProfile.model_validate(profile_row.data)
    search = Search(
        profile_id=profile_row.id,
        params={"filters": filters_from_profile(profile, settings).model_dump(mode="json"),
                "roles": [r.model_dump() for r in profile.roles],
                "locations": profile.preferences.locations},
        search_links=build_search_links(
            profile, enabled_search_links(load_config(settings.sources_config_path)), settings.max_job_age_days
        ),
    )
    session.add(search)
    session.commit()
    background.add_task(execute_search, search.id, llm)
    return _out(search, session)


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
    return _out(_latest(session), session)


@router.get("/search/{search_id}", response_model=SearchOut)
def get_search(search_id: str, session: DbSession) -> SearchOut:
    search = session.get(Search, search_id)
    if search is None:
        raise AppError("SEARCH_MISSING", status_code=404)
    return _out(search, session)


class MarkIn(BaseModel):
    status: Literal["saved", "not_relevant"] | None


@router.put("/jobs/{fingerprint}/mark")
def set_mark(fingerprint: str, body: MarkIn, session: DbSession) -> dict[str, str | None]:
    """Mark a posting as saved / not relevant, or clear the mark (status=null)."""
    if len(fingerprint) != 32 or not fingerprint.isalnum():
        raise AppError("VALIDATION", status_code=422)
    mark = session.get(JobMark, fingerprint)
    if body.status is None:
        if mark is not None:
            session.delete(mark)
    elif mark is None:
        session.add(JobMark(fingerprint=fingerprint, status=body.status))
    else:
        mark.status = body.status
    session.commit()
    return {"fingerprint": fingerprint, "status": body.status}
