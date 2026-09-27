from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import (
    BodyRegion,
    Difficulty,
    Equipment,
    Mechanic,
    PRType,
    SessionStatus,
    SetType,
    TrackingType,
)

exercise_secondary_muscles = Table(
    "exercise_secondary_muscles",
    Base.metadata,
    Column("exercise_id", Uuid, ForeignKey("exercises.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "muscle_group_id",
        Uuid,
        ForeignKey("muscle_groups.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class MuscleGroup(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "muscle_groups"

    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    region: Mapped[BodyRegion] = mapped_column(pg_enum(BodyRegion, "body_region"))
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")


class Exercise(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "exercises"
    __table_args__ = (
        Index(
            "ix_exercises_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
        Index("ix_exercises_primary_muscle_group_id", "primary_muscle_group_id"),
        Index(
            "ix_exercises_created_by_user_id",
            "created_by_user_id",
            postgresql_where=text("created_by_user_id IS NOT NULL"),
        ),
    )

    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list, server_default="{}")
    search_text: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    primary_muscle_group_id: Mapped[UUID] = mapped_column(
        ForeignKey("muscle_groups.id", ondelete="RESTRICT")
    )
    equipment: Mapped[Equipment] = mapped_column(pg_enum(Equipment, "equipment"))
    difficulty: Mapped[Difficulty] = mapped_column(pg_enum(Difficulty, "difficulty"))
    mechanic: Mapped[Mechanic] = mapped_column(pg_enum(Mechanic, "mechanic"))
    tracking_type: Mapped[TrackingType] = mapped_column(pg_enum(TrackingType, "tracking_type"))
    instructions: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    safety_notes: Mapped[str | None] = mapped_column(Text)
    video_url: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    # Smallest sensible weight jump for suggested progressions.
    default_increment_kg: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), default=Decimal("2.5"), server_default="2.5"
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    primary_muscle: Mapped[MuscleGroup] = relationship(lazy="joined")
    secondary_muscles: Mapped[list[MuscleGroup]] = relationship(
        secondary=exercise_secondary_muscles, lazy="selectin", order_by=MuscleGroup.sort_order
    )


class WorkoutPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A weekly schedule. Templates have no owner; users copy them into their own plans."""

    __tablename__ = "workout_plans"
    __table_args__ = (
        Index("ix_workout_plans_user_id", "user_id"),
        UniqueConstraint("slug", name="uq_workout_plans_slug"),
        # At most one active plan per user.
        Index(
            "uq_workout_plans_user_id_active",
            "user_id",
            unique=True,
            postgresql_where=text("is_active AND user_id IS NOT NULL"),
        ),
    )

    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    slug: Mapped[str | None] = mapped_column(String(80))  # templates only
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    is_template: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    source_template_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("workout_plans.id", ondelete="SET NULL")
    )

    days: Mapped[list["WorkoutPlanDay"]] = relationship(
        back_populates="plan",
        order_by="WorkoutPlanDay.weekday",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class WorkoutPlanDay(UUIDPrimaryKeyMixin, Base):
    """weekday: 0 = Monday ... 6 = Sunday."""

    __tablename__ = "workout_plan_days"
    __table_args__ = (
        UniqueConstraint("plan_id", "weekday", name="uq_workout_plan_days_plan_id_weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
    )

    plan_id: Mapped[UUID] = mapped_column(ForeignKey("workout_plans.id", ondelete="CASCADE"))
    weekday: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(String(60))
    is_rest_day: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    plan: Mapped[WorkoutPlan] = relationship(back_populates="days")
    exercises: Mapped[list["WorkoutPlanExercise"]] = relationship(
        back_populates="day",
        order_by="WorkoutPlanExercise.position",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class WorkoutPlanExercise(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "workout_plan_exercises"
    __table_args__ = (
        Index("ix_workout_plan_exercises_plan_day_id", "plan_day_id"),
        CheckConstraint("target_sets BETWEEN 1 AND 20", name="sets_range"),
        CheckConstraint(
            "target_reps_min BETWEEN 1 AND 100 AND target_reps_max BETWEEN target_reps_min AND 100",
            name="reps_range",
        ),
        CheckConstraint("rest_seconds BETWEEN 0 AND 900", name="rest_range"),
    )

    plan_day_id: Mapped[UUID] = mapped_column(
        ForeignKey("workout_plan_days.id", ondelete="CASCADE")
    )
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey("exercises.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    target_sets: Mapped[int] = mapped_column(SmallInteger, default=3)
    target_reps_min: Mapped[int] = mapped_column(SmallInteger, default=8)
    target_reps_max: Mapped[int] = mapped_column(SmallInteger, default=12)
    rest_seconds: Mapped[int] = mapped_column(SmallInteger, default=90)
    notes: Mapped[str | None] = mapped_column(String(200))

    day: Mapped[WorkoutPlanDay] = relationship(back_populates="exercises")
    exercise: Mapped[Exercise] = relationship(lazy="joined")


class WorkoutSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workout_sessions"
    __table_args__ = (
        UniqueConstraint("user_id", "client_id", name="uq_workout_sessions_user_id_client_id"),
        Index("ix_workout_sessions_user_id_session_date", "user_id", "session_date"),
        # One workout in progress at a time.
        Index(
            "uq_workout_sessions_user_id_in_progress",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[UUID]
    plan_day_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("workout_plan_days.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(80))
    session_date: Mapped[date]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None]
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[SessionStatus] = mapped_column(
        pg_enum(SessionStatus, "session_status"),
        default=SessionStatus.IN_PROGRESS,
        server_default=SessionStatus.IN_PROGRESS.value,
    )
    # Exercises shown in the logger, in order (planned + added), even before any set is logged.
    exercise_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid), default=list, server_default="{}")
    total_volume_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 1))
    notes: Mapped[str | None] = mapped_column(Text)

    sets: Mapped[list["ExerciseSet"]] = relationship(
        back_populates="session",
        order_by="(ExerciseSet.exercise_order, ExerciseSet.set_number)",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class ExerciseSet(Base):
    """The id is generated by the client so retries after a dropped connection are idempotent."""

    __tablename__ = "exercise_sets"
    __table_args__ = (
        Index("ix_exercise_sets_session_id", "session_id"),
        Index("ix_exercise_sets_user_exercise_completed", "user_id", "exercise_id", "completed_at"),
        CheckConstraint("weight_kg IS NULL OR weight_kg BETWEEN 0 AND 1000", name="weight_range"),
        CheckConstraint("reps IS NULL OR reps BETWEEN 0 AND 1000", name="reps_range"),
        CheckConstraint("rpe IS NULL OR rpe BETWEEN 1 AND 10", name="rpe_range"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("workout_sessions.id", ondelete="CASCADE"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey("exercises.id", ondelete="CASCADE"))
    exercise_order: Mapped[int] = mapped_column(SmallInteger)
    set_number: Mapped[int] = mapped_column(SmallInteger)
    set_type: Mapped[SetType] = mapped_column(
        pg_enum(SetType, "set_type"), default=SetType.WORKING, server_default="working"
    )
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    reps: Mapped[int | None] = mapped_column(SmallInteger)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    rpe: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    notes: Mapped[str | None] = mapped_column(String(200))
    completed_at: Mapped[datetime] = mapped_column(server_default=func.now())

    session: Mapped[WorkoutSession] = relationship(back_populates="sets")


class PersonalRecord(UUIDPrimaryKeyMixin, Base):
    """Every time a best is beaten a row is added, so this is also the PR timeline."""

    __tablename__ = "personal_records"
    __table_args__ = (
        Index(
            "ix_personal_records_user_exercise_type_achieved",
            "user_id",
            "exercise_id",
            "record_type",
            "achieved_at",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey("exercises.id", ondelete="CASCADE"))
    record_type: Mapped[PRType] = mapped_column(pg_enum(PRType, "pr_type"))
    value: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    previous_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    reps: Mapped[int | None] = mapped_column(SmallInteger)
    set_id: Mapped[UUID | None] = mapped_column(ForeignKey("exercise_sets.id", ondelete="SET NULL"))
    session_id: Mapped[UUID] = mapped_column(ForeignKey("workout_sessions.id", ondelete="CASCADE"))
    achieved_at: Mapped[datetime]

    exercise: Mapped[Exercise] = relationship(lazy="joined")
