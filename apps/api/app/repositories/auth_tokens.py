from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import AuthToken
from app.models.enums import TokenPurpose


async def get_usable(
    db: AsyncSession, token_hash: bytes, purpose: TokenPurpose, now: datetime
) -> AuthToken | None:
    result = await db.execute(
        select(AuthToken)
        .where(
            AuthToken.token_hash == token_hash,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > now,
        )
        .with_for_update()
    )
    return result.scalar_one_or_none()


async def invalidate_unused(
    db: AsyncSession, user_id: UUID, purpose: TokenPurpose, now: datetime
) -> None:
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user_id,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
