"""Source registry: adapters self-register; config/sources.yaml decides which are enabled."""

from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from app.settings import Settings
from app.sources.base import JobSource
from app.sources.http import SourceHttpConfig

logger = logging.getLogger(__name__)

SourceFactory = Callable[[Settings, SourceHttpConfig, dict[str, Any]], JobSource]
_FACTORIES: dict[str, SourceFactory] = {}
_DISCOVERED = False

# Entries under `sources:` that are not JobSource adapters (kept for old configs).
NON_ADAPTER_ENTRIES = {"linkedin_link"}


def register_source(name: str) -> Callable[[SourceFactory], SourceFactory]:
    def deco(factory: SourceFactory) -> SourceFactory:
        _FACTORIES[name] = factory
        return factory

    return deco


def _discover() -> None:
    """Import every module in app.sources so @register_source decorators run."""
    global _DISCOVERED
    if _DISCOVERED:
        return
    import app.sources as pkg

    for mod in pkgutil.iter_modules(pkg.__path__):
        if mod.name not in {"base", "http", "registry", "search_links", "locations"}:
            importlib.import_module(f"app.sources.{mod.name}")
    _DISCOVERED = True


def load_config(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f) or {}
    return data


HTTP_KEYS = {"enabled", "timeout_seconds", "max_retries", "requests_per_minute"}


def options_for(config: dict[str, Any], name: str) -> dict[str, Any]:
    """Adapter-specific options: everything in the source's entry except HTTP/enable keys."""
    entry = (config.get("sources") or {}).get(name) or {}
    return {k: v for k, v in entry.items() if k not in HTTP_KEYS}


def is_enabled(config: dict[str, Any], name: str) -> bool:
    return bool((config.get("sources") or {}).get(name, {}).get("enabled", False))


def http_config_for(config: dict[str, Any], name: str) -> SourceHttpConfig:
    merged = {**(config.get("defaults") or {}), **((config.get("sources") or {}).get(name) or {})}
    return SourceHttpConfig(
        timeout_seconds=float(merged.get("timeout_seconds", 15)),
        max_retries=int(merged.get("max_retries", 3)),
        requests_per_minute=int(merged.get("requests_per_minute", 30)),
    )


def enabled_search_links(config: dict[str, Any]) -> set[str]:
    return {name for name, on in (config.get("search_links") or {}).items() if on}


def build_enabled_sources(settings: Settings, config: dict[str, Any] | None = None) -> list[JobSource]:
    _discover()
    config = config if config is not None else load_config(settings.sources_config_path)
    sources: list[JobSource] = []
    for name, entry in (config.get("sources") or {}).items():
        if name in NON_ADAPTER_ENTRIES or not (entry or {}).get("enabled"):
            continue
        factory = _FACTORIES.get(name)
        if factory is None:
            logger.warning("Source %s is enabled in config but has no adapter; skipping", name)
            continue
        source = factory(settings, http_config_for(config, name), options_for(config, name))
        if "max_calls_per_search" in options_for(config, name):
            source.max_calls_per_search = int(options_for(config, name)["max_calls_per_search"])
        sources.append(source)
    return sources
