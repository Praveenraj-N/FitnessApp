"""Portion guard rails: model gram estimates are clamped to a sane range."""

from decimal import Decimal

from app.models.nutrition import FoodItem

MIN_GRAMS = Decimal(5)
MAX_GRAMS = Decimal(1500)


def clamp_grams(grams: float | Decimal) -> Decimal:
    value = Decimal(str(grams))
    return min(max(value, MIN_GRAMS), MAX_GRAMS).quantize(Decimal("0.1"))


def default_grams(food: FoodItem | None) -> Decimal:
    """Used when the model gave no estimate: the food's default serving, else 100 g."""
    if food is not None:
        servings = sorted(food.servings, key=lambda s: (not s.is_default, s.sort_order))
        if servings:
            return clamp_grams(servings[0].grams)
    return Decimal(100)
