"""Common job-source interface and the unified Job format.

To add a source: create app/sources/<name>.py with a JobSource subclass decorated with
@register_source, then add `<name>: {enabled: true}` to config/sources.yaml.
"""

from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from app.schemas.profile import ALL_WORK_MODES, JobScope, WorkMode

QueryLanguage = Literal["he", "en"]


class JobLink(BaseModel):
    """Another place the same posting was found (filled in by deduplication)."""

    source: str
    url: str
    publisher: str | None = None


class Job(BaseModel):
    """Unified job posting. Title/company/description stay in their original language."""

    title: str
    company: str
    location: str = ""
    description: str = ""
    url: str
    source: str
    posted_date: datetime | None = None
    salary: str | None = None
    is_remote: bool | None = None
    employment_type: str | None = None
    external_id: str | None = None
    # Original publishing site when the source is an aggregator (e.g. "LinkedIn").
    publisher: str | None = None
    also_on: list[JobLink] = Field(default_factory=list)

    @property
    def fingerprint(self) -> str:
        """Stable identity for the *same posting*, used for marks (saved/not relevant).

        Cross-site duplicate detection is fuzzier and lives in the dedup pipeline.
        """
        def norm(s: str) -> str:
            return re.sub(r"\W+", " ", s.casefold()).strip()

        key = "|".join((norm(self.company), norm(self.title), norm(self.location)))
        return hashlib.sha256(key.encode()).hexdigest()[:32]


class SearchFilters(BaseModel):
    work_modes: list[WorkMode] = Field(default_factory=lambda: list(ALL_WORK_MODES))
    job_scope: JobScope = "any"
    max_age_days: int = 30


class SourceError(Exception):
    """Raised by adapters for any failure; the pipeline isolates it per source."""


class SourceNotConfigured(SourceError):
    """Raised when required credentials are missing."""


class JobSource(ABC):
    name: ClassVar[str]
    display_name: ClassVar[str]  # brand name, shown as-is in the UI
    # Which role-title languages this source should be queried with.
    query_languages: ClassVar[frozenset[QueryLanguage]] = frozenset({"en"})
    # Upper bound on (query x location) calls per search; sources.yaml can override.
    max_calls_per_search: int = 6

    @abstractmethod
    async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
        """Return jobs for one query. Must raise SourceError (not other exceptions) on failure."""

    async def aclose(self) -> None:
        """Release resources (HTTP clients)."""
