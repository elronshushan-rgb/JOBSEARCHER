"""SQLAlchemy declarative base. Models are added per phase in app/db/models.py."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
