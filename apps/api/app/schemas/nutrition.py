from datetime import date, datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import DietPreference, DietType, FoodSource, LogSource, MealType
from app.schemas.common import ORMModel

MAX_SERVINGS = Decimal(50)
MAX_GRAMS = Decimal(5000)


class CategoryOut(ORMModel):
    id: UUID
    slug: str
    name: str


class ServingOut(ORMModel):
    id: UUID
    label: str
    grams: float
    is_default: bool


class FoodOut(BaseModel):
    """Nutrients are per 100 g."""

    id: UUID
    name: str
    aliases: list[str]
    category: CategoryOut | None
    cuisine: str | None
    diet_type: DietType
    calories_per_100: float
    protein_per_100: float
    carbs_per_100: float
    fat_per_100: float
    fiber_per_100: float | None
    sugar_per_100: float | None
    sodium_mg_per_100: float | None
    source: FoodSource
    source_description: str | None
    verified: bool
    is_custom: bool
    is_favorite: bool
    servings: list[ServingOut]


class FoodPage(BaseModel):
    items: list[FoodOut]
    total: int


class CustomFoodCreate(BaseModel):
    """Values as printed for one serving; stored per 100 g."""

    name: str = Field(min_length=1, max_length=150)
    serving_label: str = Field(default="1 serving", min_length=1, max_length=120)
    serving_grams: Decimal = Field(gt=0, le=2000)
    calories: Decimal = Field(ge=0, le=5000)
    protein_g: Decimal = Field(ge=0, le=500)
    carbs_g: Decimal = Field(ge=0, le=1000)
    fat_g: Decimal = Field(ge=0, le=500)
    fiber_g: Decimal | None = Field(default=None, ge=0, le=200)
    sugar_g: Decimal | None = Field(default=None, ge=0, le=1000)
    sodium_mg: Decimal | None = Field(default=None, ge=0, le=20000)
    diet_type: DietType = DietType.VEG

    @field_validator("name", "serving_label")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Required.")
        return stripped


class FoodLogCreate(BaseModel):
    food_id: UUID
    serving_id: UUID | None = Field(
        default=None, description="A serving of this food; omit to log `quantity` in grams."
    )
    quantity: Decimal = Field(gt=0, description="Number of servings, or grams if no serving.")
    meal_type: MealType
    meal_label: str | None = Field(default=None, max_length=50)
    log_date: date

    @model_validator(mode="after")
    def _quantity_range(self) -> Self:
        limit = MAX_SERVINGS if self.serving_id else MAX_GRAMS
        if self.quantity > limit:
            raise ValueError(
                f"quantity must be at most {limit} {'servings' if self.serving_id else 'g'}."
            )
        return self


class FoodLogUpdate(BaseModel):
    """Only the fields sent are changed. Send `serving_id: null` to switch to grams."""

    serving_id: UUID | None = None
    quantity: Decimal | None = Field(default=None, gt=0, le=MAX_GRAMS)
    meal_type: MealType | None = None
    meal_label: str | None = Field(default=None, max_length=50)
    log_date: date | None = None


class QuickAddCreate(BaseModel):
    name: str = Field(default="Quick add", min_length=1, max_length=150)
    calories: Decimal = Field(gt=0, le=10000)
    protein_g: Decimal = Field(default=Decimal(0), ge=0, le=1000)
    carbs_g: Decimal = Field(default=Decimal(0), ge=0, le=2000)
    fat_g: Decimal = Field(default=Decimal(0), ge=0, le=1000)
    meal_type: MealType
    log_date: date


class FoodLogOut(BaseModel):
    id: UUID
    log_date: date
    meal_type: MealType
    meal_label: str | None
    food_id: UUID | None
    serving_id: UUID | None
    food_name: str
    serving_label: str | None
    quantity: float
    amount_g: float | None
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float | None
    sugar_g: float | None
    sodium_mg: float | None
    source: LogSource
    logged_at: datetime


class NutrientTotals(BaseModel):
    calories: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0
    fiber_g: float = 0
    sugar_g: float = 0
    sodium_mg: float = 0


class Targets(BaseModel):
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float


class MealGroup(BaseModel):
    meal_type: MealType
    entries: list[FoodLogOut]
    totals: NutrientTotals


class DiaryOut(BaseModel):
    date: date
    meals: list[MealGroup]
    totals: NutrientTotals
    targets: Targets | None
    logging_streak: int = Field(description="Consecutive days with at least one entry.")


class CopyRequest(BaseModel):
    from_date: date
    to_date: date
    meal_type: MealType | None = Field(default=None, description="Omit to copy the whole day.")
    to_meal_type: MealType | None = Field(default=None, description="Defaults to the same meal.")


class RecentFood(BaseModel):
    food: FoodOut
    serving_id: UUID | None
    quantity: float
    meal_type: MealType
    last_logged_at: datetime
    times_logged: int


class SavedMealItemIn(BaseModel):
    food_id: UUID
    serving_id: UUID | None = None
    quantity: Decimal = Field(gt=0, le=MAX_GRAMS)


class SavedMealCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    default_meal_type: MealType | None = None
    items: list[SavedMealItemIn] = Field(min_length=1, max_length=30)


class SavedMealFromDiary(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    log_date: date
    meal_type: MealType


class SavedMealItemOut(BaseModel):
    id: UUID
    food_id: UUID
    food_name: str
    serving_id: UUID | None
    serving_label: str | None
    quantity: float
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float


class SavedMealOut(BaseModel):
    id: UUID
    name: str
    default_meal_type: MealType | None
    items: list[SavedMealItemOut]
    totals: NutrientTotals


class SavedMealLog(BaseModel):
    meal_type: MealType
    log_date: date


class DayTotals(BaseModel):
    date: date
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float
    target_calories: float | None
    target_protein_g: float | None


class NutritionAnalytics(BaseModel):
    start: date
    end: date
    days: list[DayTotals]
    days_logged: int
    average: NutrientTotals = Field(description="Averages over days with entries.")
    protein_target_days: int = Field(description="Logged days that reached the protein target.")
    calorie_target_days: int = Field(description="Logged days within ±10% of the calorie target.")
    macro_split: dict[str, float] = Field(description="Share of calories from each macro, %.")


class DietFilter(BaseModel):
    diet: DietPreference | None = None
