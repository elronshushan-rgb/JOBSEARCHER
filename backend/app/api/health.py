from __future__ import annotations

from fastapi import APIRouter

from app.db import session as db_session
from app.settings import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, object]:
    s = get_settings()
    # Report only whether things are configured, never the values.
    return {
        "status": "ok",
        "llm_configured": bool(s.anthropic_api_key and s.anthropic_model),
        "schema_ok": not db_session.schema_outdated,
    }
