"""Schemas for Stage B (Claude) ranking output. Free text is Hebrew."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class JobRanking(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: int = Field(description="The numeric id attribute of the <job> being ranked")
    score: int = Field(ge=0, le=100, description="Fit score 0-100")
    reasons_he: list[str] = Field(min_length=1, max_length=3, description="2-3 short match reasons, in Hebrew")
    gaps_he: list[str] = Field(default_factory=list, max_length=6, description="Missing skills/requirements, in Hebrew")
    unsuitable: bool = Field(description="True if the job is clearly not a fit")
    unsuitable_reason_he: str | None = Field(default=None, description="Why it is unsuitable, in Hebrew")


class RankingBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rankings: list[JobRanking]
