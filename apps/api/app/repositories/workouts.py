from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ColumnElement, and_, any_, case, func, literal, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import Difficulty, Equipment, PRType, SessionStatus
from app.models.workouts import (
    Exercise,
    ExerciseSet,
    MuscleGroup,
    PersonalRecord,
    WorkoutPlan,
    WorkoutPlanDay,
    WorkoutSession,
)

WORD_SIMILARITY_THRESHOLD = 0.45


def exercise_visible_to(user_id: UUID) -> ColumnElement[bool]:
    return and_(
        Exercise.is_active.is_(True),
        or_(Exercise.created_by_user_id.is_(None), Exercise.created_by_user_id == user_id),
    )


async def search_exercises(
    db: AsyncSession,
    user_id: UUID,
    query: str | None,
    *,
    muscle: str | None,
    equipment: Equipment | None,
    difficulty: Difficulty | None,
    limit: int,
    offset: int,
) -> tuple[list[Exercise], int]:
    conditions: list[ColumnElement[bool]] = [exercise_visible_to(user_id)]
    order: list[ColumnElement[object]] = []
    q = (query or "").strip().lower()
    if q:
        await db.execute(
            text(f"SET LOCAL pg_trgm.word_similarity_threshold = {WORD_SIMILARITY_THRESHOLD}")
        )
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(
            or_(
                Exercise.search_text.ilike(f"%{escaped}%", escape="\\"),
                literal(q).op("<%")(Exercise.search_text),
            )
        )
        name = func.lower(Exercise.name)
        order = [
            case(
                (name == q, 0),
                (literal(q) == any_(Exercise.aliases), 0),
                (name.startswith(q, autoescape=True), 1),
                else_=2,
            ),
            func.word_similarity(q, Exercise.search_text).desc(),
        ]
    if muscle:
        group = select(MuscleGroup.id).where(MuscleGroup.slug == muscle).scalar_subquery()
        conditions.append(Exercise.primary_muscle_group_id == group)
    if equipment:
        conditions.append(Exercise.equipment == equipment)
    if difficulty:
        conditions.append(Exercise.difficulty == difficulty)
    base = select(Exercise).where(*conditions)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    result = await db.execute(base.order_by(*order, Exercise.name).limit(limit).offset(offset))
    return list(result.unique().scalars()), total


async def exercise_by_slug(db: AsyncSession, user_id: UUID, slug: str) -> Exercise | None:
    result = await db.execute(
        select(Exercise).where(Exercise.slug == slug, exercise_visible_to(user_id))
    )
    return result.unique().scalar_one_or_none()


async def exercises_by_id(
    db: AsyncSession, user_id: UUID, ids: Sequence[UUID]
) -> dict[UUID, Exercise]:
    if not ids:
        return {}
    result = await db.execute(
        select(Exercise).where(Exercise.id.in_(ids), exercise_visible_to(user_id))
    )
    return {e.id: e for e in result.unique().scalars()}


async def muscle_groups(db: AsyncSession) -> list[MuscleGroup]:
    result = await db.execute(select(MuscleGroup).order_by(MuscleGroup.sort_order))
    return list(result.scalars())


async def muscle_group_by_slug(db: AsyncSession, slug: str) -> MuscleGroup | None:
    result = await db.execute(select(MuscleGroup).where(MuscleGroup.slug == slug))
    return result.scalar_one_or_none()


async def templates(db: AsyncSession) -> list[WorkoutPlan]:
    result = await db.execute(
        select(WorkoutPlan).where(WorkoutPlan.is_template.is_(True)).order_by(WorkoutPlan.slug)
    )
    return list(result.scalars())


async def user_plans(db: AsyncSession, user_id: UUID) -> list[WorkoutPlan]:
    result = await db.execute(
        select(WorkoutPlan)
        .where(WorkoutPlan.user_id == user_id)
        .order_by(WorkoutPlan.is_active.desc(), WorkoutPlan.created_at.desc())
    )
    return list(result.scalars())


