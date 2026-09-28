"""Exercise library, weekly plans, live workout sessions, history and personal records."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models.enums import (
    Difficulty,
    Equipment,
    Mechanic,
    NotificationType,
    SessionStatus,
    TrackingType,
)
from app.models.user import User
from app.models.workouts import (
    Exercise,
    ExerciseSet,
    PersonalRecord,
    WorkoutPlan,
    WorkoutPlanDay,
    WorkoutPlanExercise,
    WorkoutSession,
)
from app.repositories import users
from app.repositories import workouts as repo
from app.schemas.workouts import (
    CompletionOut,
    CustomExerciseCreate,
    ExerciseBrief,
    ExerciseHistory,
    ExerciseOut,
    ExercisePage,
    ExerciseRecords,
    ExerciseSessionHistory,
    HistoryPage,
    LiftPoint,
    LiftTrend,
    MuscleGroupOut,
    MuscleGroupSets,
    PlanCreate,
    PlanDayIn,
    PlanDayOut,
    PlanExerciseOut,
    PlanOut,
    PlanUpdate,
    PreviousPerformance,
    RecordOut,
    RecordsOut,
    SessionExercise,
    SessionStart,
    SessionSummary,
    SessionUpdate,
    SetOut,
    SetResult,
    SetUpsert,
    SuggestionOut,
    Target,
    TodayOut,
    WeekStats,
    WeekTraining,
    WorkoutAnalytics,
    WorkoutSessionOut,
)
from app.services import achievement_service, notification_service, streaks, training_math
from app.services.nutrition_math import search_text_for
from app.services.training_math import SetData
from app.services.user_service import user_today
from app.utils.ids import uuid7

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DEFAULT_TARGET = Target(sets=3, reps_min=8, reps_max=12, rest_seconds=90)
MAX_SESSION_SECONDS = 6 * 3600


# --- Conversions ------------------------------------------------------------------------------


def exercise_brief(e: Exercise) -> ExerciseBrief:
    return ExerciseBrief(
        id=e.id,
        slug=e.slug,
        name=e.name,
        primary_muscle=MuscleGroupOut.model_validate(e.primary_muscle),
        equipment=e.equipment,
        tracking_type=e.tracking_type,
        is_custom=e.created_by_user_id is not None,
    )


def exercise_out(e: Exercise) -> ExerciseOut:
    return ExerciseOut(
        **exercise_brief(e).model_dump(),
        aliases=e.aliases,
        description=e.description,
        secondary_muscles=[MuscleGroupOut.model_validate(m) for m in e.secondary_muscles],
        difficulty=e.difficulty,
        mechanic=e.mechanic,
        instructions=e.instructions,
        safety_notes=e.safety_notes,
        video_url=e.video_url,
        image_url=e.image_url,
        default_increment_kg=float(e.default_increment_kg),
    )


def _f(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def set_out(s: ExerciseSet) -> SetOut:
    return SetOut(
        id=s.id,
        exercise_id=s.exercise_id,
        set_number=s.set_number,
        set_type=s.set_type,
        weight_kg=_f(s.weight_kg),
        reps=s.reps,
        duration_seconds=s.duration_seconds,
        distance_m=_f(s.distance_m),
        rpe=_f(s.rpe),
        notes=s.notes,
        completed_at=s.completed_at,
    )


def set_data(s: ExerciseSet) -> SetData:
    return SetData(
        weight_kg=s.weight_kg,
        reps=s.reps,
        set_type=s.set_type,
        duration_seconds=s.duration_seconds,
        distance_m=s.distance_m,
        rpe=s.rpe,
    )


def record_out(r: PersonalRecord) -> RecordOut:
    return RecordOut(
        exercise_id=r.exercise_id,
        exercise_name=r.exercise.name,
        record_type=r.record_type,
        value=float(r.value),
        previous_value=_f(r.previous_value),
        weight_kg=_f(r.weight_kg),
        reps=r.reps,
        achieved_at=r.achieved_at,
        session_id=r.session_id,
    )


def plan_exercise_out(pe: WorkoutPlanExercise) -> PlanExerciseOut:
    return PlanExerciseOut(
        id=pe.id,
        exercise=exercise_brief(pe.exercise),
        target_sets=pe.target_sets,
        target_reps_min=pe.target_reps_min,
        target_reps_max=pe.target_reps_max,
        rest_seconds=pe.rest_seconds,
        notes=pe.notes,
    )


def day_out(day: WorkoutPlanDay) -> PlanDayOut:
    return PlanDayOut(
        id=day.id,
        weekday=day.weekday,
        name=day.name,
        is_rest_day=day.is_rest_day,
        exercises=[plan_exercise_out(pe) for pe in day.exercises],
    )


def plan_out(plan: WorkoutPlan) -> PlanOut:
    by_weekday = {d.weekday: d for d in plan.days}
    days = [
        day_out(by_weekday[w])
        if w in by_weekday
        else PlanDayOut(id=None, weekday=w, name="Rest", is_rest_day=True, exercises=[])
        for w in range(7)
    ]
    return PlanOut(
        id=plan.id,
        name=plan.name,
        description=plan.description,
        is_template=plan.is_template,
        is_active=plan.is_active,
        training_days=sum(1 for d in days if not d.is_rest_day and d.exercises),
        days=days,
    )


# --- Exercises --------------------------------------------------------------------------------


async def search_exercises(
    db: AsyncSession,
    user: User,
    q: str | None,
    *,
    muscle: str | None,
    equipment: Equipment | None,
    difficulty: Difficulty | None,
    limit: int,
    offset: int,
) -> ExercisePage:
    items, total = await repo.search_exercises(
        db,
        user.id,
        q,
        muscle=muscle,
        equipment=equipment,
        difficulty=difficulty,
        limit=limit,
        offset=offset,
    )
    return ExercisePage(items=[exercise_out(e) for e in items], total=total)


async def muscle_groups(db: AsyncSession) -> list[MuscleGroupOut]:
    return [MuscleGroupOut.model_validate(m) for m in await repo.muscle_groups(db)]


async def create_custom_exercise(
    db: AsyncSession, user: User, data: CustomExerciseCreate
) -> ExerciseOut:
    group = await repo.muscle_group_by_slug(db, data.primary_muscle)
    if group is None:
        raise AppError(
            "VALIDATION_ERROR",
            "Choose a muscle group.",
            422,
            details=[{"field": "primary_muscle", "issue": "unknown muscle group"}],
        )
    exercise = Exercise(
        slug=f"custom-{uuid7().hex[-12:]}",
        name=data.name,
        aliases=[],
        search_text=search_text_for(data.name, []),
        description="Added by you.",
        primary_muscle_group_id=group.id,
        secondary_muscles=[],
        equipment=data.equipment,
        difficulty=Difficulty.BEGINNER,
        mechanic=Mechanic.COMPOUND,
        tracking_type=data.tracking_type,
        instructions=[],
        default_increment_kg=Decimal("2.5"),
        created_by_user_id=user.id,
    )
    db.add(exercise)
    await db.commit()
    created = await repo.exercise_by_slug(db, user.id, exercise.slug)
    assert created is not None
    return exercise_out(created)


async def _exercise_or_404(db: AsyncSession, user: User, slug: str) -> Exercise:
    exercise = await repo.exercise_by_slug(db, user.id, slug)
    if exercise is None:
        raise not_found("Exercise not found.")
    return exercise


async def get_exercise(db: AsyncSession, user: User, slug: str) -> ExerciseOut:
    return exercise_out(await _exercise_or_404(db, user, slug))


# --- Plans ------------------------------------------------------------------------------------


async def list_templates(db: AsyncSession) -> list[PlanOut]:
    return [plan_out(p) for p in await repo.templates(db)]


async def list_plans(db: AsyncSession, user: User) -> list[PlanOut]:
    return [plan_out(p) for p in await repo.user_plans(db, user.id)]


async def _owned_plan(db: AsyncSession, user: User, plan_id: UUID) -> WorkoutPlan:
    plan = await repo.plan_visible(db, user.id, plan_id)
    if plan is None or plan.user_id != user.id:
        raise not_found("Plan not found.")
    return plan


async def get_plan(db: AsyncSession, user: User, plan_id: UUID) -> PlanOut:
    plan = await repo.plan_visible(db, user.id, plan_id)
    if plan is None:
        raise not_found("Plan not found.")
    return plan_out(plan)


async def _activate(db: AsyncSession, user: User, plan: WorkoutPlan) -> None:
    current = await repo.active_plan(db, user.id)
    if current is not None and current.id != plan.id:
        current.is_active = False
        await db.flush()  # the partial unique index allows one active plan
    plan.is_active = True


async def create_plan(db: AsyncSession, user: User, data: PlanCreate) -> PlanOut:
    template = None
    if data.template_id is not None:
        template = await repo.plan_visible(db, user.id, data.template_id)
        if template is None:
            raise not_found("Plan template not found.")
    source_days = {d.weekday: d for d in template.days} if template else {}
    plan = WorkoutPlan(
        user_id=user.id,
        name=data.name or (template.name if template else "My plan"),
        description=template.description if template else "",
        source_template_id=template.id if template and template.is_template else None,
        days=[],
    )
    for weekday in range(7):
        source = source_days.get(weekday)
        day = WorkoutPlanDay(
            weekday=weekday,
            name=source.name if source else "Rest",
            is_rest_day=source.is_rest_day if source else True,
            exercises=[
                WorkoutPlanExercise(
                    exercise_id=pe.exercise_id,
                    position=pe.position,
                    target_sets=pe.target_sets,
                    target_reps_min=pe.target_reps_min,
                    target_reps_max=pe.target_reps_max,
                    rest_seconds=pe.rest_seconds,
                    notes=pe.notes,
                )
                for pe in (source.exercises if source else [])
            ],
        )
        plan.days.append(day)
    db.add(plan)
    await db.flush()
    if data.activate:
        await _activate(db, user, plan)
    await db.commit()
    return await get_plan(db, user, plan.id)


async def update_plan(db: AsyncSession, user: User, plan_id: UUID, data: PlanUpdate) -> PlanOut:
    plan = await _owned_plan(db, user, plan_id)
    if data.name is not None:
        plan.name = data.name.strip()
    if data.description is not None:
        plan.description = data.description.strip()
    await db.commit()
    return await get_plan(db, user, plan_id)


async def activate_plan(db: AsyncSession, user: User, plan_id: UUID) -> PlanOut:
    plan = await _owned_plan(db, user, plan_id)
    await _activate(db, user, plan)
    await db.commit()
    return await get_plan(db, user, plan_id)


async def delete_plan(db: AsyncSession, user: User, plan_id: UUID) -> None:
    await db.delete(await _owned_plan(db, user, plan_id))
    await db.commit()


async def put_day(
    db: AsyncSession, user: User, plan_id: UUID, weekday: int, data: PlanDayIn
) -> PlanOut:
    if not 0 <= weekday <= 6:
        raise not_found("Day not found.")
    plan = await _owned_plan(db, user, plan_id)
    day = next((d for d in plan.days if d.weekday == weekday), None)
    if day is None:
        day = WorkoutPlanDay(weekday=weekday, name=data.name, exercises=[])
        plan.days.append(day)
    exercises = await repo.exercises_by_id(db, user.id, [e.exercise_id for e in data.exercises])
    for i, item in enumerate(data.exercises):
        if item.exercise_id not in exercises:
            raise AppError(
                "VALIDATION_ERROR",
                "One of the exercises isn't available.",
                422,
                details=[{"field": f"exercises.{i}.exercise_id", "issue": "not found"}],
            )
        if item.target_reps_max < item.target_reps_min:
            raise AppError(
                "VALIDATION_ERROR",
                "The rep range's maximum must be at least its minimum.",
                422,
                details=[{"field": f"exercises.{i}.target_reps_max", "issue": "below minimum"}],
            )
    day.name = data.name.strip()
    day.is_rest_day = data.is_rest_day
    day.exercises.clear()
    await db.flush()
    if not data.is_rest_day:
        for position, item in enumerate(data.exercises):
            day.exercises.append(
                WorkoutPlanExercise(
                    exercise_id=item.exercise_id,
                    position=position,
                    target_sets=item.target_sets,
                    target_reps_min=item.target_reps_min,
                    target_reps_max=item.target_reps_max,
                    rest_seconds=item.rest_seconds,
                    notes=item.notes,
                )
            )
    await db.commit()
    return await get_plan(db, user, plan_id)


# --- Session building blocks ------------------------------------------------------------------


async def _exercise_context(
    db: AsyncSession,
    user: User,
    exercise: Exercise,
    target: Target | None,
    *,
    exclude_session: UUID | None,
    sets: Sequence[ExerciseSet] = (),
) -> SessionExercise:
    recent = await repo.recent_exercise_sessions(
        db, user.id, exercise.id, exclude_session=exclude_session, limit=2
    )
    t = target or DEFAULT_TARGET
    suggestion = training_math.suggest_progression(
        [[set_data(s) for s in session_sets] for _, session_sets in recent],
        reps_min=t.reps_min,
        reps_max=t.reps_max,
        increment_kg=exercise.default_increment_kg,
        tracking=exercise.tracking_type,
    )
    previous = None
    if recent:
        session, session_sets = recent[0]
        previous = PreviousPerformance(
            session_id=session.id,
            session_date=session.session_date,
            sets=[set_out(s) for s in session_sets],
        )
    return SessionExercise(
        exercise=exercise_brief(exercise),
        target=target,
        previous=previous,
        suggestion=SuggestionOut(
            kind=suggestion.kind,
            weight_kg=_f(suggestion.weight_kg),
            reps_min=suggestion.reps_min,
            reps_max=suggestion.reps_max,
            message=suggestion.message,
        ),
        sets=[set_out(s) for s in sets],
    )


def _ordered_exercise_ids(session: WorkoutSession) -> list[UUID]:
    ids = list(session.exercise_ids)
    for s in session.sets:
        if s.exercise_id not in ids:
            ids.append(s.exercise_id)
    return ids


async def _plan_targets(db: AsyncSession, user: User, day_id: UUID | None) -> dict[UUID, Target]:
    if day_id is None:
        return {}
    day = await repo.owned_plan_day(db, user.id, day_id)
    if day is None:
        return {}
    return {
        pe.exercise_id: Target(
            sets=pe.target_sets,
            reps_min=pe.target_reps_min,
            reps_max=pe.target_reps_max,
            rest_seconds=pe.rest_seconds,
        )
        for pe in day.exercises
    }


async def _session_out(db: AsyncSession, user: User, session: WorkoutSession) -> WorkoutSessionOut:
    ids = _ordered_exercise_ids(session)
    exercises = await repo.exercises_by_id(db, user.id, ids)
    targets = await _plan_targets(db, user, session.plan_day_id)
    blocks = [
        await _exercise_context(
            db,
            user,
            exercises[eid],
            targets.get(eid),
            exclude_session=session.id,
            sets=[s for s in session.sets if s.exercise_id == eid],
        )
        for eid in ids
        if eid in exercises
    ]
    records = (
        [record_out(r) for r in await repo.records_for_session(db, session.id)]
        if session.status is SessionStatus.COMPLETED
        else []
    )
    return WorkoutSessionOut(
        id=session.id,
        client_id=session.client_id,
        name=session.name,
        status=session.status,
        session_date=session.session_date,
        started_at=session.started_at,
        ended_at=session.ended_at,
        duration_seconds=session.duration_seconds,
        total_volume_kg=_f(session.total_volume_kg),
        notes=session.notes,
        plan_day_id=session.plan_day_id,
        exercises=blocks,
        records=records,
    )


async def _summary(
    db: AsyncSession, user: User, sessions: Sequence[WorkoutSession]
) -> list[SessionSummary]:
    all_ids = {s.exercise_id for session in sessions for s in session.sets}
    names = {
        e.id: e.name for e in (await repo.exercises_by_id(db, user.id, list(all_ids))).values()
    }
    counts = await repo.record_counts(db, [s.id for s in sessions])
    return [
        SessionSummary(
            id=session.id,
            name=session.name,
            status=session.status,
            session_date=session.session_date,
            duration_seconds=session.duration_seconds,
            total_volume_kg=_f(session.total_volume_kg),
            sets_count=len(session.sets),
            exercise_names=[names[eid] for eid in _ordered_exercise_ids(session) if eid in names],
            records_count=counts.get(session.id, 0),
        )
        for session in sessions
    ]


async def _owned_session(db: AsyncSession, user: User, session_id: UUID) -> WorkoutSession:
    session = await repo.owned_session(db, user.id, session_id)
    if session is None:
        raise not_found("Workout not found.")
    return session


def _require_in_progress(session: WorkoutSession) -> None:
    if session.status is not SessionStatus.IN_PROGRESS:
        raise AppError("SESSION_COMPLETED", "This workout is already finished.", 409)


# --- Sessions ---------------------------------------------------------------------------------


async def start_session(
    db: AsyncSession, user: User, data: SessionStart
) -> tuple[WorkoutSessionOut, bool]:
    """Returns (session, created). Retrying with the same client_id returns the same session."""
    existing = await repo.session_by_client_id(db, user.id, data.client_id)
    if existing is not None:
        return await _session_out(db, user, existing), False
    active = await repo.in_progress_session(db, user.id)
    if active is not None:
        raise AppError(
            "ACTIVE_SESSION_EXISTS",
            "You already have a workout in progress. Finish or discard it first.",
            409,
            details=[{"field": "session_id", "issue": str(active.id)}],
        )

    name = data.name.strip() if data.name else "Workout"
    exercise_ids: list[UUID] = []
    if data.plan_day_id is not None:
        day = await repo.owned_plan_day(db, user.id, data.plan_day_id)
        if day is None:
            raise not_found("Plan day not found.")
        name = data.name.strip() if data.name else day.name
        exercise_ids = [pe.exercise_id for pe in day.exercises]

    session = WorkoutSession(
        user_id=user.id,
        client_id=data.client_id,
        plan_day_id=data.plan_day_id,
        name=name,
        session_date=user_today(await users.get_profile(db, user.id)),
        started_at=datetime.now(UTC),
        exercise_ids=exercise_ids,
        sets=[],
    )
    db.add(session)
    try:
        await db.commit()
    except IntegrityError:
        # A concurrent start with the same client_id won the race.
        await db.rollback()
        existing = await repo.session_by_client_id(db, user.id, data.client_id)
        if existing is None:
            raise AppError(
                "ACTIVE_SESSION_EXISTS", "You already have a workout in progress.", 409
            ) from None
        return await _session_out(db, user, existing), False
    return await _session_out(db, user, await _owned_session(db, user, session.id)), True


async def active_session(db: AsyncSession, user: User) -> WorkoutSessionOut | None:
    session = await repo.in_progress_session(db, user.id)
    return await _session_out(db, user, session) if session else None


async def get_session(db: AsyncSession, user: User, session_id: UUID) -> WorkoutSessionOut:
    return await _session_out(db, user, await _owned_session(db, user, session_id))


async def update_session(
    db: AsyncSession, user: User, session_id: UUID, data: SessionUpdate
) -> WorkoutSessionOut:
    session = await _owned_session(db, user, session_id)
    if data.name is not None:
        session.name = data.name.strip()
    if data.notes is not None:
        session.notes = data.notes
    if data.exercise_ids is not None:
        _require_in_progress(session)
        wanted = list(dict.fromkeys(data.exercise_ids))
        found = await repo.exercises_by_id(db, user.id, wanted)
        if len(found) != len(wanted):
            raise AppError("VALIDATION_ERROR", "One of the exercises isn't available.", 422)
        logged = {s.exercise_id for s in session.sets}
        if missing := logged - set(wanted):
            raise AppError(
                "EXERCISE_HAS_SETS",
                "Delete the logged sets before removing that exercise.",
                409,
                details=[{"field": "exercise_ids", "issue": str(next(iter(missing)))}],
            )
        session.exercise_ids = wanted
        for s in session.sets:
            s.exercise_order = wanted.index(s.exercise_id)
    await db.commit()
    return await get_session(db, user, session_id)


def _validate_set(exercise: Exercise, data: SetUpsert) -> None:
    def missing(field: str, message: str) -> AppError:
        return AppError(
            "INVALID_SET", message, 422, details=[{"field": field, "issue": "required"}]
        )

    match exercise.tracking_type:
        case TrackingType.WEIGHT_REPS:
            if data.reps is None or data.reps < 1:
                raise missing("reps", "Enter the reps you did.")
            if data.weight_kg is None:
                raise missing("weight_kg", "Enter the weight (0 for bodyweight).")
        case TrackingType.REPS:
            if data.reps is None or data.reps < 1:
                raise missing("reps", "Enter the reps you did.")
        case TrackingType.DURATION:
            if not data.duration_seconds:
                raise missing("duration_seconds", "Enter how long you held or did it.")
        case TrackingType.DISTANCE_DURATION:
            if not data.duration_seconds and not data.distance_m:
                raise missing("distance_m", "Enter a distance or a time.")


async def upsert_set(
    db: AsyncSession, user: User, session_id: UUID, set_id: UUID, data: SetUpsert
) -> SetResult:
    """Idempotent: the client generates set_id, so a retried request updates the same set."""
    session = await _owned_session(db, user, session_id)
    _require_in_progress(session)
    exercise = (await repo.exercises_by_id(db, user.id, [data.exercise_id])).get(data.exercise_id)
    if exercise is None:
        raise not_found("Exercise not found.")
    _validate_set(exercise, data)

    existing = await db.get(ExerciseSet, set_id)
    if existing is not None and existing.session_id != session.id:
        raise AppError("CONFLICT", "That set id is already used.", 409)
    if data.exercise_id not in session.exercise_ids:
        session.exercise_ids = [*session.exercise_ids, data.exercise_id]

    row = existing or ExerciseSet(id=set_id, session_id=session.id, user_id=user.id)
    row.exercise_id = data.exercise_id
    row.exercise_order = session.exercise_ids.index(data.exercise_id)
    row.set_number = data.set_number
    row.set_type = data.set_type
    row.weight_kg = data.weight_kg if exercise.tracking_type is TrackingType.WEIGHT_REPS else None
    row.reps = data.reps
    row.duration_seconds = data.duration_seconds
    row.distance_m = data.distance_m
    row.rpe = data.rpe
    row.notes = data.notes
    if existing is None:
        row.completed_at = datetime.now(UTC)
        db.add(row)
    await db.commit()

    # Live feedback: would this set beat a best from earlier sessions?
    previous = await repo.previous_bests(db, user.id, exercise.id, exclude_session=session.id)
    candidates = [
        c
        for c in training_math.session_bests([set_data(row)], exercise.tracking_type)
        if c.set_index is not None
    ]
    beats = [
        c.record_type
        for c, prev in training_math.new_records(candidates, previous)
        if prev is not None
    ]
    return SetResult(set=set_out(row), beats=beats)


async def delete_set(db: AsyncSession, user: User, session_id: UUID, set_id: UUID) -> None:
    session = await _owned_session(db, user, session_id)
    _require_in_progress(session)
    row = await db.get(ExerciseSet, set_id)
    if row is None or row.session_id != session.id:
        raise not_found("Set not found.")
    await db.delete(row)
    await db.commit()


async def complete_session(db: AsyncSession, user: User, session_id: UUID) -> CompletionOut:
    session = await _owned_session(db, user, session_id)
    _require_in_progress(session)
    if not session.sets:
        raise AppError(
            "EMPTY_WORKOUT", "Log at least one set, or discard this workout instead.", 422
        )
    now = datetime.now(UTC)
    exercises = await repo.exercises_by_id(db, user.id, list({s.exercise_id for s in session.sets}))

    weighted = [
        s
        for s in session.sets
        if exercises[s.exercise_id].tracking_type is TrackingType.WEIGHT_REPS
    ]
    session.total_volume_kg = training_math.total_volume([set_data(s) for s in weighted])
    session.ended_at = now
    session.duration_seconds = min(
        int((now - session.started_at).total_seconds()), MAX_SESSION_SECONDS
    )
    session.status = SessionStatus.COMPLETED

    new_records: list[PersonalRecord] = []
    for exercise_id, exercise in exercises.items():
        sets = [s for s in session.sets if s.exercise_id == exercise_id]
        previous = await repo.previous_bests(db, user.id, exercise_id, exclude_session=session.id)
        candidates = training_math.session_bests(
            [set_data(s) for s in sets], exercise.tracking_type
        )
        for candidate, prev in training_math.new_records(candidates, previous):
            record = PersonalRecord(
                user_id=user.id,
                exercise_id=exercise_id,
                record_type=candidate.record_type,
                value=candidate.value,
                previous_value=prev,
                weight_kg=candidate.weight_kg,
                reps=candidate.reps,
                set_id=sets[candidate.set_index].id if candidate.set_index is not None else None,
                session_id=session.id,
                achieved_at=now,
            )
            db.add(record)
            new_records.append(record)
    if new_records:
        names = sorted({exercises[r.exercise_id].name for r in new_records})
        count = len(new_records)
        await notification_service.notify(
            db,
            user.id,
            NotificationType.PR,
            title="New personal record" if count == 1 else f"{count} new personal records",
            body=f"In today's workout: {', '.join(names)}.",
            link="/workouts/records",
            dedupe_key=f"pr:{session.id}",
        )
    await db.commit()

    unlocked = await achievement_service.evaluate(db, user, achievement_service.WORKOUT_METRICS)
    beaten = [record_out(r) for r in await repo.records_for_session(db, session.id)]
    return CompletionOut(
        session=await get_session(db, user, session.id),
        sets_count=len(session.sets),
        new_records=beaten,
        achievements=unlocked,
    )


async def delete_session(db: AsyncSession, user: User, session_id: UUID) -> None:
    """Discards an in-progress workout, or deletes a finished one and the records it set."""
    await db.delete(await _owned_session(db, user, session_id))
    await db.commit()


# --- History, records, today ------------------------------------------------------------------


async def history(
    db: AsyncSession,
    user: User,
    *,
    exercise_id: UUID | None,
    muscle: str | None,
    limit: int,
    offset: int,
) -> HistoryPage:
    sessions, total = await repo.completed_sessions_page(
        db, user.id, exercise_id=exercise_id, muscle=muscle, limit=limit, offset=offset
    )
    return HistoryPage(items=await _summary(db, user, sessions), total=total)


def _current_records(rows: Sequence[PersonalRecord]) -> dict[UUID, list[PersonalRecord]]:
    """Latest row per (exercise, record type): rows are only added when a best is beaten."""
    seen: set[tuple[UUID, str]] = set()
    by_exercise: dict[UUID, list[PersonalRecord]] = {}
    for r in rows:  # newest first
        key = (r.exercise_id, r.record_type.value)
        if key not in seen:
            seen.add(key)
            by_exercise.setdefault(r.exercise_id, []).append(r)
    return by_exercise


async def exercise_history(db: AsyncSession, user: User, slug: str) -> ExerciseHistory:
    exercise = await _exercise_or_404(db, user, slug)
    recent = await repo.recent_exercise_sessions(
        db, user.id, exercise.id, exclude_session=None, limit=50
    )
    sessions = []
    for session, sets in recent:
        data = [set_data(s) for s in sets]
        working = [d for d in data if training_math.counts_toward_volume(d)]
        one_rms = [training_math.estimated_1rm(d.weight_kg, d.reps) for d in working]
        sessions.append(
            ExerciseSessionHistory(
                session_id=session.id,
                session_date=session.session_date,
                sets=[set_out(s) for s in sets],
                volume_kg=float(training_math.total_volume(data)),
                best_weight_kg=_f(max((d.weight_kg for d in working if d.weight_kg), default=None)),
                best_reps=max((d.reps for d in working if d.reps), default=None),
                est_1rm=_f(max((v for v in one_rms if v is not None), default=None)),
            )
        )
    rows = [r for r in await repo.records_for_user(db, user.id) if r.exercise_id == exercise.id]
    current = _current_records(rows).get(exercise.id, [])
    return ExerciseHistory(
        exercise=exercise_out(exercise),
        sessions=sessions,
        records=[record_out(r) for r in current],
    )


async def records(db: AsyncSession, user: User) -> RecordsOut:
    rows = await repo.records_for_user(db, user.id)
    current = _current_records(rows)
    return RecordsOut(
        exercises=[
            ExerciseRecords(
                exercise=exercise_brief(rs[0].exercise), records=[record_out(r) for r in rs]
            )
            for rs in current.values()
        ],
        timeline=[record_out(r) for r in rows if r.previous_value is not None][:30],
    )


async def week_stats(db: AsyncSession, user: User) -> WeekStats:
    today = user_today(await users.get_profile(db, user.id))
    dates = await streaks.completed_workout_dates(db, user.id, today - timedelta(days=730))
    target = await achievement_service.weekly_target(db, user)
    completed, streak = streaks.weekly_streak(dates, today, target)
    return WeekStats(completed=completed, target=target, streak_weeks=streak)


async def today(db: AsyncSession, user: User) -> TodayOut:
    day_date = user_today(await users.get_profile(db, user.id))
    weekday = day_date.weekday()
    plan = await repo.active_plan(db, user.id)
    day = next((d for d in plan.days if d.weekday == weekday), None) if plan else None

    blocks = []
    if day and not day.is_rest_day:
        for pe in day.exercises:
            target = Target(
                sets=pe.target_sets,
                reps_min=pe.target_reps_min,
                reps_max=pe.target_reps_max,
                rest_seconds=pe.rest_seconds,
            )
            blocks.append(
                await _exercise_context(db, user, pe.exercise, target, exclude_session=None)
            )

    active = await repo.in_progress_session(db, user.id)
    todays, _ = await repo.completed_sessions_page(
        db, user.id, exercise_id=None, muscle=None, limit=5, offset=0
    )
    all_records = await repo.records_for_user(db, user.id)
    return TodayOut(
        date=day_date,
        weekday=weekday,
        plan=plan_out(plan) if plan else None,
        day=day_out(day) if day else None,
        exercises=blocks,
        active_session=(await _summary(db, user, [active]))[0] if active else None,
        completed_today=await _summary(db, user, [s for s in todays if s.session_date == day_date]),
        week=await week_stats(db, user),
        recent_records=[record_out(r) for r in all_records if r.previous_value is not None][:3],
    )


@dataclass
class _WeekTotals:
    workouts: int = 0
    sets: int = 0
    volume: Decimal = Decimal(0)


async def analytics(db: AsyncSession, user: User, weeks: int) -> WorkoutAnalytics:
    today = user_today(await users.get_profile(db, user.id))
    first_week = streaks.week_start(today) - timedelta(weeks=weeks - 1)
    sessions, _ = await repo.completed_sessions_page(
        db, user.id, exercise_id=None, muscle=None, limit=1000, offset=0
    )
    sessions = [s for s in sessions if s.session_date >= first_week]
    exercise_ids = list({s.exercise_id for session in sessions for s in session.sets})
    exercises = await repo.exercises_by_id(db, user.id, exercise_ids)

    per_week = {first_week + timedelta(weeks=i): _WeekTotals() for i in range(weeks)}
    muscle_names: dict[str, str] = {}
    muscle_sets: dict[str, int] = {}
    lift_points: dict[UUID, list[LiftPoint]] = {}
    for session in sorted(sessions, key=lambda s: (s.session_date, s.started_at)):
        working = [s for s in session.sets if training_math.counts_toward_volume(set_data(s))]
        totals = per_week.get(streaks.week_start(session.session_date))
        if totals is not None:
            totals.workouts += 1
            totals.sets += len(working)
            totals.volume += session.total_volume_kg or Decimal(0)
        best: dict[UUID, Decimal] = {}
        for s in working:
            exercise = exercises.get(s.exercise_id)
            if exercise is None:
                continue
            muscle = exercise.primary_muscle
            muscle_names[muscle.slug] = muscle.name
            muscle_sets[muscle.slug] = muscle_sets.get(muscle.slug, 0) + 1
            one_rm = training_math.estimated_1rm(s.weight_kg, s.reps)
            if one_rm is not None and one_rm > best.get(s.exercise_id, Decimal(0)):
                best[s.exercise_id] = one_rm
        for exercise_id, value in best.items():
            lift_points.setdefault(exercise_id, []).append(
                LiftPoint(date=session.session_date, est_1rm=float(value))
            )

    target = await achievement_service.weekly_target(db, user)
    current_week = streaks.week_start(today)
    top = sorted(lift_points.items(), key=lambda item: len(item[1]), reverse=True)[:3]
    return WorkoutAnalytics(
        weeks=[
            WeekTraining(week_start=w, workouts=t.workouts, sets=t.sets, volume_kg=float(t.volume))
            for w, t in per_week.items()
        ],
        muscle_groups=sorted(
            (MuscleGroupSets(slug=k, name=muscle_names[k], sets=n) for k, n in muscle_sets.items()),
            key=lambda m: m.sets,
            reverse=True,
        ),
        top_lifts=[
            LiftTrend(exercise=exercise_brief(exercises[eid]), points=points) for eid, points in top
        ],
        weekly_target=target,
        # The current week isn't over, so it only counts toward the total once it's done.
        weeks_on_target=sum(
            1 for w, t in per_week.items() if w < current_week and t.workouts >= target
        ),
    )
