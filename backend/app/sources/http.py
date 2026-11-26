"""Shared HTTP client for adapters: timeout, rate limit, retries with backoff, User-Agent.

Every adapter must use this rather than creating its own client, so the politeness rules
are applied uniformly. Logs include source name, status and attempt — never response
bodies or query strings (which can include role titles from the user's profile).
"""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
from aiolimiter import AsyncLimiter
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    stop_after_attempt,
)

from app.sources.base import SourceError

logger = logging.getLogger(__name__)

RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}
BACKOFF_BASE_SECONDS = 1.0
BACKOFF_MAX_SECONDS = 20.0
MAX_RETRY_AFTER_SECONDS = 30.0


@dataclass(frozen=True)
class SourceHttpConfig:
    timeout_seconds: float = 15.0
    max_retries: int = 3
    requests_per_minute: int = 30


class _Retryable(Exception):
    def __init__(self, reason: str, retry_after: float | None = None) -> None:
        super().__init__(reason)
        self.retry_after = retry_after


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return min(float(value), MAX_RETRY_AFTER_SECONDS)
    except ValueError:
        return None  # HTTP-date form: fall back to exponential backoff


def _wait(state: RetryCallState) -> float:
    exc = state.outcome.exception() if state.outcome else None
    if isinstance(exc, _Retryable) and exc.retry_after is not None:
        return exc.retry_after
    # Exponential backoff with full jitter.
    cap = min(BACKOFF_MAX_SECONDS, BACKOFF_BASE_SECONDS * 2 ** (state.attempt_number - 1))
    return random.uniform(0, cap)


class SourceHttpClient:
    def __init__(
        self,
        source_name: str,
        user_agent: str,
        config: SourceHttpConfig,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.source_name = source_name
        self._sleep = sleep
        self.config = config
        self._limiter = AsyncLimiter(max(1, config.requests_per_minute), 60)
        self._client = httpx.AsyncClient(
            timeout=config.timeout_seconds,
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            transport=transport,
            follow_redirects=True,
        )

    async def get_json(self, url: str, *, params: dict[str, Any] | None = None,
                       headers: dict[str, str] | None = None) -> Any:
        response = await self.request("GET", url, params=params, headers=headers)
        try:
            return response.json()
        except ValueError as exc:
            raise SourceError(f"{self.source_name}: invalid JSON") from exc

    async def get_text(self, url: str, *, params: dict[str, Any] | None = None,
                       headers: dict[str, str] | None = None) -> str:
        return (await self.request("GET", url, params=params, headers=headers)).text

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        attempts = self.config.max_retries + 1
        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(attempts),
                wait=_wait,
                retry=retry_if_exception_type(_Retryable),
                reraise=True,
                sleep=self._sleep,
            ):
                with attempt:
                    return await self._once(method, url, attempt.retry_state.attempt_number, **kwargs)
        except _Retryable as exc:
            logger.warning("Source %s failed after %d attempts: %s", self.source_name, attempts, exc)
            raise SourceError(f"{self.source_name}: {exc}") from exc
        raise AssertionError("unreachable")  # pragma: no cover

    async def _once(self, method: str, url: str, attempt_no: int, **kwargs: Any) -> httpx.Response:
        async with self._limiter:
            try:
                response = await self._client.request(method, url, **kwargs)
            except httpx.TimeoutException as exc:
                logger.info("Source %s timeout (attempt %d)", self.source_name, attempt_no)
                raise _Retryable("timeout") from exc
            except httpx.TransportError as exc:
                logger.info("Source %s transport error %s (attempt %d)",
                            self.source_name, type(exc).__name__, attempt_no)
                raise _Retryable(type(exc).__name__) from exc
        if response.status_code in RETRY_STATUS:
            logger.info("Source %s HTTP %d (attempt %d)", self.source_name, response.status_code, attempt_no)
            raise _Retryable(f"HTTP {response.status_code}",
                             _parse_retry_after(response.headers.get("Retry-After")))
        if response.status_code >= 400:
            logger.warning("Source %s HTTP %d (not retried)", self.source_name, response.status_code)
            raise SourceError(f"{self.source_name}: HTTP {response.status_code}")
        return response

    async def aclose(self) -> None:
        await self._client.aclose()
