from __future__ import annotations

from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.errors import AppError
from app.i18n import t


def test_health(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "llm_configured": False, "schema_ok": True}


def test_i18n_lookup_and_params() -> None:
    assert "PDF" in t("errors.RESUME_BAD_TYPE")
    assert "5" in t("errors.RESUME_TOO_LARGE", max_mb=5)
    assert t("errors.DOES_NOT_EXIST") == "errors.DOES_NOT_EXIST"


def test_unknown_route_returns_hebrew_json(client: TestClient) -> None:
    r = client.get("/api/nope")
    assert r.status_code == 404
    assert r.json() == {"code": "NOT_FOUND", "message": t("errors.NOT_FOUND")}


def test_app_error_and_unhandled_error_hide_internals() -> None:
    from app.main import create_app

    app = create_app()
    router = APIRouter()

    @router.get("/api/_app_error")
    def _a() -> None:
        raise AppError("RESUME_BAD_TYPE", status_code=415)

    @router.get("/api/_boom")
    def _b() -> None:
        raise RuntimeError("secret internal detail")

    app.include_router(router)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/api/_app_error")
        assert r.status_code == 415
        assert r.json()["code"] == "RESUME_BAD_TYPE"

        r = c.get("/api/_boom")
        assert r.status_code == 500
        body = r.text
        assert "secret internal detail" not in body
        assert "Traceback" not in body
        assert r.json()["code"] == "INTERNAL"


def test_long_log_messages_are_truncated() -> None:
    import logging

    from app.logging_conf import RedactingFilter

    rec = logging.LogRecord("x", logging.INFO, __file__, 1, "%s", ("a" * 5000,), None)
    RedactingFilter().filter(rec)
    assert len(rec.getMessage()) < 300
