from __future__ import annotations

import copy
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import ClassVar
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.llm.client import get_llm, get_llm_optional
from app.pipeline import search as search_mod
from app.schemas.profile import CandidateProfile, ExtractedProfile
from app.settings import Settings
from app.sources.base import (
    Job,
    JobSource,
    QueryLanguage,
    SearchFilters,
    SourceError,
    SourceNotConfigured,
)
from app.sources.linkedin_link import linkedin_search_url
from app.sources.registry import build_enabled_sources, register_source
from tests.fakes import SAMPLE_PROFILE, FakeLLM

FIX = Path(__file__).parent / "fixtures"
# One shared, recent date so Stage A tie-breaking is deterministic and nothing is stale.
POSTED = datetime.now(UTC) - timedelta(days=2)


def _job(source: str, n: int) -> Job:
    return Job(title=f"Backend Engineer {n}", company=f"Company {n}", location="Tel Aviv",
               description="Python FastAPI", url=f"https://{source}.test/jobs/{n}", source=source,
               posted_date=POSTED)


class FakeSource(JobSource):
    name: ClassVar[str] = "fake_ok"
    display_name: ClassVar[str] = "Fake OK"
    query_languages: ClassVar[frozenset[QueryLanguage]] = frozenset({"en", "he"})

    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None, SearchFilters]] = []

    async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
        self.calls.append((query, location, filters))
        return [_job(self.name, len(self.calls))]


class FailingSource(FakeSource):
    name: ClassVar[str] = "fake_down"
    display_name: ClassVar[str] = "Fake Down"

    async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
        self.calls.append((query, location, filters))
        raise SourceError("HTTP 503")


class BuggySource(FakeSource):
    name: ClassVar[str] = "fake_buggy"
    display_name: ClassVar[str] = "Fake Buggy"

    async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
        raise KeyError("adapter bug")


class UnconfiguredSource(FakeSource):
    name: ClassVar[str] = "fake_nokey"
    display_name: ClassVar[str] = "Fake NoKey"

    async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
        raise SourceNotConfigured("missing key")


@pytest.fixture
def api() -> Iterator[TestClient]:
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_llm] = lambda: FakeLLM()
    app.dependency_overrides[get_llm_optional] = lambda: None
    with TestClient(app) as c:
        c.post("/api/resume", files={"file": ("cv.pdf", (FIX / "resume_he.pdf").read_bytes(), "application/pdf")})
        assert c.post("/api/profile/generate").status_code == 200
        yield c


def _use_sources(monkeypatch: pytest.MonkeyPatch, sources: list[JobSource]) -> None:
    monkeypatch.setattr(search_mod, "build_enabled_sources", lambda _settings: sources)


def test_search_requires_profile(client: TestClient) -> None:
    r = client.post("/api/search")
    assert r.status_code == 404
    assert r.json()["code"] == "RESUME_MISSING"


