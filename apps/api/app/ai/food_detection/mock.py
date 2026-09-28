"""Deterministic stand-in for a vision model. Its labels still go through the real matcher and
the real food database, so everything downstream is exercised; the UI labels results as demo."""

import hashlib

from app.ai.food_detection.base import DetectedFood, RecognitionHints, RecognitionResult

# A few common Indian plates. The image bytes pick one, so the same photo always gives the same
# answer (useful for tests), and different photos give different plates.
PLATES: list[list[DetectedFood]] = [
    [
        DetectedFood(
            label="idli", confidence=0.92, estimated_grams=120, household_measure="3 pieces"
        ),
        DetectedFood(
            label="sambar", confidence=0.84, estimated_grams=150, household_measure="1 katori"
        ),
        DetectedFood(
            label="coconut chutney",
            confidence=0.61,
            estimated_grams=40,
            household_measure="2 tablespoons",
        ),
    ],
    [
        DetectedFood(
            label="chapati", confidence=0.9, estimated_grams=80, household_measure="2 pieces"
        ),
        DetectedFood(
            label="dal tadka",
            confidence=0.78,
            estimated_grams=150,
            household_measure="1 katori",
            notes="Tempering may add ghee or oil",
        ),
        DetectedFood(
            label="curd", confidence=0.42, estimated_grams=100, household_measure="1 katori"
        ),
    ],
    [
        DetectedFood(
            label="chicken biryani",
            confidence=0.88,
            estimated_grams=300,
            household_measure="1 plate",
            notes="Rice may be cooked with ghee",
        ),
        DetectedFood(label="onion raita", confidence=0.55, estimated_grams=80),
    ],
]


class MockFoodRecognitionProvider:
    name = "mock"
    model = "mock-vision-1"

    async def recognize(self, image: bytes, *, hints: RecognitionHints) -> RecognitionResult:
        plate = PLATES[hashlib.sha256(image).digest()[0] % len(PLATES)]
        return RecognitionResult(
            provider=self.name,
            model=self.model,
            is_food_image=True,
            items=plate,
            raw={"mock": True, "plate": [i.label for i in plate]},
        )
