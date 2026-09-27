from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.goal import Goal


async def current(db: AsyncSession, user_id: UUID, on: date) -> Goal | None:
    result = await db.execute(
        select(Goal)
        .where(Goal.user_id == user_id, Goal.effective_from <= on)
        .order_by(Goal.effective_from.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_for_date(db: AsyncSession, user_id: UUID, effective_from: date) -> Goal | None:
    result = await db.execute(
        select(Goal).where(Goal.user_id == user_id, Goal.effective_from == effective_from)
    )
    return result.scalar_one_or_none()


async def history(db: AsyncSession, user_id: UUID, limit: int = 50) -> list[Goal]:
    result = await db.execute(
        select(Goal)
        .where(Goal.user_id == user_id)
        .order_by(Goal.effective_from.desc())
        .limit(limit)
    )
    return list(result.scalars())
