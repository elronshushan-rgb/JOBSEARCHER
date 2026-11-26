"""LinkedIn: we never fetch or scrape LinkedIn (prohibited by its terms).

Instead we build a public job-search URL the user opens in their own browser. The filter
query parameters are LinkedIn's public search-page parameters; they are best-effort and if
LinkedIn changes them the link still opens a keyword/location search.
"""

from __future__ import annotations

from urllib.parse import urlencode

from app.schemas.profile import WorkMode
from app.sources.locations import to_english

BASE_URL = "https://www.linkedin.com/jobs/search/"
# f_WT: workplace type. 1 = on-site, 2 = remote, 3 = hybrid.
WORKPLACE_CODES: dict[WorkMode, str] = {"onsite": "1", "remote": "2", "hybrid": "3"}
DAY_SECONDS = 86400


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
    return f"{BASE_URL}?{urlencode(params)}"
