from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from app.schemas.profile import CandidateProfile, ExtractedProfile
from app.settings import Settings
from app.sources.registry import enabled_search_links, load_config
from app.sources.search_links import (
    build_search_links,
    drushim_search_url,
    hebrew_keywords,
    jobmaster_search_url,
    linkedin_search_url,
)
from tests.fakes import SAMPLE_PROFILE

PROFILE = CandidateProfile.from_extracted(ExtractedProfile.model_validate(SAMPLE_PROFILE))


def _q(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query, keep_blank_values=True)


def test_linkedin_url_params() -> None:
    url = linkedin_search_url("Data Engineer", "חיפה", ["remote", "hybrid"], 30)
    assert url.startswith("https://www.linkedin.com/jobs/search/?")
    assert _q(url) == {"keywords": ["Data Engineer"], "location": ["Haifa"], "f_WT": ["2,3"], "f_TPR": ["r2592000"]}
    assert _q(linkedin_search_url("QA", None, ["remote", "hybrid", "onsite"])) == {"keywords": ["QA"], "location": ["Israel"]}


def test_jobmaster_url_matches_published_template() -> None:
    url = jobmaster_search_url("מפתח Backend")
    assert url.startswith("https://www.jobmaster.co.il/jobs/?")
    assert _q(url) == {"q": ["מפתח Backend"], "l": [""]}


def test_drushim_url_matches_sitemap_format() -> None:
    url = drushim_search_url("אנליסט נתונים")
    assert url.startswith("https://www.drushim.co.il/jobs/?")
    assert _q(url) == {"searchterm": ["אנליסט נתונים"]}


def test_hebrew_keywords_drop_gender_slash_forms() -> None:
    assert hebrew_keywords("מפתח/ת Backend בכיר/ה") == "מפתח Backend בכיר"
    assert hebrew_keywords("אנליסט/ית  נתונים") == "אנליסט נתונים"
    assert hebrew_keywords("Data/ML Engineer") == "Data/ML Engineer"


def test_only_enabled_sites_and_dedup_keywords() -> None:
    links = build_search_links(PROFILE, {"drushim"}, 30)
    assert {l["site"] for l in links} == {"drushim"}
    assert len({l["label"] for l in links}) == len(links)


def test_default_config_enables_three_sites() -> None:
    assert enabled_search_links(load_config(Settings().sources_config_path)) == {"linkedin", "jobmaster", "drushim"}
