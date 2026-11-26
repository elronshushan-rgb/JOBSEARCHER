"""Search orchestration: fan out to all enabled sources concurrently, isolate failures,
use the cache, and persist the merged jobs for a Search.

Ranking (Phase 5) and cross-source dedup (Phase 6) plug in after `_collect`.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import JobRecord, Search, SearchResult
from app.db.session import new_session
from app.llm.client import LLM
from app.llm.ranking import rank_jobs
from app.pipeline.cache import cache_get, cache_key, cache_set
from app.pipeline.dedup import dedupe
from app.pipeline.filters import apply_filters
from app.pipeline.prefilter import top_jobs
from app.schemas.profile import CandidateProfile
from app.settings import Settings, get_settings
from app.sources.base import Job, JobSource, SearchFilters, SourceError, SourceNotConfigured
from app.sources.linkedin_link import linkedin_search_url
from app.sources.registry import build_enabled_sources

logger = logging.getLogger(__name__)

# Locations searched when the user chose none.
DEFAULT_LOCATIONS: list[str | None] = [None]
MAX_LINKEDIN_LINKS = 5

SourceState = Literal["ok", "partial", "failed", "not_configured"]


@dataclass
class SourceRun:
    source: str
    display_name: str
    status: SourceState = "ok"
    job_count: int = 0
    cached_calls: int = 0
    failed_calls: int = 0
    jobs: list[Job] = field(default_factory=list, repr=False)

    def summary(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("jobs")
        return d


def filters_from_profile(profile: CandidateProfile, settings: Settings) -> SearchFilters:
    return SearchFilters(
        work_modes=profile.preferences.work_modes,
        job_scope=profile.preferences.job_scope,
        max_age_days=settings.max_job_age_days,
    )


def queries_for(profile: CandidateProfile, source: JobSource) -> list[str]:
    """Role titles in the languages the source supports, best-fit roles first, de-duplicated."""
    out: list[str] = []
    for role in profile.roles:
        for lang, title in (("en", role.title_en), ("he", role.title_he)):
            if lang in source.query_languages and title and title.casefold() not in {q.casefold() for q in out}:
                out.append(title)
    return out


def plan_calls(profile: CandidateProfile, source: JobSource) -> list[tuple[str, str | None]]:
    locations: list[str | None] = list(profile.preferences.locations) or DEFAULT_LOCATIONS
    calls = [(q, loc) for q in queries_for(profile, source) for loc in locations]
    return calls[: source.max_calls_per_search]


def linkedin_links(profile: CandidateProfile, settings: Settings) -> list[dict[str, str]]:
    location = profile.preferences.locations[0] if profile.preferences.locations else None
    return [
        {"label": role.title_en,
         "url": linkedin_search_url(role.title_en, location, profile.preferences.work_modes, settings.max_job_age_days)}
        for role in profile.roles[:MAX_LINKEDIN_LINKS]
    ]


async def run_source(source: JobSource, calls: list[tuple[str, str | None]],
                     filters: SearchFilters, ttl_hours: int) -> SourceRun:
    run = SourceRun(source=source.name, display_name=source.display_name)
    session = new_session()
    try:
        for query, location in calls:
            key = cache_key(source.name, query, location, filters)
            cached = cache_get(session, key)
            if cached is not None:
                run.cached_calls += 1
                run.jobs.extend(cached)
                continue
            try:
                jobs = await source.search(query, location, filters)
            except SourceNotConfigured:
                run.status = "not_configured"
                logger.warning("Source %s is not configured (missing credentials)", source.name)
                return run
            except SourceError as exc:
                run.failed_calls += 1
                logger.warning("Source %s call failed: %s", source.name, exc)
                continue
            except Exception:
                # An adapter bug must not break the whole search.
                run.failed_calls += 1
                logger.exception("Source %s raised an unexpected error", source.name)
                continue
            cache_set(session, key, jobs, ttl_hours)
            run.jobs.extend(jobs)
    finally:
        session.close()
        await source.aclose()

    if calls and run.failed_calls == len(calls):
        run.status = "failed"
    elif run.failed_calls:
        run.status = "partial"
    run.job_count = len({(j.source, j.url) for j in run.jobs})
    logger.info("Source %s: status=%s jobs=%d cached_calls=%d failed_calls=%d",
                source.name, run.status, run.job_count, run.cached_calls, run.failed_calls)
    return run


async def _collect(profile: CandidateProfile, sources: list[JobSource],
                   settings: Settings) -> tuple[list[Job], list[SourceRun]]:
    filters = filters_from_profile(profile, settings)
    runs = await asyncio.gather(
        *(run_source(s, plan_calls(profile, s), filters, settings.cache_ttl_hours) for s in sources)
    )
    merged: dict[tuple[str, str], Job] = {}
    for run in runs:
        for job in run.jobs:
            merged.setdefault((job.source, job.url), job)
    return list(merged.values()), list(runs)


def _upsert_job(session: Session, job: Job) -> JobRecord:
    rec = session.scalars(select(JobRecord).where(JobRecord.source == job.source, JobRecord.url == job.url)).first()
    fields = job.model_dump(mode="json")
    fields["posted_date"] = job.posted_date
    if rec is None:
        rec = JobRecord(fingerprint=job.fingerprint, **fields)
        session.add(rec)
    else:
        for k, v in fields.items():
            setattr(rec, k, v)
        rec.fingerprint = job.fingerprint
    return rec


async def execute_search(search_id: str, llm: LLM | None = None,
                         sources: list[JobSource] | None = None) -> None:
    """Background task: collect -> Stage A shortlist -> Stage B (Claude) -> persist.

    Never raises: failures are recorded on the Search row. If Claude is unavailable the
    shortlist is still shown, ordered by the Stage A score.
    """
    settings = get_settings()
    session = new_session()
    try:
        search = session.get(Search, search_id)
        if search is None:
            return
        search.status = "running"
        session.commit()
        profile = CandidateProfile.model_validate(search.profile.data)
        sources = sources if sources is not None else build_enabled_sources(settings)

        raw_jobs, runs = await _collect(profile, sources, settings)
        search.source_status = [r.summary() for r in runs]
        unique, n_dupes = dedupe(raw_jobs)
        stats = apply_filters(unique, filters_from_profile(profile, settings))
        jobs = stats.kept
        search.total_found = len(jobs)
        search.cleanup = {"fetched": len(raw_jobs), "duplicates": n_dupes, "stale": stats.stale,
                          "work_mode": stats.work_mode, "job_scope": stats.job_scope}

        shortlist = top_jobs(jobs, profile, settings.top_n_deep_rank)
        search.status = "ranking"
        session.commit()
        outcome = await rank_jobs(llm, profile, [j for j, _ in shortlist], settings.rank_batch_size)
        search.ranking_status, search.ranking_error = outcome.state, outcome.error_code

        for i, (job, pre) in enumerate(shortlist):
            rec = _upsert_job(session, job)
            session.flush()
            result = SearchResult(job_id=rec.id, prefilter_score=pre.total)
            ranking = outcome.rankings.get(i)
            if ranking is not None:
                result.score = ranking.score
                result.reasons = ranking.reasons_he
                result.gaps = ranking.gaps_he
                result.unsuitable = ranking.unsuitable
                result.unsuitable_reason = ranking.unsuitable_reason_he
            search.results.append(result)
        search.status = "done"
        search.finished_at = datetime.now(UTC)
        session.commit()
        logger.info("Search %s done: sources=%d found=%d shortlisted=%d ranked=%d ranking=%s",
                    search_id, len(runs), len(jobs), len(shortlist), len(outcome.rankings), outcome.state)
    except Exception:
        logger.exception("Search %s failed", search_id)
        session.rollback()
        search = session.get(Search, search_id)
        if search is not None:
            search.status = "failed"
            search.error_code = "SEARCH_FAILED"
            search.finished_at = datetime.now(UTC)
            session.commit()
    finally:
        session.close()
