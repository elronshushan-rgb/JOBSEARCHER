"""JSearch adapter (OpenWeb Ninja; Google for Jobs aggregation).

Verified against the official OpenAPI spec and terms on 2026-11-26 — see
docs/sources/jsearch.md. Key facts:
- GET /search-v2 with `query` (should include the location), `country` (ISO 3166-1
  alpha-2, required for non-US jobs), optional `language`, `date_posted`
  (all|today|3days|week|month), `work_from_home`, `employment_types`
  (FULLTIME,PARTTIME,CONTRACTOR,INTERN), `num_pages` (each page = 1 request credit).
- Two equivalent routes: direct (https://api.openwebninja.com/jsearch, header x-api-key)
  or RapidAPI (https://jsearch.p.rapidapi.com, X-RapidAPI-Key + X-RapidAPI-Host).
- Terms allow using and storing API Data inside your own product.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, ClassVar

from app.settings import Settings
from app.sources.base import (
    Job,
    JobSource,
    QueryLanguage,
    SearchFilters,
    SourceError,
    SourceNotConfigured,
)
from app.sources.http import SourceHttpClient, SourceHttpConfig
from app.sources.locations import to_english
from app.sources.registry import register_source

logger = logging.getLogger(__name__)

DIRECT_BASE = "https://api.openwebninja.com/jsearch"
RAPIDAPI_HOST = "jsearch.p.rapidapi.com"
RAPIDAPI_BASE = f"https://{RAPIDAPI_HOST}"
SEARCH_PATH = "/search-v2"
MAX_DESCRIPTION_CHARS = 20_000

EMPLOYMENT_TYPES = {"full_time": "FULLTIME", "part_time": "PARTTIME"}


def date_posted_for(max_age_days: int) -> str:
    """Smallest JSearch window that still covers `max_age_days`."""
    for limit, value in ((1, "today"), (3, "3days"), (7, "week"), (31, "month")):
        if max_age_days <= limit:
            return value
    return "all"


def _is_hebrew(text: str) -> bool:
    return any("א" <= ch <= "ת" for ch in text)


def build_query(title: str, location: str | None, default_location: str) -> str:
    """JSearch recommends putting the location inside the query text."""
    if _is_hebrew(title):
        return f"{title} {location or ''}".strip()
    return f"{title} in {to_english(location) if location else default_location}"


def _parse_date(item: dict[str, Any]) -> datetime | None:
    raw = item.get("job_posted_at_datetime_utc")
    if isinstance(raw, str) and raw:
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            pass
    ts = item.get("job_posted_at_timestamp")
    if isinstance(ts, int | float) and ts > 0:
        return datetime.fromtimestamp(ts, tz=UTC)
    return None


def _salary(item: dict[str, Any]) -> str | None:
    if isinstance(item.get("job_salary_string"), str) and item["job_salary_string"].strip():
        return str(item["job_salary_string"]).strip()
    lo, hi, period = item.get("job_min_salary"), item.get("job_max_salary"), item.get("job_salary_period")
    if lo is None and hi is None:
        return None
    rng = f"{lo:,.0f}–{hi:,.0f}" if lo is not None and hi is not None else f"{(lo if lo is not None else hi):,.0f}"
    return f"{rng} / {str(period).lower()}" if period else rng


def _location(item: dict[str, Any]) -> str:
    if item.get("job_location"):
        return str(item["job_location"])
    parts = [item.get("job_city"), item.get("job_state"), item.get("job_country")]
    return ", ".join(str(p) for p in parts if p)


def to_job(item: dict[str, Any]) -> Job | None:
    title, company = item.get("job_title"), item.get("employer_name")
    url = item.get("job_apply_link") or item.get("job_google_link")
    if not (isinstance(title, str) and title.strip() and isinstance(url, str) and url.startswith("http")):
        return None
    return Job(
        title=title.strip(),
        company=(company or "").strip() if isinstance(company, str) else "",
        location=_location(item),
        description=(item.get("job_description") or "")[:MAX_DESCRIPTION_CHARS],
        url=url,
        source="jsearch",
        posted_date=_parse_date(item),
        salary=_salary(item),
        is_remote=item.get("job_is_remote") if isinstance(item.get("job_is_remote"), bool) else None,
        employment_type=item.get("job_employment_type") or None,
        external_id=item.get("job_id") or None,
        publisher=item.get("job_publisher") or None,
    )


class JSearchSource(JobSource):
    name: ClassVar[str] = "jsearch"
    display_name: ClassVar[str] = "JSearch"
    query_languages: ClassVar[frozenset[QueryLanguage]] = frozenset({"en", "he"})

    def __init__(self, settings: Settings, http_config: SourceHttpConfig, options: dict[str, Any]) -> None:
        self.country = str(options.get("country", "il"))
        self.language = str(options.get("language", "") or "")
        self.num_pages = max(1, min(20, int(options.get("num_pages", 1))))
        self.default_location = str(options.get("default_location", "Israel"))
        if settings.jsearch_api_key:
            self.base_url, self.auth_headers = DIRECT_BASE, {"x-api-key": settings.jsearch_api_key}
        elif settings.rapidapi_key:
            self.base_url = RAPIDAPI_BASE
            self.auth_headers = {"X-RapidAPI-Key": settings.rapidapi_key, "X-RapidAPI-Host": RAPIDAPI_HOST}
        else:
            self.base_url, self.auth_headers = "", {}
        self.http = SourceHttpClient(self.name, settings.user_agent, http_config)

    def build_params(self, query: str, location: str | None, filters: SearchFilters) -> dict[str, str]:
        params = {
            "query": build_query(query, location, self.default_location),
            "country": self.country,
            "num_pages": str(self.num_pages),
            "date_posted": date_posted_for(filters.max_age_days),
        }
        if self.language:
            params["language"] = self.language
        if filters.work_modes == ["remote"]:
            params["work_from_home"] = "true"
        if filters.job_scope in EMPLOYMENT_TYPES:
            params["employment_types"] = EMPLOYMENT_TYPES[filters.job_scope]
        return params

    async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
        if not self.auth_headers:
            raise SourceNotConfigured("JSEARCH_API_KEY or RAPIDAPI_KEY is not set")
        data = await self.http.get_json(
            self.base_url + SEARCH_PATH, params=self.build_params(query, location, filters), headers=self.auth_headers
        )
        if not isinstance(data, dict) or data.get("status") != "OK":
            status = data.get("status") if isinstance(data, dict) else type(data).__name__
            raise SourceError(f"jsearch: unexpected response status {status!r}")
        items = (data.get("data") or {}).get("jobs") or []
        jobs = [j for j in (to_job(i) for i in items if isinstance(i, dict)) if j is not None]
        if len(jobs) < len(items):
            logger.info("jsearch: skipped %d malformed items", len(items) - len(jobs))
        return jobs

    async def aclose(self) -> None:
        await self.http.aclose()


@register_source("jsearch")
def _factory(settings: Settings, http_config: SourceHttpConfig, options: dict[str, Any]) -> JobSource:
    return JSearchSource(settings, http_config, options)
