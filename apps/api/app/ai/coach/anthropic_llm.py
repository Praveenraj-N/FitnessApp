"""Claude chat adapter: streams text as it's written and returns the full turn (all content
blocks, thinking included) so it can be stored and replayed unchanged."""

from collections.abc import AsyncIterator
from typing import Any

import anthropic
import structlog
from anthropic.types.beta import BetaMessageParam, BetaToolParam

from app.ai.coach.llm import LLMEvent, Message, TextDelta, ToolCall, ToolSpec, TurnResult
from app.ai.common import FALLBACK_BETA, ProviderError, Usage

logger = structlog.get_logger(__name__)


class AnthropicLLMProvider:
    name = "anthropic"

    def __init__(self, client: anthropic.AsyncAnthropic, *, model: str, effort: str) -> None:
        self._client = client
        self.model = model
        self._effort = effort

    def _tools(self, tools: list[ToolSpec]) -> list[BetaToolParam]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.input_schema,
                # Inputs stream as generated; each tool validates its input before running.
                "eager_input_streaming": True,
            }
            for t in tools
        ]

    async def stream(
        self, *, system: str, messages: list[Message], tools: list[ToolSpec]
    ) -> AsyncIterator[LLMEvent]:
        params: list[BetaMessageParam] = messages  # type: ignore[assignment]
        try:
            async with self._client.beta.messages.stream(
                model=self.model,
                max_tokens=16000,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                # The system prompt and tools never change, so they cache across turns.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                tools=self._tools(tools),
                messages=params,
                thinking={"type": "adaptive"},
                output_config={"effort": self._effort},  # type: ignore[arg-type]
                cache_control={"type": "ephemeral"},
            ) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield TextDelta(event.text)
                final = await stream.get_final_message()
        except anthropic.RateLimitError as exc:
            raise ProviderError(
                "PROVIDER_UNAVAILABLE", "The coach is busy. Try again in a minute."
            ) from exc
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
            logger.warning("coach_call_failed", error=type(exc).__name__)
            raise ProviderError(
                "PROVIDER_UNAVAILABLE", "The coach isn't available right now. Try again soon."
            ) from exc

        content: list[dict[str, Any]] = [
            block.model_dump(mode="json", exclude_none=True) for block in final.content
        ]
        calls = [
            ToolCall(block.id, block.name, block.input)
            for block in final.content
            if block.type == "tool_use"
        ]
        yield TurnResult(
            content=content,
            stop_reason=final.stop_reason or "end_turn",
            model=final.model,
            usage=Usage(final.usage.input_tokens, final.usage.output_tokens),
            tool_calls=calls,
        )
