from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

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
from app.schemas.common import ORMModel
from app.services.training_math import SuggestionKind


class MuscleGroupOut(ORMModel):
    id: UUID
    slug: str
    name: str
    region: BodyRegion


class ExerciseBrief(BaseModel):
    id: UUID
    slug: str
    name: str
    primary_muscle: MuscleGroupOut
    equipment: Equipment
    tracking_type: TrackingType
    is_custom: bool


class ExerciseOut(ExerciseBrief):
    aliases: list[str]
    description: str
    secondary_muscles: list[MuscleGroupOut]
    difficulty: Difficulty
    mechanic: Mechanic
    instructions: list[str]
    safety_notes: str | None
    video_url: str | None
    image_url: str | None
    default_increment_kg: float


class ExercisePage(BaseModel):
    items: list[ExerciseOut]
    total: int


class CustomExerciseCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    primary_muscle: str = Field(description="Muscle group slug")
    equipment: Equipment = Equipment.OTHER
    tracking_type: TrackingType = TrackingType.WEIGHT_REPS

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class PlanExerciseIn(BaseModel):
    exercise_id: UUID
    target_sets: int = Field(default=3, ge=1, le=20)
    target_reps_min: int = Field(default=8, ge=1, le=100)
    target_reps_max: int = Field(default=12, ge=1, le=100)
    rest_seconds: int = Field(default=90, ge=0, le=900)
    notes: str | None = Field(default=None, max_length=200)


class PlanExerciseOut(BaseModel):
    id: UUID
    exercise: ExerciseBrief
    target_sets: int
    target_reps_min: int
    target_reps_max: int
    rest_seconds: int
    notes: str | None


class PlanDayIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    is_rest_day: bool = False
    exercises: list[PlanExerciseIn] = Field(default_factory=list, max_length=20)


class PlanDayOut(BaseModel):
    id: UUID | None = Field(description="Null for rest days a template doesn't store.")
    weekday: int = Field(description="0 = Monday ... 6 = Sunday")
    name: str
    is_rest_day: bool
    exercises: list[PlanExerciseOut]


class PlanOut(BaseModel):
    id: UUID
    name: str
    description: str
    is_template: bool
    is_active: bool
    training_days: int
    days: list[PlanDayOut] = Field(description="Always 7 days, Monday first.")


class PlanCreate(BaseModel):
    template_id: UUID | None = Field(default=None, description="Copy this template.")
    name: str | None = Field(default=None, max_length=80)
    activate: bool = True


class PlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class SetOut(BaseModel):
    id: UUID
    exercise_id: UUID
    set_number: int
    set_type: SetType
    weight_kg: float | None
    reps: int | None
    duration_seconds: int | None
    distance_m: float | None
    rpe: float | None
    notes: str | None
    completed_at: datetime


class SetUpsert(BaseModel):
    exercise_id: UUID
    set_number: int = Field(ge=1, le=50)
    set_type: SetType = SetType.WORKING
    weight_kg: Decimal | None = Field(default=None, ge=0, le=1000)
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = Field(default=None, ge=0, le=86400)
    distance_m: Decimal | None = Field(default=None, ge=0, le=500000)
    rpe: Decimal | None = Field(default=None, ge=1, le=10)
    notes: str | None = Field(default=None, max_length=200)


class RecordOut(BaseModel):
    exercise_id: UUID
    exercise_name: str
    record_type: PRType
    value: float
    previous_value: float | None
    weight_kg: float | None
    reps: int | None
    achieved_at: datetime
    session_id: UUID


class SetResult(BaseModel):
    set: SetOut
    beats: list[PRType] = Field(description="Records this set would beat, based on past sessions.")


class SuggestionOut(BaseModel):
    kind: SuggestionKind
    weight_kg: float | None
    reps_min: int
    reps_max: int
    message: str


class PreviousPerformance(BaseModel):
    session_id: UUID
    session_date: date
    sets: list[SetOut]


class Target(BaseModel):
    sets: int
    reps_min: int
    reps_max: int
    rest_seconds: int


class SessionExercise(BaseModel):
    exercise: ExerciseBrief
    target: Target | None
    previous: PreviousPerformance | None
    suggestion: SuggestionOut
    sets: list[SetOut]


class WorkoutSessionOut(BaseModel):
    id: UUID
    client_id: UUID
    name: str
    status: SessionStatus
    session_date: date
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    total_volume_kg: float | None
    notes: str | None
    plan_day_id: UUID | None
    exercises: list[SessionExercise]
    records: list[RecordOut] = Field(description="Records set in this session (completed only).")


class SessionStart(BaseModel):
    client_id: UUID = Field(description="Generated by the client; retries return the same session.")
    plan_day_id: UUID | None = None
    name: str | None = Field(default=None, max_length=80)


class SessionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    notes: str | None = Field(default=None, max_length=2000)
    exercise_ids: list[UUID] | None = Field(default=None, max_length=30)


class AchievementOut(BaseModel):
    code: str
    name: str
    description: str
    icon: str
    threshold: int
    progress: int
    unlocked_at: datetime | None


class CompletionOut(BaseModel):
    session: WorkoutSessionOut
    sets_count: int
    new_records: list[RecordOut] = Field(
        description="Bests beaten (first-time baselines excluded)."
    )
    achievements: list[AchievementOut] = Field(description="Unlocked by this workout.")


class SessionSummary(BaseModel):
    id: UUID
    name: str
    status: SessionStatus
    session_date: date
    duration_seconds: int | None
    total_volume_kg: float | None
    sets_count: int
    exercise_names: list[str]
    records_count: int


class HistoryPage(BaseModel):
    items: list[SessionSummary]
    total: int


class WeekStats(BaseModel):
    completed: int
    target: int
    streak_weeks: int = Field(description="Weeks in a row that met the weekly target.")


class TodayOut(BaseModel):
    date: date
    weekday: int
    plan: PlanOut | None
    day: PlanDayOut | None
    exercises: list[SessionExercise] = Field(
        description="Today's planned exercises with suggestions."
    )
    active_session: SessionSummary | None
    completed_today: list[SessionSummary]
    week: WeekStats
    recent_records: list[RecordOut]


class ExerciseSessionHistory(BaseModel):
    session_id: UUID
    session_date: date
    sets: list[SetOut]
    volume_kg: float
    best_weight_kg: float | None
    best_reps: int | None
    est_1rm: float | None


class ExerciseHistory(BaseModel):
    exercise: ExerciseOut
    sessions: list[ExerciseSessionHistory] = Field(description="Newest first.")
    records: list[RecordOut] = Field(description="Current best of each record type.")


class ExerciseRecords(BaseModel):
    exercise: ExerciseBrief
    records: list[RecordOut]


class RecordsOut(BaseModel):
    exercises: list[ExerciseRecords]
    timeline: list[RecordOut] = Field(description="Recent records beaten, newest first.")


class WeekTraining(BaseModel):
    week_start: date
    workouts: int
    sets: int
    volume_kg: float


class MuscleGroupSets(BaseModel):
    slug: str
    name: str
    sets: int = Field(description="Working sets with this as the primary muscle.")


class LiftPoint(BaseModel):
    date: date
    est_1rm: float


class LiftTrend(BaseModel):
    exercise: ExerciseBrief
    points: list[LiftPoint]


class WorkoutAnalytics(BaseModel):
    weeks: list[WeekTraining] = Field(description="Oldest first; every week in range, even empty.")
    muscle_groups: list[MuscleGroupSets]
    top_lifts: list[LiftTrend] = Field(description="Estimated 1RM per session, most-trained lifts.")
    weekly_target: int
    weeks_on_target: int
