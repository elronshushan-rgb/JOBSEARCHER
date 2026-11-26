"""Stage A ranking: a fast, free, local score used to pick which jobs go to Claude.

    prefilter_score = W_SKILLS * skill_overlap + W_TITLE * title_match + W_SENIORITY * seniority_fit

All components are in [0, 1], so the score is in [0, 1]. Tune the constants below.

- skill_overlap: how many of the candidate's technical skills appear in the job title or
  description (case-insensitive, whole-word, with aliases such as JS <-> JavaScript),
  divided by SKILL_SATURATION and capped at 1. Saturating avoids punishing candidates
  with long skill lists: matching 5 skills is already a strong signal.
- title_match: best fuzzy similarity (rapidfuzz token_set_ratio / 100) between the job
  title and any of the candidate's role titles (Hebrew or English).
- seniority_fit: 1.0 same level, 0.5 one level apart, 0.0 two or more apart. The job's
  level is inferred from title keywords; when no keyword is found the job is assumed to
  be "mid" and gets NEUTRAL_SENIORITY_FIT.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from rapidfuzz import fuzz

from app.schemas.profile import CandidateProfile, Seniority
from app.sources.base import Job

W_SKILLS = 0.45
W_TITLE = 0.35
W_SENIORITY = 0.20
SKILL_SATURATION = 5
NEUTRAL_SENIORITY_FIT = 0.7
TEXT_CHARS_SCANNED = 8000  # skill search looks at title + first N chars of the description

LEVELS: tuple[Seniority, ...] = ("junior", "mid", "senior", "lead")

# Title keywords -> level. Checked in this order, so "senior team lead" is "lead".
SENIORITY_KEYWORDS: list[tuple[Seniority, tuple[str, ...]]] = [
    ("lead", ("lead", "head of", "manager", "director", "principal", "architect", "vp ",
              "ראש צוות", "ראש/ת צוות", "ראש תחום", "מנהל", "מנהלת", "מנהל/ת", "ארכיטקט")),
    ("senior", ("senior", "sr.", "sr ", "staff", "בכיר", "בכירה", "בכיר/ה")),
    ("junior", ("junior", "jr.", "jr ", "entry level", "entry-level", "graduate", "intern",
                "student", "ג'וניור", "גוניור", "מתחיל", "מתחילה", "סטודנט", "ללא ניסיון")),
]

# Canonical skill -> extra spellings found in postings.
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "javascript": ("js", "ecmascript"),
    "typescript": ("ts",),
    "react": ("react.js", "reactjs"),
    "node.js": ("node", "nodejs"),
    "postgresql": ("postgres",),
    "kubernetes": ("k8s",),
    "c#": ("csharp", ".net"),
    "golang": ("go",),
    "amazon web services": ("aws",),
    "aws": ("amazon web services",),
    "google cloud": ("gcp",),
    "gcp": ("google cloud",),
    "machine learning": ("ml",),
}


@dataclass(frozen=True)
class PrefilterScore:
    total: float
    skill_overlap: float
    title_match: float
    seniority_fit: float
    matched_skills: tuple[str, ...]


def infer_job_seniority(title: str) -> Seniority | None:
    t = f" {title.casefold()} "
    for level, words in SENIORITY_KEYWORDS:
        if any(w in t for w in words):
            return level
    return None


def seniority_fit(candidate: Seniority, job: Seniority | None) -> float:
    if job is None:
        return NEUTRAL_SENIORITY_FIT
    gap = abs(LEVELS.index(candidate) - LEVELS.index(job))
    return {0: 1.0, 1: 0.5}.get(gap, 0.0)


@lru_cache(maxsize=2048)
def _skill_pattern(skill: str) -> re.Pattern[str]:
    names = {skill.casefold(), *SKILL_ALIASES.get(skill.casefold(), ())}
    # Whole-word match that also works for tokens like "c#", ".net", "node.js".
    alts = "|".join(sorted((re.escape(n) for n in names), key=len, reverse=True))
    return re.compile(rf"(?<![\w#+.])(?:{alts})(?![\w#+])", re.IGNORECASE)


def skill_overlap(skills: list[str], text: str) -> tuple[float, tuple[str, ...]]:
    if not skills:
        return 0.0, ()
    matched = tuple(s for s in skills if _skill_pattern(s).search(text))
    return min(1.0, len(matched) / SKILL_SATURATION), matched


def title_match(job_title: str, profile: CandidateProfile) -> float:
    titles = [t for r in profile.roles for t in (r.title_en, r.title_he) if t]
    if not titles:
        return 0.0
    return max(fuzz.token_set_ratio(job_title.casefold(), t.casefold()) for t in titles) / 100.0


def score_job(job: Job, profile: CandidateProfile) -> PrefilterScore:
    text = f"{job.title}\n{job.description[:TEXT_CHARS_SCANNED]}"
    skills, matched = skill_overlap(profile.technical_skills, text)
    title = title_match(job.title, profile)
    seniority = seniority_fit(profile.seniority, infer_job_seniority(job.title))
    total = W_SKILLS * skills + W_TITLE * title + W_SENIORITY * seniority
    return PrefilterScore(round(total, 4), skills, title, seniority, matched)


def top_jobs(jobs: list[Job], profile: CandidateProfile, n: int) -> list[tuple[Job, PrefilterScore]]:
    """Score all jobs and keep the best `n` (stable for ties: newer postings first)."""
    scored = [(j, score_job(j, profile)) for j in jobs]
    scored.sort(key=lambda js: (-js[1].total, -(js[0].posted_date.timestamp() if js[0].posted_date else 0)))
    return scored[:n]
