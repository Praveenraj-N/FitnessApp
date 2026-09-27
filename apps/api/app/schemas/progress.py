from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import FitnessGoal, PhotoPose

MEASUREMENT_FIELDS = (
    "weight_kg",
    "body_fat_pct",
    "waist_cm",
    "chest_cm",
    "hip_cm",
    "arm_cm",
    "thigh_cm",
    "neck_cm",
)


class MeasurementIn(BaseModel):
    """Only the fields sent are changed; send null to clear one. Metric units."""

    weight_kg: Decimal | None = Field(default=None, ge=20, le=500)
    body_fat_pct: Decimal | None = Field(default=None, ge=1, le=75)
    waist_cm: Decimal | None = Field(default=None, ge=30, le=300)
    chest_cm: Decimal | None = Field(default=None, ge=30, le=300)
    hip_cm: Decimal | None = Field(default=None, ge=30, le=300)
    arm_cm: Decimal | None = Field(default=None, ge=10, le=100)
    thigh_cm: Decimal | None = Field(default=None, ge=20, le=150)
    neck_cm: Decimal | None = Field(default=None, ge=15, le=80)
    notes: str | None = Field(default=None, max_length=300)

    @field_validator(*MEASUREMENT_FIELDS)
    @classmethod
    def _one_decimal(cls, value: Decimal | None) -> Decimal | None:
        # Imperial conversions arrive with long decimals; storage keeps 0.1 precision.
        return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if value is not None else None

    @model_validator(mode="after")
    def _something(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Send at least one measurement.")
        return self


class MeasurementOut(BaseModel):
    measured_on: date
    weight_kg: float | None
    body_fat_pct: float | None
    waist_cm: float | None
    chest_cm: float | None
    hip_cm: float | None
    arm_cm: float | None
    thigh_cm: float | None
    neck_cm: float | None
    notes: str | None


class WeightPoint(BaseModel):
    date: date
    weight_kg: float
    trend_kg: float = Field(description="7-day moving average ending on this day.")


class WeightSeries(BaseModel):
    points: list[WeightPoint]
    latest_kg: float | None
    latest_on: date | None
    trend_kg: float | None
    change_kg: float | None = Field(description="Trend now minus trend at the start of the range.")
    weekly_rate_kg: float | None = Field(
        description="Trend slope over the last 28 days; None if too little data."
    )
    goal_type: FitnessGoal | None
    target_weight_kg: float | None


class MeasurementChange(BaseModel):
    field: str
    latest: float
    latest_on: date
    change_30d: float | None = Field(description="Versus the closest entry 30+ days earlier.")


class ProgressSummary(BaseModel):
    weight: WeightSeries
    measurements: list[MeasurementChange]
    photos_count: int
    entries_count: int


class PhotoOut(BaseModel):
    id: UUID
    taken_on: date
    pose: PhotoPose
    width: int
    height: int
    size_bytes: int
    created_at: datetime
    image_url: str = Field(description="Authenticated URL for the full image.")
    thumbnail_url: str
    download_url: str
