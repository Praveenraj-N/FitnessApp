"""Provider-neutral chat interface. Messages use the content-block format (user/assistant turns
with text, tool_use and tool_result blocks), stored as-is so conversations replay exactly."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.ai.common import Usage

Message = dict[str, Any]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: Any


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass
class TurnResult:
    content: list[dict[str, Any]]
    stop_reason: str
    model: str
    usage: Usage = field(default_factory=Usage)
    tool_calls: list[ToolCall] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(b.get("text", "") for b in self.content if b.get("type") == "text")


LLMEvent = TextDelta | TurnResult


class LLMProvider(Protocol):
    name: str
    model: str

    def stream(
        self, *, system: str, messages: list[Message], tools: list[ToolSpec]
    ) -> AsyncIterator[LLMEvent]:
        """Yields text as it's generated, then exactly one TurnResult."""
        ...
