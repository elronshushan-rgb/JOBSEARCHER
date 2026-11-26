"""Ready-made search links for sites we must not fetch from.

The app never requests or stores content from these sites. It only builds a search URL that
the user opens in their own browser. Formats were taken from each site's own published data
(see docs/sources/):

- LinkedIn: public job-search page parameters (scraping LinkedIn is prohibited by its terms).
  f_WT workplace type (1 on-site, 2 remote, 3 hybrid) and f_TPR posting age are best-effort.
- JobMaster: the SearchAction urlTemplate in its schema.org data:
  https://www.jobmaster.co.il/jobs/?q={search_term_string}&l=
- Drushim: the keyword URLs listed in its sitemap (…/jobs/…?searchterm=…). Location uses
  internal area/geo ids that are not documented, so these links are keyword-only.
- AllJobs: not included; its format could not be verified (bot protection).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlencode

from app.schemas.profile import CandidateProfile, WorkMode
from app.sources.locations import to_english

LINKEDIN_URL = "https://www.linkedin.com/jobs/search/"
JOBMASTER_URL = "https://www.jobmaster.co.il/jobs/"
DRUSHIM_URL = "https://www.drushim.co.il/jobs/"

WORKPLACE_CODES: dict[WorkMode, str] = {"onsite": "1", "remote": "2", "hybrid": "3"}
DAY_SECONDS = 86400
MAX_ROLES = 5

# Display names are brand names, shown as-is.
SITES: dict[str, str] = {"linkedin": "LinkedIn", "jobmaster": "JobMaster", "drushim": "Drushim"}

_GENDER_SLASH = re.compile(r"/(ת|ית|ה|יות|ות)(?=\s|$)")


@dataclass(frozen=True)
class SearchLink:
    site: str
    site_name: str
    label: str
    url: str


def hebrew_keywords(title: str) -> str:
    """Board search works better without gendered slash forms: "מפתח/ת Backend" -> "מפתח Backend"."""
    return " ".join(_GENDER_SLASH.sub("", title).split())


def linkedin_search_url(
    keywords: str,
    location: str | None = None,
    work_modes: list[WorkMode] | None = None,
    max_age_days: int | None = None,
) -> str:
    params: dict[str, str] = {"keywords": keywords, "location": to_english(location) if location else "Israel"}
    if work_modes and len(work_modes) < len(WORKPLACE_CODES):
        params["f_WT"] = ",".join(WORKPLACE_CODES[m] for m in work_modes)
    if max_age_days:
        params["f_TPR"] = f"r{max_age_days * DAY_SECONDS}"
    return f"{LINKEDIN_URL}?{urlencode(params)}"


def jobmaster_search_url(keywords: str) -> str:
    return f"{JOBMASTER_URL}?{urlencode({'q': keywords, 'l': ''})}"


def drushim_search_url(keywords: str) -> str:
    return f"{DRUSHIM_URL}?{urlencode({'searchterm': keywords})}"


def build_search_links(profile: CandidateProfile, enabled: set[str], max_age_days: int) -> list[dict[str, Any]]:
    location = profile.preferences.locations[0] if profile.preferences.locations else None
    roles = profile.roles[:MAX_ROLES]
    links: list[SearchLink] = []
    if "linkedin" in enabled:
        links += [SearchLink("linkedin", SITES["linkedin"], r.title_en,
                             linkedin_search_url(r.title_en, location, profile.preferences.work_modes, max_age_days))
                  for r in roles]
    for site, build in (("jobmaster", jobmaster_search_url), ("drushim", drushim_search_url)):
        if site in enabled:
            seen: set[str] = set()
            for r in roles:
                kw = hebrew_keywords(r.title_he)
                if kw and kw not in seen:
                    seen.add(kw)
                    links.append(SearchLink(site, SITES[site], kw, build(kw)))
    return [asdict(link) for link in links]
