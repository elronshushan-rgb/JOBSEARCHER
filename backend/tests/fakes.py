"""Test doubles for the LLM layer. No network calls."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

SAMPLE_PROFILE: dict[str, Any] = {
    "summary_he": "מפתחת Full Stack בכירה עם ניסיון של 7 שנים בפיתוח מערכות ווב בפינטק ובבריאות דיגיטלית.",
    "roles": [
        {"title_he": "מפתח/ת Full Stack", "title_en": "Full Stack Developer"},
        {"title_he": "מפתח/ת Backend", "title_en": "Backend Engineer"},
        {"title_he": "ראש/ת צוות פיתוח", "title_en": "Team Lead"},
    ],
    "seniority": "senior",
    "years_experience": 7,
    "technical_skills": ["Python", "FastAPI", "React", "TypeScript", "PostgreSQL", "Docker", "AWS"],
    "soft_skills": ["הובלת צוות", "עבודה מול לקוחות"],
    "domains": ["פינטק", "בריאות דיגיטלית"],
    "education": [{"degree": "תואר ראשון במדעי המחשב", "institution": "אוניברסיטת חיפה", "year": None}],
    "certifications": [],
    "languages": [{"language": "עברית", "level": "שפת אם"}, {"language": "אנגלית", "level": "רמה גבוהה"}],
    "preferred_location": "תל אביב",
}


class FakeLLM:
    """Records calls and returns a canned response validated against the requested schema."""

    def __init__(
        self,
        response: dict[str, Any] | None = None,
        error: Exception | None = None,
        responder: Callable[[str, type[BaseModel]], dict[str, Any]] | None = None,
    ) -> None:
        self.response = response if response is not None else SAMPLE_PROFILE
        self.error = error
        self.responder = responder  # computes a response from (user message, schema)
        self.calls: list[dict[str, Any]] = []

    async def parse(self, *, system: str, user: str, output: type[T], purpose: str) -> T:
        self.calls.append({"system": system, "user": user, "output": output, "purpose": purpose})
        if self.error:
            raise self.error
        if self.responder is not None:
            return output.model_validate(self.responder(user, output))
        return output.model_validate(self.response)
