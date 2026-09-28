from typing import Any, Protocol

from pydantic import BaseModel, Field

from app.ai.common import Usage


class DetectedFood(BaseModel):
    label: str = Field(max_length=120, description="Common name, e.g. 'idli', 'sambar'")
    confidence: float = Field(ge=0, le=1)
    estimated_grams: float | None = Field(default=None, ge=0)
    household_measure: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=300)


class RecognitionHints(BaseModel):
    diet: str | None = None
    region: str = "India"


class RecognitionResult(BaseModel):
    provider: str
    model: str
    is_food_image: bool
    items: list[DetectedFood]
    usage: Usage = Usage()
    raw: dict[str, Any] = Field(default_factory=dict)

    model_config = {"arbitrary_types_allowed": True}


class FoodRecognitionProvider(Protocol):
    name: str
    model: str

    async def recognize(self, image: bytes, *, hints: RecognitionHints) -> RecognitionResult: ...
