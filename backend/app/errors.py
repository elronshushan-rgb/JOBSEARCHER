"""Application errors and FastAPI handlers.

Every error response has the shape {"code": str, "message": str} where `message` is Hebrew
and safe to show to the user. Stack traces are logged server-side only, never returned.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.i18n import t

logger = logging.getLogger(__name__)


class AppError(Exception):
    """An expected, user-facing error identified by a code from i18n errors.*."""

    def __init__(self, code: str, status_code: int = 400, **params: object) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.params: dict[str, Any] = dict(params)

    @property
    def message(self) -> str:
        return t(f"errors.{self.code}", **self.params)


def _body(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=_body(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Log only error locations/types, not input values (may contain personal data).
        logger.info("Request validation failed: %s", [(e.get("loc"), e.get("type")) for e in exc.errors()])
        return JSONResponse(status_code=422, content=_body("VALIDATION", t("errors.VALIDATION")))

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else "INTERNAL"
        return JSONResponse(status_code=exc.status_code, content=_body(code, t(f"errors.{code}")))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(status_code=500, content=_body("INTERNAL", t("errors.INTERNAL")))
