from __future__ import annotations

import httpx
import pytest
import respx

from app.sources.base import SourceError
from app.sources.http import SourceHttpClient, SourceHttpConfig

URL = "https://api.example.test/jobs"


class SleepRecorder:
    def __init__(self) -> None:
        self.waits: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def _client(sleep: SleepRecorder, retries: int = 3) -> SourceHttpClient:
    return SourceHttpClient(
        "example", "JobMatcher/0.1 (+test)",
        SourceHttpConfig(timeout_seconds=2, max_retries=retries, requests_per_minute=600),
        sleep=sleep,
    )


@respx.mock
async def test_sends_identifying_user_agent() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(200, json={"ok": True}))
    assert await _client(SleepRecorder()).get_json(URL) == {"ok": True}
    assert route.calls[0].request.headers["User-Agent"] == "JobMatcher/0.1 (+test)"


@respx.mock
async def test_retries_server_errors_with_backoff_then_succeeds() -> None:
    route = respx.get(URL).mock(side_effect=[httpx.Response(500), httpx.Response(503), httpx.Response(200, json=[])])
    sleep = SleepRecorder()
    assert await _client(sleep).get_json(URL) == []
    assert route.call_count == 3
    assert len(sleep.waits) == 2 and all(0 <= w <= 20 for w in sleep.waits)


@respx.mock
async def test_honors_retry_after_on_429() -> None:
    respx.get(URL).mock(side_effect=[httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json={})])
    sleep = SleepRecorder()
    await _client(sleep).get_json(URL)
    assert sleep.waits == [7.0]


@respx.mock
async def test_retry_after_is_capped() -> None:
    respx.get(URL).mock(side_effect=[httpx.Response(429, headers={"Retry-After": "3600"}), httpx.Response(200, json={})])
    sleep = SleepRecorder()
    await _client(sleep).get_json(URL)
    assert sleep.waits == [30.0]


@respx.mock
async def test_gives_up_after_max_retries() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(502))
    with pytest.raises(SourceError):
        await _client(SleepRecorder(), retries=2).get_json(URL)
    assert route.call_count == 3


@respx.mock
async def test_client_errors_are_not_retried() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(403))
    with pytest.raises(SourceError, match="403"):
        await _client(SleepRecorder()).get_json(URL)
    assert route.call_count == 1


@respx.mock
async def test_timeouts_are_retried_then_raise_source_error() -> None:
    route = respx.get(URL).mock(side_effect=httpx.ConnectTimeout("slow"))
    with pytest.raises(SourceError, match="timeout"):
        await _client(SleepRecorder(), retries=1).get_json(URL)
    assert route.call_count == 2


@respx.mock
async def test_invalid_json_raises_source_error() -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, text="<html>not json</html>"))
    with pytest.raises(SourceError, match="invalid JSON"):
        await _client(SleepRecorder()).get_json(URL)


def test_rate_limiter_uses_configured_rpm() -> None:
    c = SourceHttpClient("x", "ua", SourceHttpConfig(requests_per_minute=20))
    assert c._limiter.max_rate == 20 and c._limiter.time_period == 60
