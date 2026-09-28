"""Claude vision adapter. The model returns food names and portion estimates only, as JSON that
matches a fixed schema; it is never asked for calories or macros."""

import base64
import json
import time
from typing import Any

import anthropic
import structlog
from anthropic.types.beta import BetaMessage, BetaMessageParam, BetaOutputConfigParam
from pydantic import BaseModel, ValidationError

from app.ai.common import FALLBACK_BETA, ProviderError, Usage
from app.ai.food_detection.base import DetectedFood, RecognitionHints, RecognitionResult

logger = structlog.get_logger(__name__)

SYSTEM_PROMPT = """You identify foods in a meal photo for a nutrition diary used mostly in India.

For each distinct food or drink you can see, give:
- label: the common name a person in India would use (for example "idli", "sambar", "masala dosa", \
"chicken biryani", "dal", "chapati", "curd"). Name the dish, not its ingredients, unless the \
ingredients are served separately.
- confidence: how sure you are of the label, from 0 to 1.
- estimated_grams: your best estimate of the edible weight shown, using the plate, bowl, katori, \
glass or hand for scale.
- household_measure: the same portion in Indian household terms where natural ("2 pieces", \
"1 katori", "1 glass", "1 plate").
- notes: anything that changes nutrition but is hard to see, such as frying, ghee, oil, butter, \
cream or sugar. Leave empty otherwise.

Rules:
- Only list what is visible. Don't guess hidden sides.
- Never give calories or nutrients; the app looks those up.
- Set is_food_image to false and return no items if the photo doesn't show food or drink."""

OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_food_image": {"type": "boolean"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "confidence": {"type": "number"},
                    "estimated_grams": {"type": ["number", "null"]},
                    "household_measure": {"type": ["string", "null"]},
                    "notes": {"type": ["string", "null"]},
                },
                "required": [
                    "label",
                    "confidence",
                    "estimated_grams",
                    "household_measure",
                    "notes",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["is_food_image", "items"],
    "additionalProperties": False,
}

MAX_ITEMS = 12


class _Payload(BaseModel):
    is_food_image: bool
    items: list[DetectedFood]


def _clip(item: dict[str, Any]) -> dict[str, Any]:
    """Keeps model text within our column sizes and confidence between 0 and 1."""
    out = dict(item)
    for key, limit in (("label", 120), ("household_measure", 120), ("notes", 300)):
        if isinstance(out.get(key), str):
            out[key] = out[key].strip()[:limit] or None
    if isinstance(out.get("confidence"), int | float):
        out["confidence"] = min(max(float(out["confidence"]), 0.0), 1.0)
    return out


def parse_payload(text: str) -> _Payload:
    data = json.loads(text)
    data["items"] = [_clip(i) for i in data.get("items", [])[:MAX_ITEMS] if i.get("label")]
    return _Payload.model_validate(data)


class AnthropicFoodRecognitionProvider:
    name = "anthropic"

    def __init__(
        self,
        client: anthropic.AsyncAnthropic,
        *,
        model: str,
        effort: str,
        timeout_s: float,
    ) -> None:
        self._client = client
        self.model = model
        self._effort = effort
        self._timeout_s = timeout_s

    async def _call(self, image_b64: str, hints: RecognitionHints) -> BetaMessage:
        hint = f"The person eats {hints.diet.replace('_', '-')} food. " if hints.diet else ""
        output_config: BetaOutputConfigParam = {
            "effort": self._effort,  # type: ignore[typeddict-item]
            "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
        }
        messages: list[BetaMessageParam] = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64},
                    },
                    {
                        "type": "text",
                        "text": f"{hint}Region: {hints.region}. List the foods in this photo.",
                    },
                ],
            }
        ]
        return await self._client.with_options(timeout=self._timeout_s).beta.messages.create(
            model=self.model,
            max_tokens=8000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            system=SYSTEM_PROMPT,
            output_config=output_config,
            messages=messages,
        )

    async def recognize(self, image: bytes, *, hints: RecognitionHints) -> RecognitionResult:
        image_b64 = base64.standard_b64encode(image).decode("ascii")
        usage = Usage()
        started = time.monotonic()
        # One retry for output that doesn't parse; API errors are already retried by the SDK.
        for attempt in range(2):
            try:
                response = await self._call(image_b64, hints)
            except anthropic.RateLimitError as exc:
                raise ProviderError(
                    "PROVIDER_UNAVAILABLE", "Food scanning is busy. Try again in a minute."
                ) from exc
            except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
                logger.warning("vision_call_failed", error=type(exc).__name__)
                raise ProviderError(
                    "PROVIDER_UNAVAILABLE",
                    "Food scanning isn't available right now. Try again soon.",
                ) from exc
            usage = usage + Usage(response.usage.input_tokens, response.usage.output_tokens)
            if response.stop_reason == "refusal":
                raise ProviderError(
                    "AI_REFUSED", "This photo couldn't be analysed. Try another photo."
                )
            text = next((b.text for b in response.content if b.type == "text"), "")
            try:
                payload = parse_payload(text)
            except (json.JSONDecodeError, ValidationError, TypeError, AttributeError):
                logger.warning(
                    "vision_parse_failed", attempt=attempt, stop_reason=response.stop_reason
                )
                continue
            logger.info(
                "vision_call",
                model=response.model,
                items=len(payload.items),
                latency_ms=int((time.monotonic() - started) * 1000),
            )
            return RecognitionResult(
                provider=self.name,
                model=response.model,
                is_food_image=payload.is_food_image,
                items=payload.items,
                usage=usage,
                raw={"response": json.loads(text), "request_id": response._request_id},
            )
        raise ProviderError("AI_PARSE_ERROR", "The photo analysis came back unreadable. Try again.")
