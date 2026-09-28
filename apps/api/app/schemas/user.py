import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from app.models.enums import (
    ActivityLevel,
    DietPreference,
    FitnessGoal,
    GoalSource,
    SexForCalculation,
    UnitSystem,
    UserRole,
)
from app.schemas.common import ORMModel

MIN_AGE_YEARS = 18
MAX_AGE_YEARS = 100
_E164 = re.compile(r"^\+[1-9]\d{7,14}$")

Allergy = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class UserOut(ORMModel):
    id: UUID
    email: str
    name: str | None
    phone: str | None
    role: UserRole
    email_verified: bool
    created_at: datetime


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, description="E.164, e.g. +919876543210. Empty clears.")

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return value
        compact = re.sub(r"[\s()-]", "", value)
        if not _E164.match(compact):
            raise ValueError("Enter the number in international format, e.g. +919876543210.")
        return compact


class ProfileIn(BaseModel):
    date_of_birth: date
    sex_for_calculation: SexForCalculation
    gender_identity: str | None = Field(default=None, max_length=50)
    height_cm: Decimal = Field(ge=50, le=280)
    weight_kg: Decimal = Field(ge=20, le=500)
    activity_level: ActivityLevel
    fitness_goal: FitnessGoal
    diet_preference: DietPreference
    allergies: list[Allergy] = Field(default_factory=list, max_length=30)
    unit_system: UnitSystem = UnitSystem.METRIC
    workout_days_per_week: int = Field(default=3, ge=0, le=7)
    timezone: str = "UTC"

    @field_validator("height_cm", "weight_kg")
    @classmethod
    def _one_decimal(cls, value: Decimal) -> Decimal:
        # Imperial conversions arrive with long decimals; storage keeps 0.1 precision.
        return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str) -> str:
        if value not in _timezones():
            raise ValueError("Unknown timezone. Use an IANA name such as Asia/Kolkata.")
        return value

    @model_validator(mode="after")
    def _age(self) -> Self:
        today = date.today()
        dob = self.date_of_birth
        age = today.year - dob.year - int((today.month, today.day) < (dob.month, dob.day))
        if age < MIN_AGE_YEARS:
            raise ValueError(f"You must be at least {MIN_AGE_YEARS} years old to use FitTrack AI.")
        if age > MAX_AGE_YEARS:
            raise ValueError("Please check your date of birth.")
        return self


class ProfileOut(ORMModel):
    date_of_birth: date
    sex_for_calculation: SexForCalculation
    gender_identity: str | None
    height_cm: Decimal
    weight_kg: Decimal
    activity_level: ActivityLevel
    fitness_goal: FitnessGoal
    diet_preference: DietPreference
    allergies: list[str]
    unit_system: UnitSystem
    workout_days_per_week: int
    timezone: str
    onboarding_completed_at: datetime | None


class GoalOut(ORMModel):
    id: UUID
    goal_type: FitnessGoal
    target_calories: int
    protein_g: Decimal
    carbs_g: Decimal
    fat_g: Decimal
    fiber_g: Decimal
    target_weight_kg: Decimal | None
    source: GoalSource
    effective_from: date


class GoalCreate(BaseModel):
    """`calculated` derives targets from the profile; `manual` uses the values given."""

    source: GoalSource
    goal_type: FitnessGoal | None = Field(default=None, description="Defaults to profile goal.")
    effective_from: date | None = Field(default=None, description="Defaults to today (user tz).")
    target_calories: int | None = Field(default=None, ge=1000, le=10000)
    protein_g: Decimal | None = Field(default=None, ge=0, le=1000)
    carbs_g: Decimal | None = Field(default=None, ge=0, le=2000)
    fat_g: Decimal | None = Field(default=None, ge=0, le=1000)
    fiber_g: Decimal | None = Field(default=None, ge=0, le=200)
    target_weight_kg: Decimal | None = Field(default=None, ge=20, le=500)

    @model_validator(mode="after")
    def _manual_requires_values(self) -> Self:
        if self.source is GoalSource.MANUAL and self.target_calories is None:
            raise ValueError("target_calories is required for a manual goal.")
        return self


class GoalResult(BaseModel):
    goal: GoalOut
    warnings: list[str]


class MeOut(BaseModel):
    user: UserOut
    profile: ProfileOut | None
    current_goal: GoalOut | None
    onboarding_complete: bool


class BmiOut(BaseModel):
    bmi: float
    category: str
    explanation: str


class BmrOut(BaseModel):
    bmr: int
    precise: bool
    explanation: str


class TdeeOut(BaseModel):
    tdee: int
    activity_level: ActivityLevel
    activity_factor: float
    explanation: str


class TargetsOut(BaseModel):
    goal: FitnessGoal
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float
    floor_applied: bool
    warnings: list[str]


class MetricsOut(BaseModel):
    age: int
    bmi: BmiOut
    bmr: BmrOut
    tdee: TdeeOut
    suggested_targets: TargetsOut
    disclaimer: str


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    confirmation: Literal["DELETE"] = Field(description='Type "DELETE" to confirm.')


class DeletionScheduled(BaseModel):
    delete_on: datetime
    message: str


class SessionOut(BaseModel):
    id: UUID
    user_agent: str | None
    ip: str | None
    last_active_at: datetime
    current: bool


_TZ_CACHE: set[str] = set()


def _timezones() -> set[str]:
    if not _TZ_CACHE:
        _TZ_CACHE.update(available_timezones())
    return _TZ_CACHE
