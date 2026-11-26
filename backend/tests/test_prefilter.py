from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.pipeline import prefilter as pf
from app.schemas.profile import CandidateProfile, ExtractedProfile
from app.sources.base import Job
from tests.fakes import SAMPLE_PROFILE

PROFILE = CandidateProfile.from_extracted(ExtractedProfile.model_validate(SAMPLE_PROFILE))


def job(title: str, description: str = "", days_old: int = 1) -> Job:
    return Job(title=title, company="Acme", url=f"https://x.test/{abs(hash((title, description)))}",
               source="t", description=description,
               posted_date=datetime(2026, 11, 26 - days_old, tzinfo=UTC))


def test_weights_sum_to_one() -> None:
    assert pf.W_SKILLS + pf.W_TITLE + pf.W_SENIORITY == pytest.approx(1.0)


@pytest.mark.parametrize(("title", "level"), [
    ("Senior Backend Engineer", "senior"), ("Sr. Python Developer", "senior"),
    ("Team Lead, Platform", "lead"), ("Senior Engineering Manager", "lead"),
    ("Junior QA Engineer", "junior"), ("Software Engineering Intern", "junior"),
    ("מפתח/ת Backend בכיר/ה", "senior"), ("ראש/ת צוות פיתוח", "lead"), ("משרת סטודנט QA", "junior"),
    ("Backend Engineer", None),
])
def test_infer_seniority(title: str, level: str | None) -> None:
    assert pf.infer_job_seniority(title) == level


def test_seniority_fit_levels() -> None:
    assert pf.seniority_fit("senior", "senior") == 1.0
    assert pf.seniority_fit("senior", "lead") == 0.5
    assert pf.seniority_fit("senior", "junior") == 0.0
    assert pf.seniority_fit("senior", None) == pf.NEUTRAL_SENIORITY_FIT


def test_skill_overlap_whole_words_aliases_and_saturation() -> None:
    score, matched = pf.skill_overlap(["Java", "React", "Node.js", "C#", "PostgreSQL"],
                                      "We use JavaScript, reactjs, node and postgres. No C# here? Actually C#.")
    # "Java" must not match inside "JavaScript"; aliases count.
    assert matched == ("React", "Node.js", "C#", "PostgreSQL")
    assert score == pytest.approx(4 / pf.SKILL_SATURATION)
    many = ["Python", "Go", "SQL", "AWS", "Docker", "Kafka", "Redis"]
    s, _ = pf.skill_overlap(many, "python go sql aws docker kafka redis")
    assert s == 1.0  # capped
    assert pf.skill_overlap([], "anything") == (0.0, ())


def test_title_match_uses_hebrew_and_english_titles() -> None:
    assert pf.title_match("Full Stack Developer", PROFILE) == 1.0
    assert pf.title_match("מפתח/ת Backend", PROFILE) == 1.0
    assert pf.title_match("Accountant", PROFILE) < 0.5


def test_relevant_job_outranks_irrelevant_and_top_n() -> None:
    good = job("Senior Full Stack Developer", "Python, FastAPI, React, TypeScript, PostgreSQL, AWS")
    medium = job("Backend Engineer", "Java and Spring")
    bad = job("Junior Accountant", "Excel and bookkeeping")
    ranked = pf.top_jobs([bad, medium, good], PROFILE, n=2)
    assert [j.title for j, _ in ranked] == [good.title, medium.title]
    s = ranked[0][1]
    assert s.total == pytest.approx(pf.W_SKILLS * s.skill_overlap + pf.W_TITLE * s.title_match
                                    + pf.W_SENIORITY * s.seniority_fit, abs=1e-3)


def test_ties_prefer_newer_postings() -> None:
    old, new = job("Office Manager", days_old=10), job("Office Manager ", days_old=1)
    assert pf.top_jobs([old, new], PROFILE, n=1)[0][0] is new
