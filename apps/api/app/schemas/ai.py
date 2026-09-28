from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import MealType, ScanStatus

SCAN_DISCLAIMER = (
    "Nutrition values are estimates. Review the detected foods and serving sizes before saving."
)
HIDDEN_FAT_NOTE = "Cooking oil and ghee are hard to see in photos. Consider adding them."


class FoodBrief(BaseModel):
    id: UUID
    name: str
    calories_per_100: float


class ScanItemOut(BaseModel):
    id: UUID
    position: int
    detected_label: str | None
    confidence: float | None
    low_confidence: bool
    household_measure: str | None
    notes: str | None
    estimated_grams: float | None
    food: FoodBrief | None
    suggestions: list[FoodBrief]
    grams: float | None
    calories: float | None
    protein_g: float | None
    carbs_g: float | None
    fat_g: float | None
    user_added: bool
    user_edited: bool


class ScanTotals(BaseModel):
    calories: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0


class ScanOut(BaseModel):
    id: UUID
    status: ScanStatus
    provider: str | None
    is_demo: bool
    is_food_image: bool | None
    error_code: str | None
    error_message: str | None
    items: list[ScanItemOut]
    totals: ScanTotals
    unresolved_count: int
    image_url: str | None
    created_at: datetime
    confirmed_at: datetime | None
    disclaimer: str = SCAN_DISCLAIMER
    hidden_fat_note: str = HIDDEN_FAT_NOTE


class ScanItemUpdate(BaseModel):
    food_id: UUID | None = None
    grams: Decimal | None = Field(default=None, ge=1, le=2000)


class ScanItemCreate(BaseModel):
    food_id: UUID
    grams: Decimal = Field(ge=1, le=2000)


class ScanConfirm(BaseModel):
    meal_type: MealType
    log_date: date


class UsageQuota(BaseModel):
    feature: Literal["food_scan", "coach"]
    used_today: int
    daily_limit: int
    remaining: int


class AIStatus(BaseModel):
    vision_provider: str
    coach_provider: str
    is_demo: bool
    requires_verified_email: bool
    quotas: list[UsageQuota]


class ConversationOut(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    messages: int


class ChatMessageOut(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    text: str
    tools_used: list[str] = Field(description="What the coach checked, e.g. 'your food log'.")
    safety: bool = Field(description="Answered by the safety filter, not the model.")
    created_at: datetime


class ConversationDetail(BaseModel):
    conversation: ConversationOut
    messages: list[ChatMessageOut]


class MessageCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


COACH_DISCLAIMER = "General fitness guidance, not medical advice."
