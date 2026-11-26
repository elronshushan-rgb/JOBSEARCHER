from __future__ import annotations

import csv
import io
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.export import safe_cell
from app.llm.client import get_llm, get_llm_optional
from app.pipeline import search as search_mod
from app.settings import get_settings
from tests.fakes import FakeLLM
from tests.test_search_pipeline import DupSource, FakeSource, _ranker

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_llm] = lambda: FakeLLM()
    app.dependency_overrides[get_llm_optional] = lambda: FakeLLM(responder=_ranker)
    monkeypatch.setattr(search_mod, "build_enabled_sources", lambda _s: [FakeSource(), DupSource()])
    with TestClient(app) as c:
        c.post("/api/resume", files={"file": ("cv.pdf", (FIX / "resume_he.pdf").read_bytes(), "application/pdf")})
        c.post("/api/profile/generate")
        yield c


def _search(c: TestClient) -> dict:  # type: ignore[type-arg]
    return c.get(f"/api/search/{c.post('/api/search').json()['id']}").json()  # type: ignore[no-any-return]


def _rows(raw: bytes) -> list[list[str]]:
    assert raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM required for Excel"
    return list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))


class TestDeleteAll:
    def test_removes_files_and_every_table(self, api: TestClient) -> None:
        body = _search(api)
        api.put(f"/api/jobs/{body['jobs'][0]['fingerprint']}/mark", json={"status": "saved"})
        assert any(get_settings().upload_path.iterdir())

        assert api.delete("/api/data").status_code == 204

        assert not any(get_settings().upload_path.iterdir())
        assert api.get("/api/resume").json()["code"] == "NOT_FOUND"
        assert api.get("/api/profile").json()["code"] == "RESUME_MISSING"
        db = get_settings().resolved_database_url.removeprefix("sqlite:///")
        with sqlite3.connect(db) as conn:
            for table in ("resumes", "profiles", "searches", "search_results", "jobs", "job_marks", "source_cache"):
                assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (0,), table

    def test_resume_text_not_left_in_database_file(self, api: TestClient) -> None:
        api.delete("/api/data")
        db = Path(get_settings().resolved_database_url.removeprefix("sqlite:///"))
        assert "נועה כהן-ברק".encode() not in db.read_bytes()  # VACUUM reclaimed the pages

    def test_app_works_after_delete(self, api: TestClient) -> None:
        api.delete("/api/data")
        r = api.post("/api/resume", files={"file": ("cv.pdf", (FIX / "resume_en.pdf").read_bytes(), "application/pdf")})
        assert r.status_code == 201


class TestExport:
    def test_csv_has_bom_hebrew_headers_and_rows(self, api: TestClient) -> None:
        body = _search(api)
        r = api.get(f"/api/search/{body['id']}/export.csv")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/csv")
        assert "attachment" in r.headers["content-disposition"]
        rows = _rows(r.content)
        assert rows[0] == ["ציון התאמה", "תפקיד", "חברה", "מיקום", "מקור", "תאריך פרסום", "שכר", "קישור",
                           "סיבות להתאמה", "פערים", "לא מתאימה", "סטטוס"]
        assert len(rows) - 1 == len(body["jobs"])
        first = dict(zip(rows[0], rows[1], strict=True))
        assert first["תפקיד"] == body["jobs"][0]["title"]
        assert first["סיבות להתאמה"] == "ניסיון ב-Python"
        assert first["מקור"].startswith("Fake")

    def test_filters_and_marks(self, api: TestClient) -> None:
        body = _search(api)
        fp_saved, fp_hidden = body["jobs"][0]["fingerprint"], body["jobs"][1]["fingerprint"]
        api.put(f"/api/jobs/{fp_saved}/mark", json={"status": "saved"})
        api.put(f"/api/jobs/{fp_hidden}/mark", json={"status": "not_relevant"})
        url = f"/api/search/{body['id']}/export.csv"

        rows = _rows(api.get(url).content)
        assert len(rows) - 1 == len(body["jobs"]) - 1  # not-relevant excluded by default
        assert rows[1][-1] == "שמורה"
        assert len(_rows(api.get(url + "?include_not_relevant=true").content)) - 1 == len(body["jobs"])
        saved = _rows(api.get(url + "?saved_only=true").content)
        assert len(saved) == 2 and saved[1][1] == body["jobs"][0]["title"]
        assert len(_rows(api.get(url + "?min_score=100").content)) == 1  # header only
        assert api.get(url + "?min_score=500").json()["code"] == "VALIDATION"

    def test_unknown_search(self, api: TestClient) -> None:
        assert api.get("/api/search/nope/export.csv").json()["code"] == "SEARCH_MISSING"


@pytest.mark.parametrize(("value", "expected"), [
    ("=HYPERLINK(\"http://evil\")", "'=HYPERLINK(\"http://evil\")"), ("+972-50", "'+972-50"), ("-1", "'-1"),
    ("@SUM(A1)", "'@SUM(A1)"), ("Backend Engineer", "Backend Engineer"), ("מפתח/ת", "מפתח/ת"),
])
def test_csv_injection_escaping(value: str, expected: str) -> None:
    assert safe_cell(value) == expected


def test_outdated_schema_is_reported_in_hebrew_and_fixed_by_delete(tmp_path: Path) -> None:
    from app.main import create_app

    db = Path(get_settings().resolved_database_url.removeprefix("sqlite:///"))
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:  # an old version of the resumes table, missing columns
        conn.execute("CREATE TABLE resumes (id VARCHAR(32) PRIMARY KEY, text TEXT)")

    with TestClient(create_app()) as c:
        assert c.get("/api/health").json()["schema_ok"] is False
        r = c.get("/api/resume")
        assert r.status_code == 503 and r.json()["code"] == "DB_SCHEMA_OUTDATED"
        assert "מחיקת כל הנתונים" in r.json()["message"]

        assert c.delete("/api/data").status_code == 204
        assert c.get("/api/health").json()["schema_ok"] is True
        assert c.get("/api/resume").json()["code"] == "NOT_FOUND"
