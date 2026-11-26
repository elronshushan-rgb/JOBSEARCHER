"""Engine and session factory. Swap DATABASE_URL to move to Postgres."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.settings import get_settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
# Set at startup when the existing database does not match the models (see schema_problems).
schema_outdated: bool = False


def _make_engine(url: str) -> Engine:
    if url.startswith("sqlite:///") and not url.endswith(":memory:"):
        Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _record):  # type: ignore[no-untyped-def]
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def schema_problems(engine: Engine) -> list[str]:
    """Columns the models expect but the existing tables lack.

    There are no migrations (local single-user app); an outdated database is reported so the
    user can reset it with "delete all data" instead of hitting obscure SQL errors.
    """
    insp = inspect(engine)
    existing = set(insp.get_table_names())
    problems: list[str] = []
    for table in Base.metadata.sorted_tables:
        if table.name not in existing:
            continue  # created by create_all
        have = {c["name"] for c in insp.get_columns(table.name)}
        problems += [f"{table.name}.{c.name}" for c in table.columns if c.name not in have]
    return problems


def init_db(url: str | None = None) -> Engine:
    """Create the engine and missing tables, and check the schema. Pass `url` in tests."""
    global _engine, _SessionLocal, schema_outdated
    from app.db import models  # noqa: F401  (register models)

    _engine = _make_engine(url or get_settings().resolved_database_url)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    Base.metadata.create_all(_engine)
    problems = schema_problems(_engine)
    schema_outdated = bool(problems)
    if problems:
        logger.error("Database schema is outdated (missing %d columns, e.g. %s). "
                     "Use 'delete all data' or `make clean-data`.", len(problems), problems[0])
    return _engine


def reset_db() -> None:
    """Drop and recreate all tables (used by delete-all). Also clears an outdated schema."""
    global schema_outdated
    if _engine is None:
        init_db()
    assert _engine is not None
    Base.metadata.drop_all(_engine)
    Base.metadata.create_all(_engine)
    if _engine.dialect.name == "sqlite":
        # Reclaim freed pages so deleted personal data does not linger in the file.
        with _engine.connect() as conn:
            conn.execution_options(isolation_level="AUTOCOMMIT").execute(text("VACUUM"))
    schema_outdated = False


def new_session() -> Session:
    """A standalone session for background work (caller must close it)."""
    if _SessionLocal is None:
        init_db()
    assert _SessionLocal is not None
    return _SessionLocal()


def get_session() -> Iterator[Session]:
    """FastAPI dependency."""
    if _SessionLocal is None:
        init_db()
    assert _SessionLocal is not None
    with _SessionLocal() as session:
        yield session


DbSession = Annotated[Session, Depends(get_session)]
