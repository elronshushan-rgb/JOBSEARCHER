"""Cross-source deduplication: the same posting published on several sites.

Two jobs are duplicates when
  (A) same company (fuzzy >= COMPANY_MIN) AND similar title (token_set >= TITLE_MIN)
      AND compatible locations (equal, one contains the other, or one is unknown); or
  (B) same company AND very similar descriptions (>= DESCRIPTION_MIN on the first
      DESCRIPTION_CHARS chars) AND loosely similar titles (>= TITLE_LOOSE_MIN).
      The title guard stops one company's different roles that share boilerplate text
      from being merged.

Of each group we keep the richest record (longest description, then has a date, then has a
salary), fill its missing fields from the others, and list the others under `also_on`.
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from app.sources.base import Job, JobLink
from app.sources.locations import to_english

COMPANY_MIN = 90
TITLE_MIN = 85
TITLE_LOOSE_MIN = 60
DESCRIPTION_MIN = 80
DESCRIPTION_CHARS = 1000

_COMPANY_SUFFIXES = re.compile(
    r"\b(ltd|limited|inc|incorporated|llc|corp|corporation|co|gmbh|plc|bv|sa|בע\"?מ|בעמ)\b\.?", re.IGNORECASE
)
_GENDER_SUFFIX = re.compile(r"/(ת|ית|ה|יות|ות)\b")
_PUNCT = re.compile(r"[^\w\s]")
_LOCATION_NOISE = re.compile(r"\b(israel|ישראל|il|district|מחוז)\b", re.IGNORECASE)


def norm_company(name: str) -> str:
    s = _COMPANY_SUFFIXES.sub(" ", name.casefold())
    return " ".join(_PUNCT.sub(" ", s).split())


def norm_title(title: str) -> str:
    s = _GENDER_SUFFIX.sub("", title.casefold())  # "מפתח/ת" -> "מפתח"
    return " ".join(_PUNCT.sub(" ", s).split())


def norm_location(location: str) -> str:
    first = location.split(",")[0].strip()
    s = to_english(first).casefold().replace("-yafo", "").replace(" yafo", "")
    s = _LOCATION_NOISE.sub(" ", s)
    return " ".join(_PUNCT.sub(" ", s).split())


def _locations_compatible(a: str, b: str) -> bool:
    if not a or not b:
        return True
    return a == b or a in b or b in a


def is_duplicate(a: Job, b: Job) -> bool:
    ca, cb = norm_company(a.company), norm_company(b.company)
    if not ca or not cb or fuzz.ratio(ca, cb) < COMPANY_MIN:
        return False
    title_sim = fuzz.token_set_ratio(norm_title(a.title), norm_title(b.title))
    if title_sim >= TITLE_MIN and _locations_compatible(norm_location(a.location), norm_location(b.location)):
        return True
    if title_sim >= TITLE_LOOSE_MIN and a.description and b.description:
        desc_sim = fuzz.token_set_ratio(a.description[:DESCRIPTION_CHARS], b.description[:DESCRIPTION_CHARS])
        return desc_sim >= DESCRIPTION_MIN
    return False


def _richness(j: Job) -> tuple[int, bool, bool]:
    return (len(j.description), j.posted_date is not None, j.salary is not None)


def _merge(group: list[Job]) -> Job:
    best = max(group, key=_richness)
    others = [j for j in group if j is not best]
    updates: dict[str, object] = {}
    for field in ("salary", "posted_date", "is_remote", "employment_type", "location"):
        if not getattr(best, field):
            donor = next((getattr(o, field) for o in others if getattr(o, field)), None)
            if donor is not None:
                updates[field] = donor
    seen = {(best.source, best.url)}
    links = list(best.also_on)
    for o in others:
        for link in [JobLink(source=o.source, url=o.url, publisher=o.publisher), *o.also_on]:
            if (link.source, link.url) not in seen:
                seen.add((link.source, link.url))
                links.append(link)
    updates["also_on"] = links
    return best.model_copy(update=updates)


def dedupe(jobs: list[Job]) -> tuple[list[Job], int]:
    """Return (unique jobs, number of duplicates merged). Order follows first appearance."""
    groups: list[list[Job]] = []
    for job in jobs:
        for group in groups:
            if is_duplicate(group[0], job):
                group.append(job)
                break
        else:
            groups.append([job])
    merged = [g[0] if len(g) == 1 else _merge(g) for g in groups]
    return merged, len(jobs) - len(merged)
