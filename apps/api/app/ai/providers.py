"""Provider selection by configuration. Swapping models or vendors never touches the services."""

from functools import lru_cache

import anthropic

from app.ai.coach.anthropic_llm import AnthropicLLMProvider
from app.ai.coach.llm import LLMProvider
from app.ai.coach.mock_llm import MockLLMProvider
from app.ai.food_detection.anthropic_vision import AnthropicFoodRecognitionProvider
from app.ai.food_detection.base import FoodRecognitionProvider
from app.ai.food_detection.mock import MockFoodRecognitionProvider
from app.core.config import AIProvider, get_settings


@lru_cache
def _anthropic_client() -> anthropic.AsyncAnthropic:
    settings = get_settings()
    # Keys created outside a workspace must name one on every request.
    headers = (
        {"anthropic-workspace-id": settings.anthropic_workspace_id}
        if settings.anthropic_workspace_id
        else None
    )
    return anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key, max_retries=2, default_headers=headers
    )


@lru_cache
def get_vision_provider() -> FoodRecognitionProvider:
    settings = get_settings()
    if settings.ai_vision_provider is AIProvider.ANTHROPIC:
        return AnthropicFoodRecognitionProvider(
            _anthropic_client(),
            model=settings.ai_vision_model,
            effort=settings.ai_vision_effort,
            timeout_s=settings.ai_vision_timeout_s,
        )
    return MockFoodRecognitionProvider()


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.ai_llm_provider is AIProvider.ANTHROPIC:
        return AnthropicLLMProvider(
            _anthropic_client(), model=settings.ai_coach_model, effort=settings.ai_coach_effort
        )
    return MockLLMProvider()
