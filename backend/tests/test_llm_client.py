from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest

from app.errors import AppError
from app.llm.client import FALLBACK_BETA, ClaudeClient
from app.schemas.profile import ExtractedProfile
from app.settings import Settings
from tests.fakes import SAMPLE_PROFILE

REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def _settings(**kw: Any) -> Settings:
    base: dict[str, Any] = {"anthropic_api_key": "test-key", "anthropic_model": "model-from-env"}
    return Settings(**(base | kw))


def _resp(parsed: Any, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(parsed_output=parsed, stop_reason=stop_reason,
                           usage=SimpleNamespace(input_tokens=10, output_tokens=20))


class FakeSDK:
    """Mimics AsyncAnthropic: .messages.parse and .beta.messages.parse."""

    def __init__(self, *results: Any) -> None:
        self.results = list(results)
        self.calls: list[dict[str, Any]] = []
        self.messages = SimpleNamespace(parse=self._parse)
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._beta_parse))

    async def _next(self, kwargs: dict[str, Any]) -> Any:
        self.calls.append(kwargs)
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    async def _parse(self, **kwargs: Any) -> Any:
        return await self._next(kwargs)

    async def _beta_parse(self, **kwargs: Any) -> Any:
        return await self._next(kwargs | {"_beta": True})


def _good() -> SimpleNamespace:
    return _resp(ExtractedProfile.model_validate(SAMPLE_PROFILE))


async def _call(client: ClaudeClient) -> ExtractedProfile:
    return await client.parse(system="sys", user="usr", output=ExtractedProfile, purpose="test")


def test_not_configured_raises_hebrew_error() -> None:
    with pytest.raises(AppError) as exc:
        ClaudeClient(Settings(anthropic_api_key="", anthropic_model=""))
    assert exc.value.code == "LLM_NOT_CONFIGURED"
    with pytest.raises(AppError):
        ClaudeClient(Settings(anthropic_api_key="k", anthropic_model=""))


async def test_model_comes_from_settings_and_schema_is_passed() -> None:
    sdk = FakeSDK(_good())
    result = await _call(ClaudeClient(_settings(), sdk=sdk))
    assert result.seniority == "senior"
    call = sdk.calls[0]
    assert call["model"] == "model-from-env"
    assert call["output_format"] is ExtractedProfile
    assert call["system"] == "sys"
    assert call["messages"] == [{"role": "user", "content": "usr"}]
    assert "_beta" not in call and "output_config" not in call


async def test_fallbacks_and_effort_when_configured() -> None:
    sdk = FakeSDK(_good())
    await _call(ClaudeClient(_settings(anthropic_fallbacks="default", anthropic_effort="high"), sdk=sdk))
    call = sdk.calls[0]
    assert call["_beta"] is True
    assert call["betas"] == [FALLBACK_BETA]
    assert call["fallbacks"] == "default"
    assert call["output_config"] == {"effort": "high"}


async def test_invalid_output_retried_once_then_succeeds() -> None:
    sdk = FakeSDK(_resp(None), _good())
    assert (await _call(ClaudeClient(_settings(), sdk=sdk))).roles
    assert len(sdk.calls) == 2


async def test_invalid_output_twice_gives_bad_output_error() -> None:
    bad = SAMPLE_PROFILE | {"roles": SAMPLE_PROFILE["roles"][:1]}  # violates 3–5 roles
    sdk = FakeSDK(_resp(bad), _resp(None, stop_reason="max_tokens"))
    with pytest.raises(AppError) as exc:
        await _call(ClaudeClient(_settings(), sdk=sdk))
    assert exc.value.code == "LLM_BAD_OUTPUT"


async def test_refusal() -> None:
    with pytest.raises(AppError) as exc:
        await _call(ClaudeClient(_settings(), sdk=FakeSDK(_resp(None, stop_reason="refusal"))))
    assert exc.value.code == "LLM_REFUSED"


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=REQ), body=None), "LLM_AUTH"),
        (anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=REQ), body=None), "LLM_BUSY"),
        (anthropic.InternalServerError("overloaded", response=httpx2.Response(529, request=REQ), body=None), "LLM_BUSY"),
        (anthropic.APIConnectionError(request=REQ), "LLM_UNAVAILABLE"),
        (anthropic.BadRequestError("bad", response=httpx2.Response(400, request=REQ), body=None), "LLM_FAILED"),
    ],
)
async def test_sdk_errors_map_to_hebrew_codes(error: Exception, code: str) -> None:
    with pytest.raises(AppError) as exc:
        await _call(ClaudeClient(_settings(), sdk=FakeSDK(error)))
    assert exc.value.code == code
    assert "bad key" not in exc.value.message
