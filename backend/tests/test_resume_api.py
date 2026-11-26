from __future__ import annotations

import logging
import os
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.i18n import t
from app.settings import get_settings

FIX = Path(__file__).parent / "fixtures"


def _upload(client: TestClient, name: str, data: bytes | None = None, as_name: str | None = None):  # type: ignore[no-untyped-def]
    payload = data if data is not None else (FIX / name).read_bytes()
    return client.post("/api/resume", files={"file": (as_name or name, payload, "application/octet-stream")})


def test_upload_hebrew_pdf(client: TestClient) -> None:
    r = _upload(client, "resume_he.pdf")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["file_kind"] == "pdf"
    assert body["language"] == "he"
    assert body["char_count"] > 100
    assert "text" not in body  # resume content is not echoed back

    files = list(get_settings().upload_path.iterdir())
    assert len(files) == 1
    stored = files[0]
    assert stored.name != "resume_he.pdf" and len(stored.stem) == 32  # random name
    assert stat.S_IMODE(os.stat(stored).st_mode) == 0o600

    assert client.get("/api/resume").json()["id"] == body["id"]


def test_new_upload_replaces_previous(client: TestClient) -> None:
    first = _upload(client, "resume_he.pdf").json()
    second = _upload(client, "resume_en.docx").json()
    assert first["id"] != second["id"]
    assert len(list(get_settings().upload_path.iterdir())) == 1
    assert client.get("/api/resume").json()["id"] == second["id"]


def test_scanned_pdf_returns_hebrew_error(client: TestClient) -> None:
    r = _upload(client, "scanned.pdf")
    assert r.status_code == 422
    assert r.json() == {"code": "RESUME_NO_TEXT", "message": t("errors.RESUME_NO_TEXT")}
    assert not get_settings().upload_path.exists() or not any(get_settings().upload_path.iterdir())


def test_wrong_type_returns_hebrew_error(client: TestClient) -> None:
    r = _upload(client, "x", data=b"just some text", as_name="cv.pdf")
    assert r.status_code == 415
    assert r.json()["code"] == "RESUME_BAD_TYPE"


def test_oversize_rejected(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    r = _upload(client, "x", data=b"%PDF-" + b"0" * (1024 * 1024 + 10), as_name="cv.pdf")
    assert r.status_code == 413
    assert r.json()["code"] == "RESUME_TOO_LARGE"


def test_resume_content_never_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    assert _upload(client, "resume_he.pdf", as_name="נועה_כהן_CV.pdf").status_code == 201
    logs = "\n".join(r.getMessage() for r in caplog.records)
    for needle in ("נועה", "050-0000000", "noa.example", "פינטק"):
        assert needle not in logs


def test_get_resume_when_none(client: TestClient) -> None:
    r = client.get("/api/resume")
    assert r.status_code == 404
    assert r.json()["code"] == "NOT_FOUND"
