from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import FitnessGoal, GoalSource


class Goal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Versioned nutrition targets; day D uses the row with the latest effective_from <= D."""

    __tablename__ = "goals"
    __table_args__ = (
        # The unique constraint's index also serves "current goal" lookups.
        UniqueConstraint("user_id", "effective_from", name="uq_goals_user_id_effective_from"),
        CheckConstraint("target_calories BETWEEN 800 AND 10000", name="calories_range"),
        CheckConstraint(
            "protein_g >= 0 AND carbs_g >= 0 AND fat_g >= 0 AND fiber_g >= 0", name="macros_nonneg"
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    goal_type: Mapped[FitnessGoal] = mapped_column(pg_enum(FitnessGoal, "fitness_goal"))
    target_calories: Mapped[int]
    protein_g: Mapped[Decimal] = mapped_column(Numeric(6, 1))
    carbs_g: Mapped[Decimal] = mapped_column(Numeric(6, 1))
    fat_g: Mapped[Decimal] = mapped_column(Numeric(6, 1))
    fiber_g: Mapped[Decimal] = mapped_column(Numeric(6, 1))
    target_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    source: Mapped[GoalSource] = mapped_column(pg_enum(GoalSource, "goal_source"))
    effective_from: Mapped[date]
