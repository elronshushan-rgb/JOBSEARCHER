"""JSearch adapter tests. Network is mocked with respx; the fixture is the example
response from JSearch's official OpenAPI spec (trimmed)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.settings import Settings
from app.sources.base import SearchFilters, SourceError, SourceNotConfigured
from app.sources.http import SourceHttpConfig
from app.sources.jsearch import (
    DIRECT_BASE,
    RAPIDAPI_BASE,
    JSearchSource,
    build_query,
    date_posted_for,
    to_job,
)
from app.sources.registry import build_enabled_sources, load_config

FIX = json.loads((Path(__file__).parent / "fixtures" / "jsearch_search_v2.json").read_text(encoding="utf-8"))
OPTIONS: dict[str, Any] = {"country": "il", "num_pages": 1, "default_location": "Israel"}


def _source(**settings: str) -> JSearchSource:
    return JSearchSource(Settings(**settings), SourceHttpConfig(max_retries=0, requests_per_minute=600), OPTIONS)


@respx.mock
async def test_direct_route_auth_params_and_mapping() -> None:
    route = respx.get(f"{DIRECT_BASE}/search-v2").mock(return_value=httpx.Response(200, json=FIX))
    src = _source(jsearch_api_key="direct-key", rapidapi_key="rapid-key")
    jobs = await src.search("Backend Engineer", "תל אביב",
                            SearchFilters(work_modes=["remote"], job_scope="full_time", max_age_days=30))

    req = route.calls[0].request
    assert req.headers["x-api-key"] == "direct-key"
    assert "X-RapidAPI-Key" not in req.headers
    assert req.headers["User-Agent"].startswith("JobMatcher/")
    params = dict(req.url.params)
    assert params == {"query": "Backend Engineer in Tel Aviv", "country": "il", "num_pages": "1",
                      "date_posted": "month", "work_from_home": "true", "employment_types": "FULLTIME"}

    assert len(jobs) == len(FIX["data"]["jobs"])
    first, raw = jobs[0], FIX["data"]["jobs"][0]
    assert first.title == raw["job_title"]
    assert first.company == raw["employer_name"]
    assert first.url == raw["job_apply_link"]
    assert first.source == "jsearch"
    assert first.external_id == raw["job_id"]
    assert first.publisher == raw["job_publisher"]
    assert first.posted_date == datetime(2025, 3, 29, tzinfo=UTC)
    await src.aclose()


@respx.mock
async def test_rapidapi_route_headers() -> None:
    route = respx.get(f"{RAPIDAPI_BASE}/search-v2").mock(return_value=httpx.Response(200, json=FIX))
    await _source(rapidapi_key="rapid-key").search("QA", None, SearchFilters())
    h = route.calls[0].request.headers
    assert h["X-RapidAPI-Key"] == "rapid-key" and h["X-RapidAPI-Host"] == "jsearch.p.rapidapi.com"
    params = dict(route.calls[0].request.url.params)
    assert params["query"] == "QA in Israel"
    assert "work_from_home" not in params and "employment_types" not in params


async def test_missing_key_is_not_configured() -> None:
    with pytest.raises(SourceNotConfigured):
        await _source().search("QA", None, SearchFilters())


@respx.mock
async def test_error_status_and_http_errors_raise_source_error() -> None:
    respx.get(f"{DIRECT_BASE}/search-v2").mock(return_value=httpx.Response(200, json={"status": "ERROR", "error": {}}))
    with pytest.raises(SourceError, match="ERROR"):
        await _source(jsearch_api_key="k").search("QA", None, SearchFilters())

    respx.get(f"{DIRECT_BASE}/search-v2").mock(return_value=httpx.Response(403, json={"message": "bad key"}))
    with pytest.raises(SourceError, match="403"):
        await _source(jsearch_api_key="k").search("QA", None, SearchFilters())


@respx.mock
async def test_malformed_items_are_skipped() -> None:
    body = {"status": "OK", "data": {"jobs": [{"job_title": "No URL"}, "junk", FIX["data"]["jobs"][0]]}}
    respx.get(f"{DIRECT_BASE}/search-v2").mock(return_value=httpx.Response(200, json=body))
    jobs = await _source(jsearch_api_key="k").search("QA", None, SearchFilters())
    assert len(jobs) == 1


def test_query_phrasing() -> None:
    assert build_query("Data Engineer", "חיפה", "Israel") == "Data Engineer in Haifa"
    assert build_query("Data Engineer", "Unknown Town", "Israel") == "Data Engineer in Unknown Town"
    assert build_query("Data Engineer", None, "Israel") == "Data Engineer in Israel"
    assert build_query("מהנדס/ת נתונים", "חיפה", "Israel") == "מהנדס/ת נתונים חיפה"
    assert build_query("מהנדס/ת נתונים", None, "Israel") == "מהנדס/ת נתונים"


@pytest.mark.parametrize(("days", "value"), [(1, "today"), (3, "3days"), (7, "week"), (30, "month"), (90, "all")])
def test_date_posted_window(days: int, value: str) -> None:
    assert date_posted_for(days) == value


def test_salary_and_location_fallbacks() -> None:
    base = {"job_title": "X", "job_apply_link": "https://x.test", "employer_name": "Y"}
    job = to_job(base | {"job_min_salary": 25000, "job_max_salary": 32000, "job_salary_period": "MONTH",
                         "job_city": "Tel Aviv", "job_country": "IL", "job_posted_at_timestamp": 1764000000})
    assert job is not None
    assert job.salary == "25,000–32,000 / month"
    assert job.location == "Tel Aviv, IL"
    assert job.posted_date == datetime.fromtimestamp(1764000000, tz=UTC)
    assert to_job(base | {"job_salary_string": "₪30K–₪35K a month"}).salary == "₪30K–₪35K a month"  # type: ignore[union-attr]
    assert to_job(base | {"job_apply_link": None, "job_google_link": "https://g.test/j"}).url == "https://g.test/j"  # type: ignore[union-attr]


def test_enabled_in_default_config_with_options() -> None:
    sources = build_enabled_sources(Settings(rapidapi_key="k"), load_config(Settings().sources_config_path))
    js = next(s for s in sources if s.name == "jsearch")
    assert isinstance(js, JSearchSource)
    assert js.country == "il" and js.max_calls_per_search == 4
