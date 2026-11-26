"""Stage B ranking: send the Stage A shortlist to Claude in batches.

Each batch contains the candidate profile plus RANK_BATCH_SIZE jobs, numbered 1..n inside
the batch. Batches run concurrently (bounded by MAX_CONCURRENT_BATCHES). A failed batch
does not fail the search: its jobs simply stay unranked and the UI shows a notice.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal
from xml.sax.saxutils import escape

from app.errors import AppError
from app.llm.client import LLM
from app.schemas.profile import CandidateProfile
from app.schemas.ranking import JobRanking, RankingBatch
from app.sources.base import Job

logger = logging.getLogger(__name__)

PROMPTS = Path(__file__).resolve().parent / "prompts"
MAX_CONCURRENT_BATCHES = 3
# Per-job description budget inside the ranking prompt only (stored records are not cut).
DESCRIPTION_CHARS_FOR_RANKING = 3000

RankingState = Literal["ok", "partial", "failed", "skipped"]


@dataclass
class RankingOutcome:
    rankings: dict[int, JobRanking]  # index into the input list -> ranking
    state: RankingState
    error_code: str | None = None


@lru_cache
def ranking_system_prompt() -> str:
    return (PROMPTS / "ranking_system.md").read_text(encoding="utf-8")


def profile_for_prompt(profile: CandidateProfile) -> str:
    data = profile.model_dump(mode="json", exclude={"summary_he"})
    return json.dumps(data, ensure_ascii=False, indent=1)


def build_batch_message(profile_json: str, jobs: list[Job]) -> str:
    parts = [f"<candidate_profile>\n{escape(profile_json)}\n</candidate_profile>\n"]
    for i, job in enumerate(jobs, start=1):
        posted = job.posted_date.date().isoformat() if job.posted_date else "unknown"
        parts.append(
            f'<job id="{i}">\n'
            f"title: {escape(job.title)}\ncompany: {escape(job.company)}\n"
            f"location: {escape(job.location)}\nremote: {job.is_remote}\nposted: {posted}\n"
            f"description:\n{escape(job.description[:DESCRIPTION_CHARS_FOR_RANKING])}\n</job>\n"
        )
    parts.append(f"Rank all {len(jobs)} jobs above.")
    return "\n".join(parts)


async def _rank_batch(llm: LLM, profile_json: str, jobs: list[Job]) -> dict[int, JobRanking]:
    result = await llm.parse(
        system=ranking_system_prompt(),
        user=build_batch_message(profile_json, jobs),
        output=RankingBatch,
        purpose="ranking",
    )
    out: dict[int, JobRanking] = {}
    for r in result.rankings:
        if 1 <= r.job_id <= len(jobs) and r.job_id not in out:
            if r.unsuitable and r.score >= 40:
                r = r.model_copy(update={"score": 39})  # enforce the rubric's ceiling
            out[r.job_id] = r
    if len(out) < len(jobs):
        logger.warning("Ranking batch returned %d/%d jobs", len(out), len(jobs))
    return out


async def rank_jobs(llm: LLM | None, profile: CandidateProfile, jobs: list[Job], batch_size: int) -> RankingOutcome:
    if not jobs:
        return RankingOutcome({}, "ok")
    if llm is None:
        return RankingOutcome({}, "skipped", "LLM_NOT_CONFIGURED")

    profile_json = profile_for_prompt(profile)
    batches = [list(range(i, min(i + batch_size, len(jobs)))) for i in range(0, len(jobs), max(1, batch_size))]
    sem = asyncio.Semaphore(MAX_CONCURRENT_BATCHES)

    async def run(indices: list[int]) -> dict[int, JobRanking] | AppError:
        async with sem:
            try:
                local = await _rank_batch(llm, profile_json, [jobs[i] for i in indices])
            except AppError as exc:
                logger.warning("Ranking batch failed: %s", exc.code)
                return exc
            return {indices[k - 1]: v for k, v in local.items()}

    results = await asyncio.gather(*(run(b) for b in batches))
    rankings: dict[int, JobRanking] = {}
    errors = [r for r in results if isinstance(r, AppError)]
    for r in results:
        if not isinstance(r, AppError):
            rankings.update(r)

    if not rankings:
        return RankingOutcome({}, "failed", errors[0].code if errors else "LLM_BAD_OUTPUT")
    state: RankingState = "ok" if len(rankings) == len(jobs) else "partial"
    return RankingOutcome(rankings, state, errors[0].code if errors else None)
