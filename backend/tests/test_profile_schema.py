from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from app.schemas.profile import CandidateProfile, ExtractedProfile, SearchPreferences
from tests.fakes import SAMPLE_PROFILE


def _sample() -> dict:  # type: ignore[type-arg]
    return copy.deepcopy(SAMPLE_PROFILE)


def test_valid_extracted_profile() -> None:
    p = ExtractedProfile.model_validate(_sample())
    assert p.seniority == "senior"
    assert len(p.roles) == 3


@pytest.mark.parametrize("n_roles", [0, 2, 6])
def test_extracted_profile_requires_3_to_5_roles(n_roles: int) -> None:
    data = _sample()
    data["roles"] = [{"title_he": f"תפקיד {i}", "title_en": f"Role {i}"} for i in range(n_roles)]
    with pytest.raises(ValidationError):
        ExtractedProfile.model_validate(data)


def test_user_profile_allows_fewer_roles_but_not_zero() -> None:
    data = _sample()
    data["roles"] = data["roles"][:1]
    assert len(CandidateProfile.model_validate(data).roles) == 1
    data["roles"] = []
    with pytest.raises(ValidationError):
        CandidateProfile.model_validate(data)


@pytest.mark.parametrize("bad", [{"seniority": "principal"}, {"years_experience": -1}, {"years_experience": 99},
                                 {"unexpected_field": 1}, {"roles": [{"title_he": "", "title_en": "X"}] * 3}])
def test_invalid_values_rejected(bad: dict) -> None:  # type: ignore[type-arg]
    data = _sample() | bad
    with pytest.raises(ValidationError):
        ExtractedProfile.model_validate(data)


def test_skill_lists_are_cleaned_and_deduped() -> None:
    data = _sample()
    data["technical_skills"] = ["React", " react ", "", "  Node.js  ", "REACT", "Type  Script"]
    p = ExtractedProfile.model_validate(data)
    assert p.technical_skills == ["React", "Node.js", "Type Script"]


def test_preferences_defaults_and_validation() -> None:
    prefs = SearchPreferences()
    assert prefs.work_modes == ["remote", "hybrid", "onsite"]
    assert prefs.job_scope == "full_time"
    assert SearchPreferences(work_modes=["remote", "remote"]).work_modes == ["remote"]
    with pytest.raises(ValidationError):
        SearchPreferences(work_modes=[])
    with pytest.raises(ValidationError):
        SearchPreferences.model_validate({"work_modes": ["office"]})


def test_from_extracted_seeds_location_preference() -> None:
    p = CandidateProfile.from_extracted(ExtractedProfile.model_validate(_sample()))
    assert p.preferences.locations == ["תל אביב"]
    data = _sample() | {"preferred_location": None}
    assert CandidateProfile.from_extracted(ExtractedProfile.model_validate(data)).preferences.locations == []
