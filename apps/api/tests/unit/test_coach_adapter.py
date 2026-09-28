"""Contract test for the Claude chat adapter: checks the request and replays a server-sent event
stream in the Messages API shape through a mock transport. No live API calls."""

import json
from typing import Any

import anthropic
import httpx2
import pytest

from app.ai.coach.anthropic_llm import AnthropicLLMProvider
from app.ai.coach.llm import TextDelta, ToolSpec, TurnResult
from app.ai.common import FALLBACK_BETA, ProviderError


def sse(events: list[dict[str, Any]]) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def message_start() -> dict[str, Any]:
    return {
        "type": "message_start",
        "message": {
            "id": "msg_fixture_coach",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5",
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {"input_tokens": 2400, "output_tokens": 1},
        },
    }


TOOL_TURN = [
    message_start(),
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "text_delta", "text": "Let me check "},
    },
    {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "text_delta", "text": "your log."},
    },
    {"type": "content_block_stop", "index": 0},
    {
        "type": "content_block_start",
        "index": 1,
        "content_block": {
            "type": "tool_use",
            "id": "toolu_fixture_1",
            "name": "get_recent_meals",
            "input": {},
        },
    },
    {
        "type": "content_block_delta",
        "index": 1,
        "delta": {"type": "input_json_delta", "partial_json": '{"days": '},
    },
    {
        "type": "content_block_delta",
        "index": 1,
        "delta": {"type": "input_json_delta", "partial_json": "3}"},
    },
    {"type": "content_block_stop", "index": 1},
    {
        "type": "message_delta",
        "delta": {"stop_reason": "tool_use", "stop_sequence": None},
        "usage": {"output_tokens": 48},
    },
    {"type": "message_stop"},
]


def provider(handler: Any) -> AnthropicLLMProvider:
    client = anthropic.AsyncAnthropic(
        api_key="test-key",
        max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)),
    )
    return AnthropicLLMProvider(client, model="claude-opus-5", effort="high")


SPEC = ToolSpec(
    "get_recent_meals",
    "Recent meals",
    {"type": "object", "properties": {"days": {"type": "integer"}}},
)


async def test_streams_text_and_returns_the_full_turn() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(
            200, content=sse(TOOL_TURN), headers={"content-type": "text/event-stream"}
        )

    events = [
        e
        async for e in provider(handler).stream(
            system="SYSTEM",
            messages=[{"role": "user", "content": [{"type": "text", "text": "hi"}]}],
            tools=[SPEC],
        )
    ]

    body = json.loads(seen[0].content)
    assert FALLBACK_BETA in seen[0].headers["anthropic-beta"]
    assert body["fallbacks"] == "default" and body["stream"] is True
    assert body["thinking"] == {"type": "adaptive"}
    assert body["output_config"] == {"effort": "high"}
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["tools"][0]["eager_input_streaming"] is True

    deltas = [e.text for e in events if isinstance(e, TextDelta)]
    assert deltas == ["Let me check ", "your log."]
    result = events[-1]
    assert isinstance(result, TurnResult)
    assert result.stop_reason == "tool_use" and result.model == "claude-opus-5"
    assert [(c.name, c.input) for c in result.tool_calls] == [("get_recent_meals", {"days": 3})]
    # The stored content replays as-is on the next request.
    assert result.content[1] == {
        "type": "tool_use",
        "id": "toolu_fixture_1",
        "name": "get_recent_meals",
        "input": {"days": 3},
    }
    assert (result.usage.input_tokens, result.usage.output_tokens) == (2400, 48)


async def test_api_errors_become_provider_errors() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            500, json={"type": "error", "error": {"type": "api_error", "message": "x"}}
        )

    with pytest.raises(ProviderError) as err:
        async for _ in provider(handler).stream(
            system="S", messages=[{"role": "user", "content": "hi"}], tools=[]
        ):
            pass
    assert err.value.code == "PROVIDER_UNAVAILABLE"
