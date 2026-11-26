"""Candidate profile schemas.

`ExtractedProfile` is what Claude must return (strict: 3–5 roles). `CandidateProfile` is
what the user edits and saves (looser: 1–8 roles) plus search preferences.
Claude-generated prose (summary, soft skills, domains, languages) is Hebrew; technical
skills use canonical English names (e.g. "React") because job postings use them.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Seniority = Literal["junior", "mid", "senior", "lead"]
WorkMode = Literal["remote", "hybrid", "onsite"]
JobScope = Literal["full_time", "part_time", "any"]
ALL_WORK_MODES: tuple[WorkMode, ...] = ("remote", "hybrid", "onsite")

MAX_LIST_ITEMS = 60
MAX_ITEM_CHARS = 120


def _clean_list(values: list[str]) -> list[str]:
    """Strip, drop empties, de-duplicate case-insensitively (keeping first spelling)."""
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        s = " ".join(v.split())[:MAX_ITEM_CHARS]
        key = s.casefold()
        if s and key not in seen:
            seen.add(key)
            out.append(s)
    return out[:MAX_LIST_ITEMS]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RoleTitle(_Model):
    title_he: str = Field(min_length=1, max_length=MAX_ITEM_CHARS, description="Job title as posted on Israeli Hebrew job boards")
    title_en: str = Field(min_length=1, max_length=MAX_ITEM_CHARS, description="Job title as posted on English job boards")


class Education(_Model):
    degree: str = Field(max_length=200, description="Degree/program, in Hebrew")
    institution: str | None = Field(default=None, max_length=200)
    year: str | None = Field(default=None, max_length=20)


class LanguageSkill(_Model):
    language: str = Field(max_length=40, description="Language name, in Hebrew")
    level: str | None = Field(default=None, max_length=40, description="Proficiency, in Hebrew")


class _ProfileBase(_Model):
    summary_he: str = Field(max_length=1500, description="2–3 sentence professional summary in Hebrew")
    seniority: Seniority
    years_experience: float | None = Field(default=None, ge=0, le=60)
    technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[LanguageSkill] = Field(default_factory=list)
    preferred_location: str | None = Field(default=None, max_length=MAX_ITEM_CHARS)

    @field_validator("technical_skills", "soft_skills", "domains", "certifications")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return _clean_list(v)


class ExtractedProfile(_ProfileBase):
    """Schema Claude must fill from the resume."""

    roles: list[RoleTitle] = Field(min_length=3, max_length=5)


class SearchPreferences(_Model):
    locations: list[str] = Field(default_factory=list)
    work_modes: list[WorkMode] = Field(default_factory=lambda: list(ALL_WORK_MODES), min_length=1)
    job_scope: JobScope = "full_time"

    @field_validator("locations")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return _clean_list(v)[:10]

    @field_validator("work_modes")
    @classmethod
    def _unique_modes(cls, v: list[WorkMode]) -> list[WorkMode]:
        return list(dict.fromkeys(v))


class CandidateProfile(_ProfileBase):
    """Profile as stored and edited by the user."""

    roles: list[RoleTitle] = Field(min_length=1, max_length=8)
    preferences: SearchPreferences = Field(default_factory=SearchPreferences)

    @classmethod
    def from_extracted(cls, extracted: ExtractedProfile) -> CandidateProfile:
        prefs = SearchPreferences(
            locations=[extracted.preferred_location] if extracted.preferred_location else []
        )
        return cls(**extracted.model_dump(), preferences=prefs)
