from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import (
    AccountStatus,
    DietType,
    Difficulty,
    Equipment,
    FoodSource,
    JobStatus,
    Mechanic,
    PaymentStatus,
    SubscriptionStatus,
    TrackingType,
    UserRole,
)

# --- Metrics ----------------------------------------------------------------------------------


class Overview(BaseModel):
    users_total: int
    users_verified: int
    new_users_7d: int
    new_users_30d: int
    active_1d: int = Field(description="People who logged food, a workout, a weigh-in or used AI.")
    active_7d: int
    active_30d: int
    premium_active: int
    conversion_pct: float = Field(description="Active Premium as a share of verified accounts.")
    mrr_minor: int = Field(
        description="Monthly recurring revenue, yearly plans spread over 12 months."
    )
    revenue_30d_minor: int
    currency: str = "INR"
    food_logs_7d: int
    workouts_7d: int
    scans_7d: int
    coach_messages_7d: int
    ai_cost_30d_usd: float


Metric = Literal["signups", "active_users", "food_logs", "workouts", "scans", "revenue"]


class TimePoint(BaseModel):
    date: date
    value: float


class TimeSeries(BaseModel):
    metric: Metric
    points: list[TimePoint]


# --- Users ------------------------------------------------------------------------------------


class AdminUserRow(BaseModel):
    id: UUID
    email: str
    name: str | None
    role: UserRole
    status: AccountStatus
    email_verified: bool
    is_premium: bool
    created_at: datetime
    last_login_at: datetime | None


class AdminUserDetail(AdminUserRow):
    onboarded: bool
    goal: str | None
    diet: str | None
    food_logs: int
    workouts: int
    weigh_ins: int
    scans: int
    coach_messages: int
    active_sessions: int
    subscription_status: SubscriptionStatus | None
    subscription_plan: str | None
    subscription_period_end: datetime | None


class AdminUserUpdate(BaseModel):
    status: Literal[AccountStatus.ACTIVE, AccountStatus.SUSPENDED] | None = None
    role: UserRole | None = None
    current_password: str | None = Field(
        default=None, description="Your own password; required to change someone's role."
    )
    reason: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _something(self) -> Self:
        if self.status is None and self.role is None:
            raise ValueError("Change the status or the role.")
        return self


# --- Foods ------------------------------------------------------------------------------------


