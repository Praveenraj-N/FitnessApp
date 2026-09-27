from datetime import date

import pytest

from app.models.enums import ActivityLevel, FitnessGoal, SexForCalculation
from app.services import calculations as calc


def test_age_before_and_after_birthday() -> None:
    dob = date(1996, 6, 15)
    assert calc.age_on(dob, date(2026, 6, 14)) == 29
    assert calc.age_on(dob, date(2026, 6, 15)) == 30


@pytest.mark.parametrize(
    ("weight", "height", "expected", "category"),
    [
        (70, 175, 22.9, "normal"),
        (50, 175, 16.3, "underweight"),
        (80, 175, 26.1, "overweight"),
        (100, 175, 32.7, "obese"),
    ],
)
def test_bmi(weight: float, height: float, expected: float, category: str) -> None:
    result = calc.bmi(weight, height)
    assert result.bmi == expected
    assert result.category == category
    assert "not a complete measure of health" in result.explanation


def test_bmr_mifflin_st_jeor_by_sex() -> None:
    # 10*70 + 6.25*175 - 5*30 = 1643.75, then the sex constant
    male = calc.bmr_mifflin_st_jeor(70, 175, 30, SexForCalculation.MALE)
    female = calc.bmr_mifflin_st_jeor(70, 175, 30, SexForCalculation.FEMALE)
    unspecified = calc.bmr_mifflin_st_jeor(70, 175, 30, SexForCalculation.UNSPECIFIED)
    assert (male.bmr, female.bmr, unspecified.bmr) == (1649, 1483, 1566)
    assert male.precise and female.precise
    assert not unspecified.precise
    assert "less precise" in unspecified.explanation


def test_tdee_activity_factors() -> None:
    assert calc.tdee(1649, ActivityLevel.SEDENTARY) == 1979
    assert calc.tdee(1649, ActivityLevel.MODERATE) == 2556
    assert calc.tdee(1649, ActivityLevel.EXTRA_ACTIVE) == 3133


def test_weight_loss_targets() -> None:
    targets = calc.suggested_targets(2556, 1649, FitnessGoal.WEIGHT_LOSS, 70)
    assert targets.calories == 2045  # 20% deficit
    assert targets.protein_g == 126  # 1.8 g/kg
    assert targets.fat_g == 57  # 25% of kcal
    assert targets.carbs_g == 257  # remainder
    assert targets.fiber_g == 29  # 14 g / 1000 kcal
    assert not targets.floor_applied
    assert targets.warnings == []


def test_macro_calories_add_up_to_target() -> None:
    targets = calc.suggested_targets(2800, 1750, FitnessGoal.MUSCLE_GAIN, 80)
    kcal = targets.protein_g * 4 + targets.carbs_g * 4 + targets.fat_g * 9
    assert abs(kcal - targets.calories) <= 10  # rounding only


def test_muscle_gain_and_maintenance() -> None:
    assert calc.suggested_targets(2556, 1649, FitnessGoal.MUSCLE_GAIN, 70).calories == 2812
    assert calc.suggested_targets(2556, 1649, FitnessGoal.MAINTENANCE, 70).calories == 2556
    assert calc.suggested_targets(2556, 1649, FitnessGoal.GENERAL_FITNESS, 70).calories == 2556


def test_deficit_never_goes_below_safety_floor() -> None:
    bmr = calc.bmr_mifflin_st_jeor(45, 150, 60, SexForCalculation.FEMALE).bmr
    tdee = calc.tdee(bmr, ActivityLevel.SEDENTARY)
    targets = calc.suggested_targets(tdee, bmr, FitnessGoal.WEIGHT_LOSS, 45)
    assert targets.calories == 1200
    assert targets.floor_applied
    assert targets.warnings


def test_floor_uses_bmr_when_above_1200() -> None:
    targets = calc.suggested_targets(1900, 1700, FitnessGoal.WEIGHT_LOSS, 90)
    assert targets.calories == 1700


def test_carbs_never_negative() -> None:
    targets = calc.targets_for_calories(1000, FitnessGoal.MUSCLE_GAIN, 200)
    assert targets.carbs_g == 0


def test_manual_target_warnings() -> None:
    assert calc.manual_target_warnings(1100, 1500)
    assert calc.manual_target_warnings(1600, 1500) == []
    assert calc.manual_target_warnings(1100, None)
