from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import MealType
from app.models.nutrition import FoodLog


async def for_day(db: AsyncSession, user_id: UUID, day: date) -> list[FoodLog]:
    result = await db.execute(
        select(FoodLog)
        .where(FoodLog.user_id == user_id, FoodLog.log_date == day)
        .order_by(FoodLog.logged_at, FoodLog.id)
    )
    return list(result.scalars())


async def for_meal(
    db: AsyncSession, user_id: UUID, day: date, meal_type: MealType | None
) -> list[FoodLog]:
    stmt = select(FoodLog).where(FoodLog.user_id == user_id, FoodLog.log_date == day)
    if meal_type is not None:
        stmt = stmt.where(FoodLog.meal_type == meal_type)
    result = await db.execute(stmt.order_by(FoodLog.logged_at, FoodLog.id))
    return list(result.scalars())


async def get_owned(db: AsyncSession, user_id: UUID, log_id: UUID) -> FoodLog | None:
    result = await db.execute(
        select(FoodLog).where(FoodLog.id == log_id, FoodLog.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def logged_dates(db: AsyncSession, user_id: UUID, since: date) -> list[date]:
    result = await db.execute(
        select(FoodLog.log_date)
        .where(FoodLog.user_id == user_id, FoodLog.log_date >= since)
        .distinct()
        .order_by(FoodLog.log_date.desc())
    )
    return list(result.scalars())


@dataclass(frozen=True)
class DayRow:
    day: date
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float


async def daily_totals(db: AsyncSession, user_id: UUID, start: date, end: date) -> list[DayRow]:
    result = await db.execute(
        select(
            FoodLog.log_date,
            func.coalesce(func.sum(FoodLog.calories), 0),
            func.coalesce(func.sum(FoodLog.protein_g), 0),
            func.coalesce(func.sum(FoodLog.carbs_g), 0),
            func.coalesce(func.sum(FoodLog.fat_g), 0),
            func.coalesce(func.sum(FoodLog.fiber_g), 0),
        )
        .where(FoodLog.user_id == user_id, FoodLog.log_date.between(start, end))
        .group_by(FoodLog.log_date)
        .order_by(FoodLog.log_date)
    )
    return [DayRow(r[0], *(float(v or 0) for v in r[1:])) for r in result.all()]


@dataclass(frozen=True)
class UsageRow:
    food_id: UUID
    serving_id: UUID | None
    quantity: float
    meal_type: MealType
    last_logged_at: datetime
    times_logged: int


async def usage(
    db: AsyncSession, user_id: UUID, since: date, *, order: str, limit: int
) -> list[UsageRow]:
    """Per food: the most recent portion used, when, and how often (since `since`).

    order="recent" sorts by last use; order="frequent" by count.
    """
    ranked = (
        select(
            FoodLog.food_id,
            FoodLog.serving_id,
            FoodLog.quantity,
            FoodLog.meal_type,
            FoodLog.logged_at,
            func.row_number()
            .over(partition_by=FoodLog.food_id, order_by=FoodLog.logged_at.desc())
            .label("rn"),
            func.count().over(partition_by=FoodLog.food_id).label("times"),
        )
        .where(
            FoodLog.user_id == user_id,
            FoodLog.food_id.is_not(None),
            FoodLog.log_date >= since,
        )
        .subquery()
    )
    sort = (
        [ranked.c.logged_at.desc()]
        if order == "recent"
        else [ranked.c.times.desc(), ranked.c.logged_at.desc()]
    )
    result = await db.execute(select(ranked).where(ranked.c.rn == 1).order_by(*sort).limit(limit))
    return [
        UsageRow(
            food_id=r.food_id,
            serving_id=r.serving_id,
            quantity=float(r.quantity),
            meal_type=r.meal_type,
            last_logged_at=r.logged_at,
            times_logged=r.times,
        )
        for r in result.all()
    ]