def test_search_runs_sources_and_isolates_failures(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ok, down, buggy, nokey = FakeSource(), FailingSource(), BuggySource(), UnconfiguredSource()
    _use_sources(monkeypatch, [ok, down, buggy, nokey])

    r = api.post("/api/search")
    assert r.status_code == 202
    search_id = r.json()["id"]

    body = api.get(f"/api/search/{search_id}").json()
    assert body["status"] == "done"
    statuses = {s["source"]: s["status"] for s in body["sources"]}
    assert statuses == {"fake_ok": "ok", "fake_down": "failed", "fake_buggy": "failed", "fake_nokey": "not_configured"}
    assert {j["source"] for j in body["jobs"]} == {"fake_ok"}
    assert len(body["jobs"]) == len(ok.calls) > 0
    assert api.get("/api/search/latest").json()["id"] == search_id


def test_queries_use_supported_languages_locations_and_cap(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = api.get("/api/profile").json()["profile"]
    profile["preferences"]["locations"] = ["תל אביב", "חיפה"]
    profile["preferences"]["work_modes"] = ["remote"]
    api.put("/api/profile", json=profile)

    ok = FakeSource()
    _use_sources(monkeypatch, [ok])
    api.post("/api/search")

    assert len(ok.calls) == ok.max_calls_per_search == 6
    queries = [q for q, _, _ in ok.calls]
    # Best-fit role first, English then Hebrew title, each across both locations.
    assert queries[:4] == ["Full Stack Developer", "Full Stack Developer", "מפתח/ת Full Stack", "מפתח/ת Full Stack"]
    assert {loc for _, loc, _ in ok.calls} == {"תל אביב", "חיפה"}
    assert ok.calls[0][2].work_modes == ["remote"]
    assert ok.calls[0][2].max_age_days == 30


def test_english_only_source_gets_english_titles() -> None:
    profile = CandidateProfile.from_extracted(ExtractedProfile.model_validate(SAMPLE_PROFILE))

    class EnOnly(FakeSource):
        query_languages: ClassVar[frozenset[QueryLanguage]] = frozenset({"en"})

    assert search_mod.queries_for(profile, EnOnly()) == [r.title_en for r in profile.roles]


def test_results_are_cached_between_searches(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    first = FakeSource()
    _use_sources(monkeypatch, [first])
    api.post("/api/search")
    n_calls = len(first.calls)

    second = FakeSource()
    _use_sources(monkeypatch, [second])
    body = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    assert second.calls == []  # served from cache
    assert body["sources"][0]["cached_calls"] == n_calls
    assert len(body["jobs"]) == n_calls


def test_cache_expiry(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CACHE_TTL_HOURS", "0")
    from app.settings import get_settings
    get_settings.cache_clear()
    first = FakeSource()
    _use_sources(monkeypatch, [first])
    api.post("/api/search")
    second = FakeSource()
    _use_sources(monkeypatch, [second])
    api.post("/api/search")
    assert len(second.calls) == len(first.calls)  # expired immediately, fetched again


def test_linkedin_links_are_generated_not_fetched(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _use_sources(monkeypatch, [])
    body = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    assert body["status"] == "done" and body["jobs"] == [] and body["sources"] == []
    links = body["linkedin_links"]
    assert [l["label"] for l in links] == ["Full Stack Developer", "Backend Engineer", "Team Lead"]
    assert all(l["url"].startswith("https://www.linkedin.com/jobs/search/?") for l in links)


def test_linkedin_url_params() -> None:
    q = parse_qs(urlparse(linkedin_search_url("Data Engineer", "חיפה", ["remote", "hybrid"], 30)).query)
    assert q == {"keywords": ["Data Engineer"], "location": ["Haifa"], "f_WT": ["2,3"], "f_TPR": ["r2592000"]}
    q = parse_qs(urlparse(linkedin_search_url("QA", None, ["remote", "hybrid", "onsite"])).query)
    assert q == {"keywords": ["QA"], "location": ["Israel"]}  # all modes = no filter


def test_search_failure_is_recorded_not_raised(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_settings: Settings) -> list[JobSource]:
        raise RuntimeError("registry exploded")

    monkeypatch.setattr(search_mod, "build_enabled_sources", boom)
    body = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    assert body["status"] == "failed"
    assert body["error_code"] == "SEARCH_FAILED"


def test_registry_respects_config_and_skips_unknown(caplog: pytest.LogCaptureFixture) -> None:
    @register_source("fake_registered")
    def _factory(settings: Settings, http: object, options: dict) -> JobSource:  # type: ignore[type-arg]
        src = FakeSource()
        src.http = http  # type: ignore[attr-defined]
        return src

    config = {
        "defaults": {"timeout_seconds": 9, "requests_per_minute": 30},
        "sources": {
            "fake_registered": {"enabled": True, "requests_per_minute": 5, "max_calls_per_search": 2},
            "not_implemented": {"enabled": True},
            "linkedin_link": {"enabled": True},
            "disabled_one": {"enabled": False},
        },
    }
    sources = build_enabled_sources(Settings(), copy.deepcopy(config))
    assert len(sources) == 1
    http = sources[0].http  # type: ignore[attr-defined]
    assert http.requests_per_minute == 5 and http.timeout_seconds == 9
    assert sources[0].max_calls_per_search == 2
    assert "not_implemented" in caplog.text


def test_job_fingerprint_is_normalized() -> None:
    a = _job("x", 1)
    b = a.model_copy(update={"title": "  backend engineer 1!", "url": "https://other.test/1", "source": "y"})
    assert a.fingerprint == b.fingerprint


def _ranker(user: str, schema: type) -> dict:  # type: ignore[type-arg]
    import re

    ids = [int(x) for x in re.findall(r'<job id="(\d+)">', user)]
    nums = [int(x) for x in re.findall(r"title: Backend Engineer (\d+)", user)]
    return {"rankings": [
        {"job_id": i, "score": 40 + n * 5, "reasons_he": ["ניסיון ב-Python"], "gaps_he": ["Kubernetes"],
         "unsuitable": n == 2, "unsuitable_reason_he": "דורש ותק גבוה בהרבה" if n == 2 else None}
        for i, n in zip(ids, nums, strict=True)
    ]}


def test_search_ranks_shortlist_and_orders_results(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    llm = FakeLLM(responder=_ranker)
    api.app.dependency_overrides[get_llm_optional] = lambda: llm  # type: ignore[attr-defined]
    monkeypatch.setenv("TOP_N_DEEP_RANK", "4")
    monkeypatch.setenv("RANK_BATCH_SIZE", "3")
    from app.settings import get_settings
    get_settings.cache_clear()
    _use_sources(monkeypatch, [FakeSource()])  # 6 calls -> 6 jobs

    body = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    assert body["status"] == "done" and body["ranking_status"] == "ok"
    assert body["total_found"] == 6 and len(body["jobs"]) == 4  # only the Stage A top 4 are kept
    assert len([c for c in llm.calls if c["purpose"] == "ranking"]) == 2  # batches of 3 + 1
    scores = [(j["score"], j["unsuitable"]) for j in body["jobs"]]
    # Unsuitable last; otherwise by score descending.
    assert scores[-1][1] is True
    assert [s for s, u in scores if not u] == sorted([s for s, u in scores if not u], reverse=True)
    top = body["jobs"][0]
    assert top["reasons"] == ["ניסיון ב-Python"] and top["gaps"] == ["Kubernetes"]
    assert top["prefilter_score"] is not None


def test_search_without_claude_is_unranked_but_works(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _use_sources(monkeypatch, [FakeSource()])
    body = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    assert body["status"] == "done"
    assert body["ranking_status"] == "skipped" and body["ranking_error"] == "LLM_NOT_CONFIGURED"
    assert all(j["score"] is None for j in body["jobs"])
    pre = [j["prefilter_score"] for j in body["jobs"]]
    assert pre == sorted(pre, reverse=True)


def test_marks_persist_across_searches(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _use_sources(monkeypatch, [FakeSource()])
    body = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    fp = body["jobs"][0]["fingerprint"]
    assert body["jobs"][0]["mark"] is None

    assert api.put(f"/api/jobs/{fp}/mark", json={"status": "saved"}).status_code == 200
    _use_sources(monkeypatch, [FakeSource()])
    again = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    assert next(j for j in again["jobs"] if j["fingerprint"] == fp)["mark"] == "saved"

    api.put(f"/api/jobs/{fp}/mark", json={"status": "not_relevant"})
    assert next(j for j in api.get("/api/search/latest").json()["jobs"] if j["fingerprint"] == fp)["mark"] == "not_relevant"
    api.put(f"/api/jobs/{fp}/mark", json={"status": None})
    assert next(j for j in api.get("/api/search/latest").json()["jobs"] if j["fingerprint"] == fp)["mark"] is None

    assert api.put("/api/jobs/../../etc/mark", json={"status": "saved"}).status_code in (404, 422)
    assert api.put(f"/api/jobs/{fp}/mark", json={"status": "archived"}).json()["code"] == "VALIDATION"


class DupSource(FakeSource):
    """Returns the same posting as FakeSource #1 under another site, plus one stale job."""

    name: ClassVar[str] = "fake_dup"
    display_name: ClassVar[str] = "Fake Dup"

    async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
        self.calls.append((query, location, filters))
        same = _job("fake_ok", 1).model_copy(update={"source": self.name, "url": "https://dup.test/1",
                                                     "description": "short", "publisher": "AllJobs"})
        stale = _job(self.name, 99).model_copy(update={"posted_date": datetime.now(UTC) - timedelta(days=90)})
        return [same, stale]


def test_duplicates_merged_and_stale_removed(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ok, dup = FakeSource(), DupSource()
    _use_sources(monkeypatch, [ok, dup])
    body = api.get(f"/api/search/{api.post('/api/search').json()['id']}").json()
    assert body["cleanup"]["duplicates"] == 1
    assert body["cleanup"]["stale"] == 1
    assert body["cleanup"]["fetched"] == len(ok.calls) + 2  # dup source deduped by url across its calls
    merged = next(j for j in body["jobs"] if j["title"] == "Backend Engineer 1")
    assert merged["source"] == "fake_ok"  # richer description kept
    assert merged["also_on"] == [{"source": "fake_dup", "url": "https://dup.test/1", "publisher": "AllJobs"}]
    assert all("99" not in j["title"] for j in body["jobs"])
