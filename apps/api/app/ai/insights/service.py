"""Builds the insight snapshot from the person's data and runs the rules."""

from datetime import timedelta

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.insights.rules import DayFood, Insight, Lift, Snapshot, evaluate
from app.models.nutrition import FoodLog
from app.models.user import User
from app.repositories import users
from app.repositories import workouts as workout_repo
from app.services import nutrition_service, progress_service, workout_service
from app.services.user_service import user_today


async def snapshot(db: AsyncSession, user: User) -> Snapshot:
    profile = await users.get_profile(db, user.id)
    today = user_today(profile)
    # Complete days only: today is still being logged.
    food = await nutrition_service.analytics(
        db, user, today - timedelta(days=7), today - timedelta(days=1)
    )
    training = await workout_service.analytics(db, user, 8)
    week = await workout_service.week_stats(db, user)
    last = await workout_service.history(db, user, exercise_id=None, muscle=None, limit=1, offset=0)
    weight = await progress_service.weight_series(db, user, 35)
    records = await workout_service.records(db, user)
    return Snapshot(
        today=today,
        goal=profile.fitness_goal if profile else None,
        diet=profile.diet_preference if profile else None,
        food_days=[
            DayFood(d.date, d.calories, d.protein_g, d.target_calories, d.target_protein_g)
            for d in food.days
            if d.calories > 0
        ],
        ever_logged_food=bool(await db.scalar(select(exists().where(FoodLog.user_id == user.id)))),
        last_workout=last.items[0].session_date if last.items else None,
        workouts_this_week=week.completed,
        weekly_target=week.target,
        has_plan=await workout_repo.active_plan(db, user.id) is not None,
        lifts=[
            Lift(t.exercise.name, [(p.date, p.est_1rm) for p in t.points])
            for t in training.top_lifts
        ],
        weekly_rate_kg=weight.weekly_rate_kg,
        records_last_7_days=sum(
            1 for r in records.timeline if r.achieved_at.date() >= today - timedelta(days=7)
        ),
    )


async def insights(db: AsyncSession, user: User) -> list[Insight]:
    return evaluate(await snapshot(db, user))
