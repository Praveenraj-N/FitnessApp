from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import (
    AccountStatus,
    ActivityLevel,
    DietPreference,
    FitnessGoal,
    SexForCalculation,
    UnitSystem,
    UserRole,
)


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("uq_users_phone", "phone", unique=True, postgresql_where=text("phone IS NOT NULL")),
        Index("ix_users_created_at", "created_at"),
        Index("ix_users_status", "status"),
    )

    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    name: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))
    password_hash: Mapped[str | None] = mapped_column(Text)
    email_verified_at: Mapped[datetime | None]
    phone_verified_at: Mapped[datetime | None]
    role: Mapped[UserRole] = mapped_column(
        pg_enum(UserRole, "user_role"), default=UserRole.USER, server_default=UserRole.USER.value
    )
    status: Mapped[AccountStatus] = mapped_column(
        pg_enum(AccountStatus, "account_status"),
        default=AccountStatus.ACTIVE,
        server_default=AccountStatus.ACTIVE.value,
    )
    last_login_at: Mapped[datetime | None]
    terms_accepted_at: Mapped[datetime | None]
    health_data_consent_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]

    profile: Mapped["UserProfile | None"] = relationship(
        back_populates="user", uselist=False, lazy="raise"
    )

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None


class UserProfile(TimestampMixin, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("height_cm BETWEEN 50 AND 280", name="height_range"),
        CheckConstraint("weight_kg BETWEEN 20 AND 500", name="weight_range"),
        CheckConstraint("workout_days_per_week BETWEEN 0 AND 7", name="workout_days_range"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    date_of_birth: Mapped[date]
    sex_for_calculation: Mapped[SexForCalculation] = mapped_column(
        pg_enum(SexForCalculation, "sex_for_calc")
    )
    gender_identity: Mapped[str | None] = mapped_column(String(50))
    height_cm: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    activity_level: Mapped[ActivityLevel] = mapped_column(pg_enum(ActivityLevel, "activity_level"))
    fitness_goal: Mapped[FitnessGoal] = mapped_column(pg_enum(FitnessGoal, "fitness_goal"))
    diet_preference: Mapped[DietPreference] = mapped_column(
        pg_enum(DietPreference, "diet_preference")
    )
    allergies: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), default=list, server_default="{}"
    )
    unit_system: Mapped[UnitSystem] = mapped_column(
        pg_enum(UnitSystem, "unit_system"),
        default=UnitSystem.METRIC,
        server_default=UnitSystem.METRIC.value,
    )
    workout_days_per_week: Mapped[int] = mapped_column(SmallInteger, default=3, server_default="3")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    avatar_key: Mapped[str | None] = mapped_column(Text)
    onboarding_completed_at: Mapped[datetime | None]

    user: Mapped[User] = relationship(back_populates="profile", lazy="raise")
