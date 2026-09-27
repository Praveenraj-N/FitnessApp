"""Nutrient scaling. Pure functions: per-100 g values x grams eaten."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_HUNDRED = Decimal(100)
_ONE_DP = Decimal("0.1")


@dataclass(frozen=True)
class Nutrients:
    calories: Decimal
    protein_g: Decimal
    carbs_g: Decimal
    fat_g: Decimal
    fiber_g: Decimal | None
    sugar_g: Decimal | None
    sodium_mg: Decimal | None


def _scale(per_100: Decimal | None, grams: Decimal) -> Decimal | None:
    if per_100 is None:
        return None
    return (per_100 * grams / _HUNDRED).quantize(_ONE_DP, rounding=ROUND_HALF_UP)


def scale_per_100(
    grams: Decimal,
    *,
    calories: Decimal,
    protein: Decimal,
    carbs: Decimal,
    fat: Decimal,
    fiber: Decimal | None,
    sugar: Decimal | None,
    sodium_mg: Decimal | None,
) -> Nutrients:
    return Nutrients(
        calories=_scale(calories, grams) or Decimal(0),
        protein_g=_scale(protein, grams) or Decimal(0),
        carbs_g=_scale(carbs, grams) or Decimal(0),
        fat_g=_scale(fat, grams) or Decimal(0),
        fiber_g=_scale(fiber, grams),
        sugar_g=_scale(sugar, grams),
        sodium_mg=_scale(sodium_mg, grams),
    )


def per_100_from_serving(value: Decimal | None, serving_grams: Decimal) -> Decimal | None:
    """Converts a per-serving value (from a food label) to per 100 g."""
    if value is None:
        return None
    return (value * _HUNDRED / serving_grams).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def search_text_for(name: str, aliases: list[str]) -> str:
    return " ".join([name, *aliases]).lower()
