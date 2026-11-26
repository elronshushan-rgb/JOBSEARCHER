"""ORM models (see PLAN.md §4). More tables are added in later phases."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    stored_filename: Mapped[str] = mapped_column(String(64))
    file_kind: Mapped[str] = mapped_column(String(8))
    language: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    profile: Mapped[Profile | None] = relationship(
        back_populates="resume", cascade="all, delete-orphan", uselist=False
    )


class Profile(Base):
    """Candidate profile (CandidateProfile JSON). One per resume."""

    __tablename__ = "profiles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    resume_id: Mapped[str] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"), unique=True
    )
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    resume: Mapped[Resume] = relationship(back_populates="profile")
    searches: Mapped[list[Search]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class Search(Base):
    """One search run. `params` snapshots the queries/filters used."""

    __tablename__ = "searches"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|running|done|failed
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_status: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    linkedin_links: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    error_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Stage B outcome: ok | partial | failed | skipped (Claude not configured)
    ranking_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ranking_error: Mapped[str | None] = mapped_column(String(32), nullable=True)
    total_found: Mapped[int] = mapped_column(Integer, default=0)
    # Counts from cleanup: {"duplicates": n, "stale": n, "work_mode": n, "job_scope": n}
    cleanup: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    profile: Mapped[Profile] = relationship(back_populates="searches")
    results: Mapped[list[SearchResult]] = relationship(
        back_populates="search", cascade="all, delete-orphan"
    )


class JobRecord(Base):
    """A job posting in the unified format (see app.sources.base.Job)."""

    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("source", "url", name="uq_jobs_source_url"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    fingerprint: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str] = mapped_column(String(300))
    location: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(2000))
    source: Mapped[str] = mapped_column(String(40))
    posted_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    salary: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_remote: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    employment_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(120), nullable=True)
    also_on: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class SearchResult(Base):
    """A job within a search, with ranking data (filled in by the ranking stage)."""

    __tablename__ = "search_results"
    __table_args__ = (UniqueConstraint("search_id", "job_id", name="uq_result_search_job"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    search_id: Mapped[str] = mapped_column(ForeignKey("searches.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    prefilter_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    gaps: Mapped[list[str]] = mapped_column(JSON, default=list)
    unsuitable: Mapped[bool] = mapped_column(Boolean, default=False)
    unsuitable_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    search: Mapped[Search] = relationship(back_populates="results")
    job: Mapped[JobRecord] = relationship()


class SourceCacheEntry(Base):
    __tablename__ = "source_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class JobMark(Base):
    """User's mark on a posting, keyed by fingerprint so it survives re-searches."""

    __tablename__ = "job_marks"

    fingerprint: Mapped[str] = mapped_column(String(32), primary_key=True)
    status: Mapped[str] = mapped_column(String(16))  # saved | not_relevant
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
