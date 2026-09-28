from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import DietType, MealType


class MacroTotals(BaseModel):
    calories: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0


class MealPlanSummary(BaseModel):
    slug: str
    name: str
    description: str
    tags: list[str]
    diet_type: DietType
    days: int
    average: MacroTotals = Field(description="Average day, computed from the food database.")
    is_premium: bool
    locked: bool = Field(description="Premium plan and the person doesn't have Premium.")


class PlanFood(BaseModel):
    id: UUID
    name: str


class MealPlanItemOut(BaseModel):
    id: UUID
    meal_type: MealType
    food: PlanFood
    serving_label: str | None
    quantity: float
    grams: float
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    swapped_from: str | None = Field(description="The plan's original food, when swapped.")


class MealPlanDayOut(BaseModel):
    day_index: int
    items: list[MealPlanItemOut]
    totals: MacroTotals


class MealPlanDetail(BaseModel):
    plan: MealPlanSummary
    days: list[MealPlanDayOut]


class FollowingOut(BaseModel):
    id: UUID
    started_on: date
    today_index: int = Field(description="Which plan day today is (0-6).")
    detail: MealPlanDetail


class SubstitutionIn(BaseModel):
    food_id: UUID
    serving_id: UUID | None = None
    quantity: Decimal = Field(gt=0, le=2000, description="Servings, or grams when no serving.")


class LogPlannedMeal(BaseModel):
    day_index: int = Field(ge=0, le=6)
    meal_type: MealType
    log_date: date
