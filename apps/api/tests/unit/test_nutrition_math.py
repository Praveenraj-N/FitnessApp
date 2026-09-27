from decimal import Decimal

from app.services.nutrition_math import per_100_from_serving, scale_per_100, search_text_for


def test_scales_per_100g_values_to_portion() -> None:
    # USDA FNDDS idli per 100 g: 128 kcal, 6.36 g protein, 24.98 g carbs, 0.35 g fat.
    # 1 piece = 38 g.
    n = scale_per_100(
        Decimal(38),
        calories=Decimal("128"),
        protein=Decimal("6.36"),
        carbs=Decimal("24.98"),
        fat=Decimal("0.35"),
        fiber=Decimal("5.8"),
        sugar=None,
        sodium_mg=Decimal("252"),
    )
    assert n.calories == Decimal("48.6")
    assert n.protein_g == Decimal("2.4")
    assert n.carbs_g == Decimal("9.5")
    assert n.fat_g == Decimal("0.1")
    assert n.fiber_g == Decimal("2.2")
    assert n.sugar_g is None  # unknown stays unknown, never 0
    assert n.sodium_mg == Decimal("95.8")


def test_zero_grams_is_zero() -> None:
    n = scale_per_100(
        Decimal(0),
        calories=Decimal(100),
        protein=Decimal(1),
        carbs=Decimal(1),
        fat=Decimal(1),
        fiber=None,
        sugar=None,
        sodium_mg=None,
    )
    assert n.calories == 0


def test_label_values_convert_to_per_100g() -> None:
    # A 30 g bar with 120 kcal is 400 kcal per 100 g.
    assert per_100_from_serving(Decimal(120), Decimal(30)) == Decimal("400.00")
    assert per_100_from_serving(None, Decimal(30)) is None


def test_search_text_includes_aliases_lowercased() -> None:
    assert search_text_for("Idli", ["Idly", "iddli"]) == "idli idly iddli"
