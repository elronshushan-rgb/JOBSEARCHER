"""Delete all personal data with one call: resume files, resume text, profile, searches,
results, marks and the source cache. Implemented as drop + recreate of every table, so it
also works (and repairs) when the local database schema is outdated.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response

from app.db.session import reset_db
from app.settings import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["data"])


def _wipe_uploads() -> int:
    upload_dir = get_settings().upload_path
    removed = 0
    if upload_dir.exists():
        for path in upload_dir.iterdir():
            if path.is_file():
                path.unlink(missing_ok=True)
                removed += 1
    return removed


@router.delete("/data", status_code=204)
def delete_all_data() -> Response:
    files = _wipe_uploads()
    reset_db()
    logger.info("All user data deleted (files=%d)", files)
    return Response(status_code=204)
