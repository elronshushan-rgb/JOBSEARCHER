from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.pipeline.dedup import dedupe, is_duplicate, norm_company, norm_location, norm_title
from app.pipeline.filters import apply_filters
from app.sources.base import Job, SearchFilters

NOW = datetime(2026, 11, 26, tzinfo=UTC)
DESC = ("We are looking for an experienced Backend Engineer to join our payments team. You will design "
        "and build scalable services in Python and Go, work with Kafka and PostgreSQL, and mentor others.")


def job(**kw: object) -> Job:
    base: dict[str, object] = {"title": "Senior Backend Engineer", "company": "Acme Ltd.", "location": "Tel Aviv",
                               "description": DESC, "url": "https://a.test/1", "source": "jsearch",
                               "posted_date": NOW - timedelta(days=2)}
    return Job(**(base | kw))  # type: ignore[arg-type]


@pytest.mark.parametrize(("raw", "expected"), [
    ("Acme Ltd.", "acme"), ("ACME, Inc", "acme"), ('אקמה בע"מ', "אקמה"), ("אקמה בעמ", "אקמה"), ("Wix.com", "wix com"),
])
def test_norm_company(raw: str, expected: str) -> None:
    assert norm_company(raw) == expected


def test_norm_title_and_location() -> None:
    assert norm_title("מפתח/ת Backend בכיר/ה") == "מפתח backend בכיר"
    assert norm_location("Tel Aviv-Yafo, Israel") == "tel aviv"
    assert norm_location("תל אביב") == "tel aviv"
    assert norm_location("Herzliya, Tel Aviv District, IL") == "herzliya"


def test_same_job_on_two_sites_is_duplicate() -> None:
    a = job()
    b = job(company="ACME", title="Sr Backend Engineer", location="Tel Aviv-Yafo, Israel",
            url="https://b.test/9", source="adzuna", description=DESC[:120])
    assert is_duplicate(a, b)


def test_hebrew_and_english_location_names_match() -> None:
    assert is_duplicate(job(location="תל אביב"), job(location="Tel Aviv, Israel", url="https://b.test/2"))


def test_unknown_location_is_compatible() -> None:
    assert is_duplicate(job(location=""), job(url="https://b.test/2"))


def test_different_company_or_role_or_city_is_not_duplicate() -> None:
    assert not is_duplicate(job(), job(company="Globex", url="https://b.test/2"))
    assert not is_duplicate(job(), job(title="Product Designer", description="Figma, UX research", url="https://b.test/2"))
    assert not is_duplicate(job(), job(location="Haifa", description="Different text entirely", url="https://b.test/2"))


def test_same_description_different_city_listing_is_duplicate() -> None:
    # Same company, near-identical text, title wording differs and city differs (rule B).
    b = job(title="Backend Engineer - Payments", location="Haifa", url="https://b.test/2")
    assert is_duplicate(job(), b)


def test_shared_boilerplate_does_not_merge_different_roles() -> None:
    b = job(title="Office Manager", location="Haifa", url="https://b.test/2")
    assert not is_duplicate(job(), b)


def test_merge_keeps_richest_and_records_other_sources() -> None:
    rich = job(source="jsearch", url="https://j.test/1", publisher="LinkedIn")
    poor = job(source="adzuna", url="https://z.test/1", description="short", posted_date=None, salary="₪30K")
    other = job(company="Globex", url="https://g.test/1")
    unique, merged = dedupe([poor, other, rich])
    assert merged == 1 and len(unique) == 2
    kept = next(u for u in unique if u.company == "Acme Ltd.")
    assert kept.url == "https://j.test/1" and kept.description == DESC
    assert kept.salary == "₪30K"  # filled from the duplicate
    assert [(l.source, l.url) for l in kept.also_on] == [("adzuna", "https://z.test/1")]


def test_transitive_groups_and_no_self_links() -> None:
    a, b, c = job(url="https://1"), job(url="https://2", source="x"), job(url="https://3", source="y")
    unique, merged = dedupe([a, b, c])
    assert merged == 2 and len(unique) == 1
    assert {l.url for l in unique[0].also_on} == {"https://1", "https://2", "https://3"} - {unique[0].url}


class TestFilters:
    def test_stale_jobs_removed_unknown_dates_kept(self) -> None:
        jobs = [job(url="1", posted_date=NOW - timedelta(days=45)), job(url="2", posted_date=None), job(url="3")]
        stats = apply_filters(jobs, SearchFilters(max_age_days=30), NOW)
        assert stats.stale == 1 and [j.url for j in stats.kept] == ["2", "3"]

    def test_work_mode(self) -> None:
        jobs = [job(url="r", is_remote=True), job(url="o", is_remote=False), job(url="u", is_remote=None)]
        remote_only = apply_filters(jobs, SearchFilters(work_modes=["remote"]), NOW)
        assert [j.url for j in remote_only.kept] == ["r", "u"] and remote_only.work_mode == 1
        onsite_only = apply_filters(jobs, SearchFilters(work_modes=["onsite"]), NOW)
        assert [j.url for j in onsite_only.kept] == ["o", "u"]
        assert len(apply_filters(jobs, SearchFilters(), NOW).kept) == 3

    def test_job_scope(self) -> None:
        jobs = [job(url="f", employment_type="Full-time"), job(url="p", employment_type="Part-time"),
                job(url="h", employment_type="משרה חלקית"), job(url="n", employment_type=None)]
        full = apply_filters(jobs, SearchFilters(job_scope="full_time"), NOW)
        assert [j.url for j in full.kept] == ["f", "n"] and full.job_scope == 2
        part = apply_filters(jobs, SearchFilters(job_scope="part_time"), NOW)
        assert [j.url for j in part.kept] == ["p", "h", "n"]
        assert len(apply_filters(jobs, SearchFilters(job_scope="any"), NOW).kept) == 4