async def plan_visible(db: AsyncSession, user_id: UUID, plan_id: UUID) -> WorkoutPlan | None:
    """A template or one of the user's own plans."""
    result = await db.execute(
        select(WorkoutPlan)
        .where(
            WorkoutPlan.id == plan_id,
            or_(WorkoutPlan.is_template.is_(True), WorkoutPlan.user_id == user_id),
        )
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def active_plan(db: AsyncSession, user_id: UUID) -> WorkoutPlan | None:
    result = await db.execute(
        select(WorkoutPlan).where(WorkoutPlan.user_id == user_id, WorkoutPlan.is_active.is_(True))
    )
    return result.scalar_one_or_none()


async def owned_plan_day(db: AsyncSession, user_id: UUID, day_id: UUID) -> WorkoutPlanDay | None:
    result = await db.execute(
        select(WorkoutPlanDay)
        .join(WorkoutPlan, WorkoutPlan.id == WorkoutPlanDay.plan_id)
        .where(WorkoutPlanDay.id == day_id, WorkoutPlan.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def session_by_client_id(
    db: AsyncSession, user_id: UUID, client_id: UUID
) -> WorkoutSession | None:
    result = await db.execute(
        select(WorkoutSession).where(
            WorkoutSession.user_id == user_id, WorkoutSession.client_id == client_id
        )
    )
    return result.scalar_one_or_none()


async def in_progress_session(db: AsyncSession, user_id: UUID) -> WorkoutSession | None:
    result = await db.execute(
        select(WorkoutSession).where(
            WorkoutSession.user_id == user_id,
            WorkoutSession.status == SessionStatus.IN_PROGRESS,
        )
    )
    return result.scalar_one_or_none()


async def owned_session(db: AsyncSession, user_id: UUID, session_id: UUID) -> WorkoutSession | None:
    result = await db.execute(
        select(WorkoutSession)
        .where(WorkoutSession.id == session_id, WorkoutSession.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def recent_exercise_sessions(
    db: AsyncSession,
    user_id: UUID,
    exercise_id: UUID,
    *,
    exclude_session: UUID | None,
    limit: int,
) -> list[tuple[WorkoutSession, list[ExerciseSet]]]:
    """The last `limit` completed sessions that included the exercise, newest first."""
    session_filter = [
        WorkoutSession.user_id == user_id,
        WorkoutSession.status == SessionStatus.COMPLETED,
        WorkoutSession.id.in_(
            select(ExerciseSet.session_id).where(
                ExerciseSet.user_id == user_id, ExerciseSet.exercise_id == exercise_id
            )
        ),
    ]
    if exclude_session is not None:
        session_filter.append(WorkoutSession.id != exclude_session)
    sessions = list(
        (
            await db.execute(
                select(WorkoutSession)
                .where(*session_filter)
                .order_by(WorkoutSession.session_date.desc(), WorkoutSession.started_at.desc())
                .limit(limit)
            )
        ).scalars()
    )
    return [(s, [x for x in s.sets if x.exercise_id == exercise_id]) for s in sessions]


async def previous_bests(
    db: AsyncSession, user_id: UUID, exercise_id: UUID, *, exclude_session: UUID | None
) -> dict[PRType, Decimal]:
    stmt = (
        select(PersonalRecord.record_type, func.max(PersonalRecord.value))
        .where(PersonalRecord.user_id == user_id, PersonalRecord.exercise_id == exercise_id)
        .group_by(PersonalRecord.record_type)
    )
    if exclude_session is not None:
        stmt = stmt.where(PersonalRecord.session_id != exclude_session)
    return {row[0]: row[1] for row in (await db.execute(stmt)).all()}


async def records_for_user(db: AsyncSession, user_id: UUID) -> list[PersonalRecord]:
    result = await db.execute(
        select(PersonalRecord)
        .where(PersonalRecord.user_id == user_id)
        .order_by(PersonalRecord.achieved_at.desc(), PersonalRecord.id)
    )
    return list(result.unique().scalars())


async def records_for_session(db: AsyncSession, session_id: UUID) -> list[PersonalRecord]:
    result = await db.execute(
        select(PersonalRecord)
        .where(PersonalRecord.session_id == session_id, PersonalRecord.previous_value.is_not(None))
        .order_by(PersonalRecord.achieved_at)
    )
    return list(result.unique().scalars())


async def completed_sessions_page(
    db: AsyncSession,
    user_id: UUID,
    *,
    exercise_id: UUID | None,
    muscle: str | None,
    limit: int,
    offset: int,
) -> tuple[list[WorkoutSession], int]:
    conditions: list[ColumnElement[bool]] = [
        WorkoutSession.user_id == user_id,
        WorkoutSession.status == SessionStatus.COMPLETED,
    ]
    if exercise_id is not None:
        conditions.append(
            WorkoutSession.id.in_(
                select(ExerciseSet.session_id).where(ExerciseSet.exercise_id == exercise_id)
            )
        )
    if muscle:
        conditions.append(
            WorkoutSession.id.in_(
                select(ExerciseSet.session_id)
                .join(Exercise, Exercise.id == ExerciseSet.exercise_id)
                .join(MuscleGroup, MuscleGroup.id == Exercise.primary_muscle_group_id)
                .where(MuscleGroup.slug == muscle)
            )
        )
    base = select(WorkoutSession).where(*conditions)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    result = await db.execute(
        base.order_by(WorkoutSession.session_date.desc(), WorkoutSession.started_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars()), total


async def record_counts(db: AsyncSession, session_ids: Sequence[UUID]) -> dict[UUID, int]:
    if not session_ids:
        return {}
    result = await db.execute(
        select(PersonalRecord.session_id, func.count())
        .where(
            PersonalRecord.session_id.in_(session_ids), PersonalRecord.previous_value.is_not(None)
        )
        .group_by(PersonalRecord.session_id)
    )
    return {row[0]: row[1] for row in result.all()}
