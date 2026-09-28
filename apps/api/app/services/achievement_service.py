"""Achievements: counters compared against each achievement's threshold."""

from collections.abc import Awaitable, Callable, Iterable
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.achievements import Achievement, UserAchievement
from app.models.enums import NotificationType, SessionStatus
from app.models.nutrition import FoodLog
from app.models.user import User
from app.models.workouts import PersonalRecord, WorkoutSession
from app.repositories import users
from app.repositories import workouts as workout_repo
from app.schemas.workouts import AchievementOut
from app.services import notification_service, streaks
from app.services.user_service import user_today

Metric = Callable[[AsyncSession, User, date], Awaitable[int]]


async def _workouts_completed(db: AsyncSession, user: User, _today: date) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(WorkoutSession)
            .where(
                WorkoutSession.user_id == user.id,
                WorkoutSession.status == SessionStatus.COMPLETED,
            )
        )
        or 0
    )


async def _prs_set(db: AsyncSession, user: User, _today: date) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(PersonalRecord)
            .where(PersonalRecord.user_id == user.id, PersonalRecord.previous_value.is_not(None))
        )
        or 0
    )


async def weekly_target(db: AsyncSession, user: User) -> int:
    plan = await workout_repo.active_plan(db, user.id)
    if plan is not None:
        training_days = sum(1 for d in plan.days if not d.is_rest_day and d.exercises)
        if training_days:
            return training_days
    profile = await users.get_profile(db, user.id)
    return max(1, profile.workout_days_per_week if profile else 3)


async def _workout_week_streak(db: AsyncSession, user: User, today: date) -> int:
    dates = await streaks.completed_workout_dates(db, user.id, today - timedelta(days=730))
    _, streak = streaks.weekly_streak(dates, today, await weekly_target(db, user))
    return streak


async def _food_entries(db: AsyncSession, user: User, _today: date) -> int:
    return (
        await db.scalar(select(func.count()).select_from(FoodLog).where(FoodLog.user_id == user.id))
        or 0
    )


async def _food_log_streak(db: AsyncSession, user: User, today: date) -> int:
    return await streaks.food_logging_streak(db, user.id, today)


METRICS: dict[str, Metric] = {
    "workouts_completed": _workouts_completed,
    "prs_set": _prs_set,
    "workout_week_streak": _workout_week_streak,
    "food_entries": _food_entries,
    "food_log_streak": _food_log_streak,
}
WORKOUT_METRICS = ("workouts_completed", "prs_set", "workout_week_streak")
FOOD_METRICS = ("food_entries", "food_log_streak")


def _out(
    achievement: Achievement, progress: int, unlocked: UserAchievement | None
) -> AchievementOut:
    return AchievementOut(
        code=achievement.code,
        name=achievement.name,
        description=achievement.description,
        icon=achievement.icon,
        threshold=achievement.threshold,
        progress=min(progress, achievement.threshold),
        unlocked_at=unlocked.unlocked_at if unlocked else None,
    )


async def evaluate(db: AsyncSession, user: User, metrics: Iterable[str]) -> list[AchievementOut]:
    """Unlocks any achievements on these metrics that are now reached; returns the new ones."""
    wanted = set(metrics)
    today = user_today(await users.get_profile(db, user.id))
    have = set(
        (
            await db.execute(
                select(UserAchievement.achievement_id).where(UserAchievement.user_id == user.id)
            )
        ).scalars()
    )
    candidates = [
        a
        for a in (await db.execute(select(Achievement).order_by(Achievement.sort_order))).scalars()
        if a.metric in wanted and a.id not in have
    ]
    values: dict[str, int] = {}
    unlocked: list[AchievementOut] = []
    for achievement in candidates:
        if achievement.metric not in values:
            values[achievement.metric] = await METRICS[achievement.metric](db, user, today)
        if values[achievement.metric] >= achievement.threshold:
            row = UserAchievement(user_id=user.id, achievement_id=achievement.id)
            db.add(row)
            await db.flush()
            await db.refresh(row)
            unlocked.append(_out(achievement, values[achievement.metric], row))
            await notification_service.notify(
                db,
                user.id,
                NotificationType.ACHIEVEMENT,
                title=f"Achievement unlocked: {achievement.name}",
                body=achievement.description,
                link="/workouts/records",
                dedupe_key=f"achievement:{achievement.code}",
            )
    if unlocked:
        await db.commit()
    return unlocked


async def list_achievements(db: AsyncSession, user: User) -> list[AchievementOut]:
    today = user_today(await users.get_profile(db, user.id))
    earned = {
        ua.achievement_id: ua
        for ua in (
            await db.execute(select(UserAchievement).where(UserAchievement.user_id == user.id))
        )
        .unique()
        .scalars()
    }
    values = {name: await metric(db, user, today) for name, metric in METRICS.items()}
    achievements = (
        await db.execute(select(Achievement).order_by(Achievement.sort_order))
    ).scalars()
    return [_out(a, values.get(a.metric, 0), earned.get(a.id)) for a in achievements]
