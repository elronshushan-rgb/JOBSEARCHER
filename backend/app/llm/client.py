"""Thin wrapper around the official Anthropic SDK for schema-constrained calls.

- Model id comes only from ANTHROPIC_MODEL (never hardcoded).
- Structured outputs via `messages.parse(output_format=<PydanticModel>)`; the result is
  validated by Pydantic again, with one retry on invalid output.
- Optional server-side refusal fallbacks (ANTHROPIC_FALLBACKS, e.g. "default") via the beta
  endpoint. Leave empty for models/platforms that don't support it.
- SDK errors map to Hebrew AppError codes; prompts and responses are never logged.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from app.errors import AppError
from app.settings import Settings, get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
DEFAULT_MAX_TOKENS = 16000
INVALID_OUTPUT_RETRIES = 1


class LLM(Protocol):
    async def parse(self, *, system: str, user: str, output: type[T], purpose: str) -> T: ...


class ClaudeClient:
    def __init__(self, settings: Settings, sdk: Any | None = None) -> None:
        if not settings.anthropic_api_key or not settings.anthropic_model:
            raise AppError("LLM_NOT_CONFIGURED", status_code=503)
        self._settings = settings
        self._sdk = sdk or anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=2,  # SDK retries 408/409/429/5xx and connection errors with backoff
        )

    async def parse(self, *, system: str, user: str, output: type[T], purpose: str) -> T:
        """Call Claude and return a validated `output` instance. `purpose` is for logs only."""
        s = self._settings
        kwargs: dict[str, Any] = {
            "model": s.anthropic_model,
            "max_tokens": DEFAULT_MAX_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_format": output,
        }
        if s.anthropic_effort:
            kwargs["output_config"] = {"effort": s.anthropic_effort}

        for attempt in range(INVALID_OUTPUT_RETRIES + 1):
            try:
                if s.anthropic_fallbacks:
                    response = await self._sdk.beta.messages.parse(
                        **kwargs, betas=[FALLBACK_BETA], fallbacks=s.anthropic_fallbacks
                    )
                else:
                    response = await self._sdk.messages.parse(**kwargs)
            except ValidationError:
                logger.warning("LLM output failed validation purpose=%s attempt=%d", purpose, attempt)
                continue
            except anthropic.AuthenticationError as exc:
                raise AppError("LLM_AUTH", status_code=502) from exc
            except anthropic.PermissionDeniedError as exc:
                raise AppError("LLM_AUTH", status_code=502) from exc
            except (anthropic.RateLimitError, anthropic.InternalServerError) as exc:
                # InternalServerError covers 5xx incl. overloaded (529) after SDK retries.
                logger.warning("LLM busy purpose=%s status=%s", purpose, getattr(exc, "status_code", None))
                raise AppError("LLM_BUSY", status_code=503) from exc
            except (anthropic.APIConnectionError, anthropic.APITimeoutError) as exc:
                logger.warning("LLM unreachable purpose=%s: %s", purpose, type(exc).__name__)
                raise AppError("LLM_UNAVAILABLE", status_code=503) from exc
            except anthropic.APIStatusError as exc:
                logger.error("LLM request failed purpose=%s status=%s", purpose, exc.status_code)
                raise AppError("LLM_FAILED", status_code=502) from exc

            usage = getattr(response, "usage", None)
            logger.info(
                "LLM call purpose=%s stop=%s in=%s out=%s",
                purpose, response.stop_reason,
                getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None),
            )
            if response.stop_reason == "refusal":
                raise AppError("LLM_REFUSED", status_code=422)
            if response.stop_reason == "max_tokens":
                logger.warning("LLM output truncated purpose=%s attempt=%d", purpose, attempt)
                continue
            parsed = response.parsed_output
            if parsed is None:
                logger.warning("LLM returned no parsed output purpose=%s attempt=%d", purpose, attempt)
                continue
            try:
                # Re-validate: guarantees our constraints even if the SDK relaxed the schema.
                return output.model_validate(parsed.model_dump() if isinstance(parsed, BaseModel) else parsed)
            except ValidationError:
                logger.warning("LLM output failed validation purpose=%s attempt=%d", purpose, attempt)
                continue
        raise AppError("LLM_BAD_OUTPUT", status_code=502)


def get_llm() -> LLM:
    """FastAPI dependency; override in tests."""
    return ClaudeClient(get_settings())


def get_llm_optional() -> LLM | None:
    """Like get_llm, but None when Claude is not configured (search still works, unranked)."""
    s = get_settings()
    if not s.anthropic_api_key or not s.anthropic_model:
        return None
    return ClaudeClient(s)
