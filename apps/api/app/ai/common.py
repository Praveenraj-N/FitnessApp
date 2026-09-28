"""Shared pieces for model providers: usage accounting and provider errors."""

from dataclasses import dataclass

# USD per million tokens (input, output). Unknown models are costed at zero and logged as such.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-opus-5": (5.0, 25.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-4-5": (1.0, 5.0),
}

# Server-side refusal fallback: Anthropic picks the substitute model by refusal category.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens
        )


def cost_micro_usd(model: str, usage: Usage) -> int:
    price_in, price_out = PRICES_PER_MTOK.get(model, (0.0, 0.0))
    return round(usage.input_tokens * price_in + usage.output_tokens * price_out)


class ProviderError(Exception):
    """A model call failed in a way the user should hear about (never a stack trace)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
