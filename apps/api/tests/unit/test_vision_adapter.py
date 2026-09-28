"""Contract tests for the Claude vision adapter: requests are checked and responses replayed
through a mock HTTP transport. No live API calls."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from app.ai.common import FALLBACK_BETA, ProviderError
from app.ai.food_detection.anthropic_vision import AnthropicFoodRecognitionProvider
from app.ai.food_detection.base import RecognitionHints

FIXTURE = json.loads(
    (Path(__file__).parents[1] / "fixtures/anthropic/vision_thali.json").read_text()
)


def provider_with(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> AnthropicFoodRecognitionProvider:
    client = anthropic.AsyncAnthropic(
        api_key="test-key",
        max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)),
    )
    return AnthropicFoodRecognitionProvider(
        client, model="claude-opus-5", effort="medium", timeout_s=30
    )


def message(text: str, stop_reason: str = "end_turn") -> dict[str, Any]:
    return {**FIXTURE, "content": [{"type": "text", "text": text}], "stop_reason": stop_reason}


async def test_request_shape_and_parsing() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=FIXTURE)

    result = await provider_with(handler).recognize(
        b"\xff\xd8jpeg", hints=RecognitionHints(diet="vegetarian")
    )

    body = json.loads(seen[0].content)
    assert FALLBACK_BETA in seen[0].headers["anthropic-beta"]
    assert body["model"] == "claude-opus-5"
    assert body["fallbacks"] == "default"
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    content = body["messages"][0]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/jpeg"
    assert "vegetarian" in content[1]["text"]
    assert "Never give calories" in body["system"]

    assert result.provider == "anthropic" and result.is_food_image
    assert [i.label for i in result.items] == ["Masala dosa", "sambar"]
    assert result.items[1].confidence == 1.0  # clipped into range
    assert (result.usage.input_tokens, result.usage.output_tokens) == (1650, 210)


async def test_unparseable_output_is_retried_once_then_fails() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return httpx2.Response(200, json=message("not json"))

    with pytest.raises(ProviderError) as err:
        await provider_with(handler).recognize(b"x", hints=RecognitionHints())
    assert err.value.code == "AI_PARSE_ERROR" and calls == 2


async def test_refusal_and_api_errors_become_provider_errors() -> None:
    refused = provider_with(lambda r: httpx2.Response(200, json=message("", "refusal")))
    with pytest.raises(ProviderError) as err:
        await refused.recognize(b"x", hints=RecognitionHints())
    assert err.value.code == "AI_REFUSED"

    overloaded = provider_with(
        lambda r: httpx2.Response(
            529, json={"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}
        )
    )
    with pytest.raises(ProviderError) as err:
        await overloaded.recognize(b"x", hints=RecognitionHints())
    assert err.value.code == "PROVIDER_UNAVAILABLE"