class AdminServing(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    grams: Decimal = Field(gt=0, le=5000)
    is_default: bool = False


class AdminFoodRow(BaseModel):
    id: UUID
    name: str
    aliases: list[str]
    category: str | None
    diet_type: DietType
    calories_per_100: float
    protein_per_100: float
    carbs_per_100: float
    fat_per_100: float
    source: FoodSource
    verified: bool
    is_active: bool
    servings: int


class AdminFoodDetail(AdminFoodRow):
    category_slug: str | None
    cuisine: str | None
    fiber_per_100: float | None
    sugar_per_100: float | None
    sodium_mg_per_100: float | None
    source_ref: str | None
    source_description: str | None
    serving_list: list[AdminServing]
    nutrients_editable: bool = Field(
        description="Nutrients of foods from external datasets are locked to keep their provenance."
    )


class _FoodFields(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    aliases: list[str] = Field(default_factory=list, max_length=20)
    category_slug: str | None = None
    cuisine: str | None = Field(default=None, max_length=50)
    diet_type: DietType

    @field_validator("aliases")
    @classmethod
    def _clean(cls, value: list[str]) -> list[str]:
        out: list[str] = []
        for raw in value:
            alias = " ".join(raw.split()).lower()[:80]
            if alias and alias not in out:
                out.append(alias)
        return out


class _Nutrients(BaseModel):
    calories_per_100: Decimal = Field(ge=0, le=900)
    protein_per_100: Decimal = Field(ge=0, le=100)
    carbs_per_100: Decimal = Field(ge=0, le=100)
    fat_per_100: Decimal = Field(ge=0, le=100)
    fiber_per_100: Decimal | None = Field(default=None, ge=0, le=100)
    sugar_per_100: Decimal | None = Field(default=None, ge=0, le=100)
    sodium_mg_per_100: Decimal | None = Field(default=None, ge=0, le=40000)

    @model_validator(mode="after")
    def _plausible(self) -> Self:
        if self.protein_per_100 + self.carbs_per_100 + self.fat_per_100 > 100:
            raise ValueError("Protein, carbs and fat can't add up to more than 100 g per 100 g.")
        estimate = 4 * self.protein_per_100 + 4 * self.carbs_per_100 + 9 * self.fat_per_100
        # Fibre, alcohol and rounding explain small gaps; a big one is almost always a typo.
        if abs(estimate - self.calories_per_100) > max(
            Decimal(40), self.calories_per_100 * Decimal("0.25")
        ):
            raise ValueError(
                f"Calories ({self.calories_per_100}) don't match the macros "
                f"(about {estimate:.0f} kcal). Check the values."
            )
        return self


class AdminFoodCreate(_FoodFields, _Nutrients):
    servings: list[AdminServing] = Field(default_factory=list, max_length=10)
    source_description: str | None = Field(default=None, max_length=300)
    verified: bool = False


class AdminFoodUpdate(BaseModel):
    """Only the fields sent change. Nutrient changes are refused for dataset foods."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    aliases: list[str] | None = None
    category_slug: str | None = None
    cuisine: str | None = None
    diet_type: DietType | None = None
    is_active: bool | None = None
    calories_per_100: Decimal | None = Field(default=None, ge=0, le=900)
    protein_per_100: Decimal | None = Field(default=None, ge=0, le=100)
    carbs_per_100: Decimal | None = Field(default=None, ge=0, le=100)
    fat_per_100: Decimal | None = Field(default=None, ge=0, le=100)
    fiber_per_100: Decimal | None = Field(default=None, ge=0, le=100)
    sugar_per_100: Decimal | None = Field(default=None, ge=0, le=100)
    sodium_mg_per_100: Decimal | None = Field(default=None, ge=0, le=40000)
    servings: list[AdminServing] | None = Field(default=None, max_length=10)


class ImportRowResult(BaseModel):
    row: int
    name: str | None
    action: Literal["create", "update", "error"]
    errors: list[str] = []


class ImportResult(BaseModel):
    dry_run: bool
    created: int
    updated: int
    errors: int
    rows: list[ImportRowResult]


# --- Exercises --------------------------------------------------------------------------------


class AdminExerciseRow(BaseModel):
    id: UUID
    slug: str
    name: str
    primary_muscle: str
    equipment: Equipment
    difficulty: Difficulty
    is_active: bool
    is_custom: bool


class AdminExerciseIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    aliases: list[str] = Field(default_factory=list, max_length=20)
    description: str = Field(default="", max_length=2000)
    primary_muscle_slug: str
    equipment: Equipment
    difficulty: Difficulty
    mechanic: Mechanic
    tracking_type: TrackingType
    instructions: list[str] = Field(default_factory=list, max_length=15)
    safety_notes: str | None = Field(default=None, max_length=1000)
    video_url: str | None = Field(default=None, max_length=300, pattern=r"^https://")


class AdminExerciseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    aliases: list[str] | None = None
    description: str | None = Field(default=None, max_length=2000)
    difficulty: Difficulty | None = None
    instructions: list[str] | None = Field(default=None, max_length=15)
    safety_notes: str | None = Field(default=None, max_length=1000)
    video_url: str | None = Field(default=None, max_length=300, pattern=r"^https://")
    is_active: bool | None = None


# --- Meal plans and content -------------------------------------------------------------------


class AdminMealPlanRow(BaseModel):
    slug: str
    name: str
    diet_type: DietType
    target_calories: int
    is_premium: bool
    is_published: bool
    followers: int


class AdminMealPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, min_length=10, max_length=500)
    is_premium: bool | None = None
    is_published: bool | None = None


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=2, max_length=100)
    body: str = Field(min_length=2, max_length=500)
    link_href: str | None = Field(
        default=None, max_length=200, pattern=r"^(/[^/\s][^\s]*|https://\S+)$"
    )
    link_label: str | None = Field(default=None, max_length=40)
    starts_on: date | None = None
    ends_on: date | None = None
    is_published: bool = False

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("The end date must be on or after the start date.")
        if bool(self.link_href) != bool(self.link_label):
            raise ValueError("Give both a link and its label, or neither.")
        return self


class AnnouncementOut(AnnouncementIn):
    id: UUID
    created_at: datetime
    updated_at: datetime


# --- Billing views and ops --------------------------------------------------------------------


class AdminPaymentRow(BaseModel):
    id: UUID
    user_email: str | None
    amount_minor: int
    currency: str
    status: PaymentStatus
    method: str | None
    provider: str
    provider_payment_id: str
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime


class AdminSubscriptionRow(BaseModel):
    id: UUID
    user_email: str | None
    plan: str
    status: SubscriptionStatus
    provider: str
    provider_subscription_id: str
    current_period_end: datetime | None
    cancel_at_period_end: bool
    created_at: datetime


class AdminPaymentEventRow(BaseModel):
    id: UUID
    provider: str
    provider_event_id: str
    event_type: str
    received_at: datetime
    processed_at: datetime | None
    processing_error: str | None


class AuditRow(BaseModel):
    id: int
    action: str
    actor_email: str | None
    target_type: str | None
    target_id: str | None
    ip: str | None
    metadata: dict[str, Any]
    created_at: datetime


class HealthCheck(BaseModel):
    name: str
    status: Literal["ok", "degraded", "down", "info"]
    detail: str
    latency_ms: int | None = None


class SystemHealth(BaseModel):
    status: Literal["ok", "degraded", "down"]
    checks: list[HealthCheck]
    counts_24h: dict[str, int]
    jobs: dict[str, int]
    report_status: dict[JobStatus, int] = {}
