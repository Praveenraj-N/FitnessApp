from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import UserSession


async def get_by_refresh_hash(db: AsyncSession, token_hash: bytes) -> UserSession | None:
    result = await db.execute(
        select(UserSession).where(UserSession.refresh_token_hash == token_hash).with_for_update()
    )
    return result.scalar_one_or_none()


async def is_family_active(db: AsyncSession, family_id: UUID, user_id: UUID) -> bool:
    result = await db.execute(
        select(UserSession.id)
        .where(
            UserSession.family_id == family_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .limit(1)
    )
    return result.first() is not None


async def revoke_family(db: AsyncSession, family_id: UUID, at: datetime) -> None:
    await db.execute(
        update(UserSession)
        .where(UserSession.family_id == family_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=at)
    )


async def revoke_all_for_user(
    db: AsyncSession, user_id: UUID, at: datetime, except_family: UUID | None = None
) -> None:
    stmt = update(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
    )
    if except_family is not None:
        stmt = stmt.where(UserSession.family_id != except_family)
    await db.execute(stmt.values(revoked_at=at))


async def list_active_heads(db: AsyncSession, user_id: UUID, now: datetime) -> list[UserSession]:
    """The current (unrotated) token row of each live session family, newest first."""
    result = await db.execute(
        select(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
            UserSession.rotated_at.is_(None),
            UserSession.expires_at > now,
        )
        .order_by(UserSession.created_at.desc())
    )
    return list(result.scalars())
