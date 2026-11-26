"""CSV export of search results: UTF-8 with BOM (so Excel shows Hebrew correctly), Hebrew
headers, and spreadsheet-formula escaping (CSV injection protection: postings are
untrusted text)."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.api.search import JobOut, _out
from app.db.models import Search
from app.db.session import DbSession
from app.errors import AppError
from app.i18n import t

router = APIRouter(tags=["export"])

BOM = "﻿"
COLUMNS = ("score", "title", "company", "location", "source", "posted_date", "salary", "url",
           "reasons", "gaps", "unsuitable", "status")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: str) -> str:
    """Prefix values Excel/Sheets would evaluate as formulas."""
    return "'" + value if value.startswith(FORMULA_PREFIXES) else value


def _row(job: JobOut, source_names: dict[str, str]) -> list[str]:
    source = source_names.get(job.source, job.source)
    if job.publisher and job.publisher != source:
        source = f"{source} ({t('csv.via', publisher=job.publisher)})"
    values = {
        "score": "" if job.score is None else str(job.score),
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "source": source,
        "posted_date": job.posted_date.strftime("%d/%m/%Y") if job.posted_date else "",
        "salary": job.salary or "",
        "url": job.url,
        "reasons": "; ".join(job.reasons),
        "gaps": "; ".join(job.gaps),
        "unsuitable": t("csv.yes") + (f": {job.unsuitable_reason}" if job.unsuitable_reason else "")
        if job.unsuitable else "",
        "status": t(f"csv.{job.mark}") if job.mark else "",
    }
    return [safe_cell(values[c]) for c in COLUMNS]


@router.get("/search/{search_id}/export.csv")
def export_csv(
    search_id: str,
    session: DbSession,
    source: str = "",
    location: str = "",
    min_score: Annotated[int, Query(ge=0, le=100)] = 0,
    max_age_days: Annotated[int, Query(ge=0, le=365)] = 0,
    saved_only: bool = False,
    include_not_relevant: bool = False,
) -> Response:
    """Same filters as the results screen, so the file matches what the user sees."""
    search = session.get(Search, search_id)
    if search is None:
        raise AppError("SEARCH_MISSING", status_code=404)
    out = _out(search, session)
    cutoff = datetime.now(UTC) - timedelta(days=max_age_days) if max_age_days else None

    def keep(j: JobOut) -> bool:
        if j.mark == "not_relevant" and not include_not_relevant:
            return False
        if saved_only and j.mark != "saved":
            return False
        if (source and j.source != source) or (location and j.location != location):
            return False
        if min_score and (j.score is None or j.score < min_score):
            return False
        if cutoff is not None:
            posted = j.posted_date if (j.posted_date is None or j.posted_date.tzinfo) else j.posted_date.replace(tzinfo=UTC)
            if posted is None or posted < cutoff:
                return False
        return True

    source_names = {s["source"]: s["display_name"] for s in out.sources}
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([t(f"csv.{c}") for c in COLUMNS])
    for job in out.jobs:
        if keep(job):
            writer.writerow(_row(job, source_names))
    filename = f"jobs-{search.created_at.strftime('%Y-%m-%d')}.csv"
    return Response(
        content=(BOM + buf.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
