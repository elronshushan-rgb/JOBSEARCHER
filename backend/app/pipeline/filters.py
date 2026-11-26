"""Post-collection filters: stale postings and the user's hard preferences.

Only filters on information the posting actually states; unknown values are kept
(a posting without a date is kept, a posting that doesn't say remote/on-site is kept).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.sources.base import Job, SearchFilters

PART_TIME_HINTS = ("part-time", "part time", "parttime", "חלקית")
FULL_TIME_HINTS = ("full-time", "full time", "fulltime", "מלאה")


@dataclass
class FilterStats:
    stale: int = 0
    work_mode: int = 0
    job_scope: int = 0
    kept: list[Job] = field(default_factory=list)


def is_stale(job: Job, max_age_days: int, now: datetime) -> bool:
    return job.posted_date is not None and job.posted_date < now - timedelta(days=max_age_days)


def violates_work_mode(job: Job, filters: SearchFilters) -> bool:
    modes = set(filters.work_modes)
    if job.is_remote is True and "remote" not in modes and "hybrid" not in modes:
        return True  # user wants on-site only
    return job.is_remote is False and modes == {"remote"}  # user wants remote only


def violates_job_scope(job: Job, filters: SearchFilters) -> bool:
    et = (job.employment_type or "").casefold()
    if not et or filters.job_scope == "any":
        return False
    if filters.job_scope == "full_time":
        return any(h in et for h in PART_TIME_HINTS) and not any(h in et for h in FULL_TIME_HINTS)
    return any(h in et for h in FULL_TIME_HINTS) and not any(h in et for h in PART_TIME_HINTS)


def apply_filters(jobs: list[Job], filters: SearchFilters, now: datetime | None = None) -> FilterStats:
    now = now or datetime.now(UTC)
    stats = FilterStats()
    for job in jobs:
        if is_stale(job, filters.max_age_days, now):
            stats.stale += 1
        elif violates_work_mode(job, filters):
            stats.work_mode += 1
        elif violates_job_scope(job, filters):
            stats.job_scope += 1
        else:
            stats.kept.append(job)
    return stats
