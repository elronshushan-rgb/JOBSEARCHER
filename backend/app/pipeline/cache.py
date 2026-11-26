"""Source-response cache in SQLite, keyed by (source, query, location, filters)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

from pydantic import TypeAdapter
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import SourceCacheEntry
from app.sources.base import Job, SearchFilters

_JOBS = TypeAdapter(list[Job])


def cache_key(source: str, query: str, location: str | None, filters: SearchFilters) -> str:
    raw = json.dumps([source, query.casefold().strip(), (location or "").casefold().strip(),
                      filters.model_dump(mode="json")], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # SQLite drops tzinfo


def cache_get(session: Session, key: str) -> list[Job] | None:
    entry = session.get(SourceCacheEntry, key)
    if entry is None or _aware(entry.expires_at) <= datetime.now(UTC):
        return None
    return _JOBS.validate_python(entry.payload)


def cache_set(session: Session, key: str, jobs: list[Job], ttl_hours: int) -> None:
    payload = _JOBS.dump_python(jobs, mode="json")
    expires = datetime.now(UTC) + timedelta(hours=ttl_hours)
    entry = session.get(SourceCacheEntry, key)
    if entry is None:
        session.add(SourceCacheEntry(key=key, payload=payload, expires_at=expires))
    else:
        entry.payload, entry.expires_at = payload, expires
    session.commit()


def cache_purge_expired(session: Session) -> int:
    rows = session.scalars(select(SourceCacheEntry.key).where(SourceCacheEntry.expires_at <= datetime.now(UTC))).all()
    if rows:
        session.execute(delete(SourceCacheEntry).where(SourceCacheEntry.key.in_(rows)))
        session.commit()
    return len(rows)
