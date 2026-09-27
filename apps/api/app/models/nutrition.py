from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import DietType, FoodSource, LogSource, MealType

Nutrient = Numeric(8, 2)


class FoodCategory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "food_categories"

    slug: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")


class FoodItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A food with nutrients per 100 g. Global foods have no owner; custom foods are private."""

    __tablename__ = "food_items"
    __table_args__ = (
        UniqueConstraint("source", "source_ref", name="uq_food_items_source_source_ref"),
        Index(
            "ix_food_items_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
        Index("ix_food_items_category_id", "category_id"),
        Index(
            "ix_food_items_created_by_user_id",
            "created_by_user_id",
            postgresql_where=text("created_by_user_id IS NOT NULL"),
        ),
        CheckConstraint(
            "calories_per_100 >= 0 AND protein_per_100 >= 0 AND carbs_per_100 >= 0 "
            "AND fat_per_100 >= 0",
            name="nutrients_nonneg",
        ),
    )

    name: Mapped[str] = mapped_column(String(150))
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, server_default="{}")
    # Lower-cased name + aliases, maintained by the service layer; indexed with pg_trgm.
    search_text: Mapped[str] = mapped_column(Text)
    category_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("food_categories.id", ondelete="SET NULL")
    )
    cuisine: Mapped[str | None] = mapped_column(String(50))
    diet_type: Mapped[DietType] = mapped_column(pg_enum(DietType, "diet_type"))
    calories_per_100: Mapped[Decimal] = mapped_column(Nutrient)
    protein_per_100: Mapped[Decimal] = mapped_column(Nutrient)
    carbs_per_100: Mapped[Decimal] = mapped_column(Nutrient)
    fat_per_100: Mapped[Decimal] = mapped_column(Nutrient)
    fiber_per_100: Mapped[Decimal | None] = mapped_column(Nutrient)
    sugar_per_100: Mapped[Decimal | None] = mapped_column(Nutrient)
    sodium_mg_per_100: Mapped[Decimal | None] = mapped_column(Nutrient)
    source: Mapped[FoodSource] = mapped_column(pg_enum(FoodSource, "food_source"))
    source_ref: Mapped[str | None] = mapped_column(String(100))
    source_description: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    category: Mapped[FoodCategory | None] = relationship(lazy="joined")
    servings: Mapped[list["FoodServing"]] = relationship(
        back_populates="food",
        order_by="FoodServing.sort_order",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class FoodServing(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "food_servings"
    __table_args__ = (
        Index("ix_food_servings_food_id", "food_id"),
        CheckConstraint("grams > 0", name="grams_positive"),
    )

    food_id: Mapped[UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(120))
    grams: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")

    food: Mapped[FoodItem] = relationship(back_populates="servings")


class FoodLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A diary entry. Nutrients are a snapshot, so later food edits never rewrite history."""

    __tablename__ = "food_logs"
    __table_args__ = (
        Index("ix_food_logs_user_id_log_date", "user_id", "log_date"),
        Index("ix_food_logs_user_id_food_id_logged_at", "user_id", "food_id", "logged_at"),
        CheckConstraint("amount_g IS NULL OR amount_g > 0", name="amount_positive"),
        CheckConstraint(
            "calories >= 0 AND protein_g >= 0 AND carbs_g >= 0 AND fat_g >= 0",
            name="nutrients_nonneg",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    log_date: Mapped[date]
    meal_type: Mapped[MealType] = mapped_column(pg_enum(MealType, "meal_type"))
    meal_label: Mapped[str | None] = mapped_column(String(50))
    food_id: Mapped[UUID | None] = mapped_column(ForeignKey("food_items.id", ondelete="SET NULL"))
    serving_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("food_servings.id", ondelete="SET NULL")
    )
    food_name: Mapped[str] = mapped_column(String(150))
    serving_label: Mapped[str | None] = mapped_column(String(120))
    quantity: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    amount_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    calories: Mapped[Decimal] = mapped_column(Nutrient)
    protein_g: Mapped[Decimal] = mapped_column(Nutrient)
    carbs_g: Mapped[Decimal] = mapped_column(Nutrient)
    fat_g: Mapped[Decimal] = mapped_column(Nutrient)
    fiber_g: Mapped[Decimal | None] = mapped_column(Nutrient)
    sugar_g: Mapped[Decimal | None] = mapped_column(Nutrient)
    sodium_mg: Mapped[Decimal | None] = mapped_column(Nutrient)
    source: Mapped[LogSource] = mapped_column(pg_enum(LogSource, "log_source"))
    logged_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SavedMeal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "saved_meals"
    __table_args__ = (Index("ix_saved_meals_user_id", "user_id"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    default_meal_type: Mapped[MealType | None] = mapped_column(pg_enum(MealType, "meal_type"))

    items: Mapped[list["SavedMealItem"]] = relationship(
        back_populates="meal",
        order_by="SavedMealItem.position",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class SavedMealItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "saved_meal_items"
    __table_args__ = (Index("ix_saved_meal_items_saved_meal_id", "saved_meal_id"),)

    saved_meal_id: Mapped[UUID] = mapped_column(ForeignKey("saved_meals.id", ondelete="CASCADE"))
    food_id: Mapped[UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"))
    serving_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("food_servings.id", ondelete="SET NULL")
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    position: Mapped[int] = mapped_column(SmallInteger, default=0)

    meal: Mapped[SavedMeal] = relationship(back_populates="items")
    food: Mapped[FoodItem] = relationship(lazy="joined")


class UserFavoriteFood(Base):
    __tablename__ = "user_favorite_foods"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    food_id: Mapped[UUID] = mapped_column(
        ForeignKey("food_items.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
