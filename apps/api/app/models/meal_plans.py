"""Curated meal plans built from foods in our database, and the plans people follow."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import DietType, JobStatus, MealType, ReportFormat, ReportType
from app.models.nutrition import FoodItem, FoodServing


class MealPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "meal_plans"

    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list)
    diet_type: Mapped[DietType] = mapped_column(pg_enum(DietType, "diet_type"))
    target_calories: Mapped[int] = mapped_column(Integer)
    is_premium: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")

    days: Mapped[list["MealPlanDay"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="MealPlanDay.day_index",
        lazy="selectin",
    )


class MealPlanDay(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "meal_plan_days"
    __table_args__ = (
        UniqueConstraint("meal_plan_id", "day_index", name="uq_meal_plan_days_plan_day"),
    )

    meal_plan_id: Mapped[UUID] = mapped_column(ForeignKey("meal_plans.id", ondelete="CASCADE"))
    day_index: Mapped[int] = mapped_column(SmallInteger)

    plan: Mapped[MealPlan] = relationship(back_populates="days")
    items: Mapped[list["MealPlanItem"]] = relationship(
        back_populates="day",
        cascade="all, delete-orphan",
        order_by="MealPlanItem.position",
        lazy="selectin",
    )


class MealPlanItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "meal_plan_items"
    __table_args__ = (Index("ix_meal_plan_items_meal_plan_day_id", "meal_plan_day_id"),)

    meal_plan_day_id: Mapped[UUID] = mapped_column(
        ForeignKey("meal_plan_days.id", ondelete="CASCADE")
    )
    meal_type: Mapped[MealType] = mapped_column(pg_enum(MealType, "meal_type"))
    food_id: Mapped[UUID] = mapped_column(ForeignKey("food_items.id", ondelete="RESTRICT"))
    serving_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("food_servings.id", ondelete="SET NULL")
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    position: Mapped[int] = mapped_column(SmallInteger, default=0)

    day: Mapped[MealPlanDay] = relationship(back_populates="items")
    food: Mapped[FoodItem] = relationship(lazy="joined")
    serving: Mapped[FoodServing | None] = relationship(lazy="joined")


class UserMealPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "user_meal_plans"
    __table_args__ = (
        # One plan followed at a time.
        Index(
            "uq_user_meal_plans_active",
            "user_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    meal_plan_id: Mapped[UUID] = mapped_column(ForeignKey("meal_plans.id", ondelete="CASCADE"))
    started_on: Mapped[date]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    plan: Mapped[MealPlan] = relationship(lazy="joined")
    substitutions: Mapped[list["UserMealPlanSubstitution"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class UserMealPlanSubstitution(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "user_meal_plan_substitutions"
    __table_args__ = (
        UniqueConstraint(
            "user_meal_plan_id", "meal_plan_item_id", name="uq_user_meal_plan_substitutions_item"
        ),
    )

    user_meal_plan_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_meal_plans.id", ondelete="CASCADE")
    )
    meal_plan_item_id: Mapped[UUID] = mapped_column(
        ForeignKey("meal_plan_items.id", ondelete="CASCADE")
    )
    food_id: Mapped[UUID] = mapped_column(ForeignKey("food_items.id", ondelete="RESTRICT"))
    serving_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("food_servings.id", ondelete="SET NULL")
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(8, 2))


class Report(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (Index("ix_reports_user_id_created_at", "user_id", "created_at"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[ReportType] = mapped_column(pg_enum(ReportType, "report_type"))
    format: Mapped[ReportFormat] = mapped_column(pg_enum(ReportFormat, "report_format"))
    period_start: Mapped[date]
    period_end: Mapped[date]
    status: Mapped[JobStatus] = mapped_column(pg_enum(JobStatus, "job_status"))
    storage_key: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(String(200))
    completed_at: Mapped[datetime | None]
