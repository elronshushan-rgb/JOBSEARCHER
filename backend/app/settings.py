"""Application settings, loaded from environment variables and the repo-root .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Claude. Both may be empty at startup; LLM features fail with a clear error if unset.
    anthropic_api_key: str = ""
    anthropic_model: str = ""
    # Optional: low | medium | high | xhigh | max. Empty = model default.
    anthropic_effort: str = ""
    # Optional server-side refusal fallback (e.g. "default"). Empty = disabled.
    anthropic_fallbacks: Literal["", "default"] = ""
    llm_timeout_seconds: float = 120.0

    # Storage. Relative paths are resolved against the repo root.
    database_url: str = "sqlite:///./data/app.db"
    upload_dir: Path = Path("./data/uploads")
    max_upload_mb: int = 5

    # Search / ranking.
    cache_ttl_hours: int = 6
    max_job_age_days: int = 30
    top_n_deep_rank: int = 30
    rank_batch_size: int = 10

    # Outbound HTTP.
    http_user_agent_contact: str = ""

    # Source credentials.
    jsearch_api_key: str = ""  # direct OpenWeb Ninja key (preferred over RapidAPI if both set)
    rapidapi_key: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""

    # Server.
    frontend_origin: str = "http://localhost:5173"
    log_level: str = "INFO"

    sources_config_path: Path = BACKEND_DIR / "config" / "sources.yaml"

    @property
    def upload_path(self) -> Path:
        p = self.upload_dir
        return p if p.is_absolute() else (REPO_ROOT / p).resolve()

    @property
    def resolved_database_url(self) -> str:
        """Resolve a relative sqlite path against the repo root; other URLs pass through."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            raw = self.database_url[len(prefix):]
            if raw != ":memory:" and not Path(raw).is_absolute():
                return prefix + str((REPO_ROOT / raw).resolve())
        return self.database_url

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def user_agent(self) -> str:
        base = "JobMatcher/0.1"
        return f"{base} (+{self.http_user_agent_contact})" if self.http_user_agent_contact else base


@lru_cache
def get_settings() -> Settings:
    return Settings()
