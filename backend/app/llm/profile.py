"""Generate a structured candidate profile from resume text with Claude."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.llm.client import LLM
from app.schemas.profile import ExtractedProfile

PROMPTS = Path(__file__).resolve().parent / "prompts"


@lru_cache
def profile_system_prompt() -> str:
    return (PROMPTS / "profile_system.md").read_text(encoding="utf-8")


def build_user_message(resume_text: str) -> str:
    # Escape a literal closing tag so resume content cannot break out of the data block.
    safe = resume_text.replace("</resume>", "</ resume>")
    return f"<resume>\n{safe}\n</resume>\n\nBuild the candidate profile from this resume."


async def generate_profile(llm: LLM, resume_text: str) -> ExtractedProfile:
    return await llm.parse(
        system=profile_system_prompt(),
        user=build_user_message(resume_text),
        output=ExtractedProfile,
        purpose="profile",
    )
