"""FastAPI application entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, profile, resume, search
from app.db.session import init_db
from app.errors import register_error_handlers
from app.logging_conf import configure_logging
from app.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        settings.upload_path.mkdir(parents=True, exist_ok=True)
        init_db()
        yield

    app = FastAPI(title="Job Matcher", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(health.router, prefix="/api")
    app.include_router(resume.router, prefix="/api")
    app.include_router(profile.router, prefix="/api")
    app.include_router(search.router, prefix="/api")
    return app


app = create_app()
