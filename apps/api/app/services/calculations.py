"""Body-metric and nutrition-target estimates. Pure functions, no I/O.

Every value here is an *estimate* for general fitness tracking, not a medical assessment.
Formulas and constants are documented in docs/ARCHITECTURE.md §8.
"""

from dataclasses import dataclass
from datetime import date

from app.models.enums import ActivityLevel, FitnessGoal, SexForCalculation

KCAL_PER_G_PROTEIN = 4
KCAL_PER_G_CARBS = 4
KCAL_PER_G_FAT = 9
MIN_CALORIE_TARGET = 1200

ACTIVITY_FACTORS: dict[ActivityLevel, float] = {
    ActivityLevel.SEDENTARY: 1.2,
    ActivityLevel.LIGHT: 1.375,
    ActivityLevel.MODERATE: 1.55,
    ActivityLevel.VERY_ACTIVE: 1.725,
    ActivityLevel.EXTRA_ACTIVE: 1.9,
}

GOAL_CALORIE_MULTIPLIERS: dict[FitnessGoal, float] = {
    FitnessGoal.WEIGHT_LOSS: 0.80,
    FitnessGoal.MAINTENANCE: 1.0,
    FitnessGoal.MUSCLE_GAIN: 1.10,
    FitnessGoal.GENERAL_FITNESS: 1.0,
}

PROTEIN_G_PER_KG: dict[FitnessGoal, float] = {
    FitnessGoal.WEIGHT_LOSS: 1.8,
    FitnessGoal.MAINTENANCE: 1.4,
    FitnessGoal.MUSCLE_GAIN: 1.8,
    FitnessGoal.GENERAL_FITNESS: 1.4,
}

FAT_SHARE_OF_CALORIES = 0.25
FIBER_G_PER_1000_KCAL = 14  # US Dietary Guidelines reference

_MIFFLIN_SEX_CONSTANT: dict[SexForCalculation, float] = {
    SexForCalculation.MALE: 5,
    SexForCalculation.FEMALE: -161,
    SexForCalculation.UNSPECIFIED: -78,  # midpoint of the two published constants
}


def age_on(date_of_birth: date, on: date) -> int:
    before_birthday = (on.month, on.day) < (date_of_birth.month, date_of_birth.day)
    return on.year - date_of_birth.year - int(before_birthday)


@dataclass(frozen=True)
class BmiResult:
    bmi: float
    category: str
    explanation: str


def bmi(weight_kg: float, height_cm: float) -> BmiResult:
    height_m = height_cm / 100
    value = round(weight_kg / (height_m * height_m), 1)
    if value < 18.5:
        category = "underweight"
    elif value < 25:
        category = "normal"
    elif value < 30:
        category = "overweight"
    else:
        category = "obese"
    explanation = (
        "BMI is weight divided by height squared. It is a rough screening number: it does not "
        "account for muscle mass, body composition, age or ethnicity, so it is not a complete "
        "measure of health. For South Asian adults, health organisations often use lower "
        "cut-offs (23 for overweight, 27.5 for obese)."
    )
    return BmiResult(value, category, explanation)


@dataclass(frozen=True)
class BmrResult:
    bmr: int
    precise: bool
    explanation: str


def bmr_mifflin_st_jeor(
    weight_kg: float, height_cm: float, age: int, sex: SexForCalculation
) -> BmrResult:
    value = 10 * weight_kg + 6.25 * height_cm - 5 * age + _MIFFLIN_SEX_CONSTANT[sex]
    precise = sex is not SexForCalculation.UNSPECIFIED
    explanation = (
        "Estimated Basal Metabolic Rate (Mifflin-St Jeor): the energy your body uses at "
        "complete rest. Individual metabolism can differ from this estimate by 10% or more."
    )
    if not precise:
        explanation += (
            " Because sex for calculation wasn't specified, an average of the male and female "
            "formulas was used, which makes this estimate less precise."
        )
    return BmrResult(round(value), precise, explanation)


def tdee(bmr_kcal: float, activity: ActivityLevel) -> int:
    return round(bmr_kcal * ACTIVITY_FACTORS[activity])


@dataclass(frozen=True)
class NutritionTargets:
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float
    floor_applied: bool
    warnings: list[str]


def calorie_floor(bmr_kcal: int) -> int:
    return max(bmr_kcal, MIN_CALORIE_TARGET)


def suggested_targets(
    tdee_kcal: int, bmr_kcal: int, goal: FitnessGoal, weight_kg: float
) -> NutritionTargets:
    raw = round(tdee_kcal * GOAL_CALORIE_MULTIPLIERS[goal])
    floor = calorie_floor(bmr_kcal)
    calories = max(raw, floor)
    warnings: list[str] = []
    if calories != raw:
        warnings.append(
            f"The suggested deficit would go below {floor} kcal, so the target was raised to a "
            "safer minimum. Consider speaking with a registered dietitian for a personalised plan."
        )
    return targets_for_calories(
        calories, goal, weight_kg, floor_applied=calories != raw, warnings=warnings
    )


def targets_for_calories(
    calories: int,
    goal: FitnessGoal,
    weight_kg: float,
    *,
    floor_applied: bool = False,
    warnings: list[str] | None = None,
) -> NutritionTargets:
    protein_g = round(PROTEIN_G_PER_KG[goal] * weight_kg)
    fat_g = round(calories * FAT_SHARE_OF_CALORIES / KCAL_PER_G_FAT)
    remaining = calories - protein_g * KCAL_PER_G_PROTEIN - fat_g * KCAL_PER_G_FAT
    carbs_g = max(0, round(remaining / KCAL_PER_G_CARBS))
    fiber_g = round(calories / 1000 * FIBER_G_PER_1000_KCAL)
    return NutritionTargets(
        calories=calories,
        protein_g=float(protein_g),
        carbs_g=float(carbs_g),
        fat_g=float(fat_g),
        fiber_g=float(fiber_g),
        floor_applied=floor_applied,
        warnings=list(warnings or []),
    )


def manual_target_warnings(calories: int, bmr_kcal: int | None) -> list[str]:
    floor = calorie_floor(bmr_kcal) if bmr_kcal is not None else MIN_CALORIE_TARGET
    if calories < floor:
        return [
            f"This target is below {floor} kcal, which is lower than generally recommended "
            "without professional supervision. Consider speaking with a doctor or dietitian."
        ]
    return []
