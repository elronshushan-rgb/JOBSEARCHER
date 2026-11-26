"""Server-side Hebrew strings (error messages, CSV headers)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent


@lru_cache
def _load(lang: str) -> dict[str, Any]:
    with (_DIR / f"{lang}.json").open(encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
    return data


def t(key: str, *, lang: str = "he", **params: object) -> str:
    """Look up a dotted key, e.g. t("errors.RESUME_TOO_LARGE", max_mb=5).

    Falls back to the key itself if missing, so a missing string never crashes a request.
    """
    node: Any = _load(lang)
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return key
        node = node[part]
    if not isinstance(node, str):
        return key
    return node.format(**params) if params else node
