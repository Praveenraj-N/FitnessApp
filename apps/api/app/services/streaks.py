"""Streaks computed on the fly from logged dates (all dates are the user's local dates)."""

from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import SessionStatus
from app.models.workouts import WorkoutSession
from app.repositories import food_logs


async def food_logging_streak(db: AsyncSession, user_id: UUID, today: date) -> int:
    """Consecutive days with at least one food entry. Survives until today ends."""
    dates = set(await food_logs.logged_dates(db, user_id, today - timedelta(days=400)))
    day = today if today in dates else today - timedelta(days=1)
    streak = 0
    while day in dates:
        streak += 1
        day -= timedelta(days=1)
    return streak


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def completed_workout_dates(db: AsyncSession, user_id: UUID, since: date) -> list[date]:
    result = await db.execute(
        select(WorkoutSession.session_date).where(
            WorkoutSession.user_id == user_id,
            WorkoutSession.status == SessionStatus.COMPLETED,
            WorkoutSession.session_date >= since,
        )
    )
    return list(result.scalars())


def weekly_streak(dates: list[date], today: date, target: int) -> tuple[int, int]:
    """(workouts this week, consecutive weeks meeting `target`).

    Rest days are normal in training, so the streak is counted in weeks, not days. The current
    week counts once it meets the target; until then the streak runs to last week.
    """
    per_week: dict[date, int] = {}
    for d in dates:
        per_week[week_start(d)] = per_week.get(week_start(d), 0) + 1
    current = week_start(today)
    this_week = per_week.get(current, 0)
    week = current if this_week >= target else current - timedelta(days=7)
    streak = 0
    while per_week.get(week, 0) >= target:
        streak += 1
        week -= timedelta(days=7)
    return this_week, streak
