"""FastAPI application entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import data, export, health, profile, resume, search
from app.db import session as db_session
from app.db.session import init_db, new_session
from app.errors import register_error_handlers
from app.i18n import t
from app.logging_conf import configure_logging
from app.pipeline.cache import cache_purge_expired
from app.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        settings.upload_path.mkdir(parents=True, exist_ok=True)
        init_db()
        if not db_session.schema_outdated:
            with new_session() as s:
                cache_purge_expired(s)
        yield

    app = FastAPI(title="Job Matcher", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)

    # With an outdated local database, only health and delete-all work; everything else
    # returns a Hebrew explanation instead of failing with SQL errors.
    SCHEMA_SAFE = {("GET", "/api/health"), ("DELETE", "/api/data")}

    @app.middleware("http")
    async def _schema_guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        if (db_session.schema_outdated and request.url.path.startswith("/api/")
                and (request.method, request.url.path) not in SCHEMA_SAFE):
            return JSONResponse(status_code=503, content={"code": "DB_SCHEMA_OUTDATED",
                                                          "message": t("errors.DB_SCHEMA_OUTDATED")})
        response: Response = await call_next(request)
        return response

    app.include_router(health.router, prefix="/api")
    app.include_router(resume.router, prefix="/api")
    app.include_router(profile.router, prefix="/api")
    app.include_router(search.router, prefix="/api")
    app.include_router(export.router, prefix="/api")
    app.include_router(data.router, prefix="/api")
    return app


app = create_app()
