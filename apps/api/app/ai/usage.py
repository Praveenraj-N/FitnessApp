"""AI usage events (cost and metrics) and per-user daily quotas."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.common import Usage, cost_micro_usd
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.ai import AIConversation, AIMessage, AIUsageEvent, FoodScan
from app.models.enums import AIFeature, AIRole
from app.models.user import User
from app.repositories import users
from app.schemas.ai import UsageQuota


def record(
    db: AsyncSession,
    *,
    user_id: UUID | None,
    feature: AIFeature,
    provider: str,
    model: str,
    usage: Usage,
    latency_ms: int | None = None,
    error_code: str | None = None,
) -> None:
    """Adds the event to the session; the caller's commit saves it."""
    db.add(
        AIUsageEvent(
            user_id=user_id,
            feature=feature,
            provider=provider,
            model=model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_micro_usd=cost_micro_usd(model, usage),
            latency_ms=latency_ms,
            success=error_code is None,
            error_code=error_code,
        )
    )


async def _day_start(db: AsyncSession, user: User) -> datetime:
    """Midnight today in the user's timezone: quotas reset at their midnight, not UTC's."""
    profile = await users.get_profile(db, user.id)
    tz = ZoneInfo(profile.timezone if profile else "Asia/Kolkata")
    now = datetime.now(tz)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


async def used_today(db: AsyncSession, user: User, feature: AIFeature) -> int:
    since = await _day_start(db, user)
    if feature is AIFeature.FOOD_SCAN:
        stmt = select(func.count()).where(FoodScan.user_id == user.id, FoodScan.created_at >= since)
    else:
        # Coach turns the user sent (answers from the safety filter don't count).
        stmt = (
            select(func.count())
            .select_from(AIMessage)
            .join(AIConversation, AIConversation.id == AIMessage.conversation_id)
            .where(
                AIConversation.user_id == user.id,
                AIMessage.role == AIRole.USER,
                AIMessage.display_text.is_not(None),
                AIMessage.safety_category.is_(None),
                AIMessage.created_at >= since,
            )
        )
    return await db.scalar(stmt) or 0


def daily_limit(feature: AIFeature) -> int:
    settings = get_settings()
    return (
        settings.ai_scan_daily_limit
        if feature is AIFeature.FOOD_SCAN
        else settings.ai_coach_daily_limit
    )


async def quota(db: AsyncSession, user: User, feature: AIFeature) -> UsageQuota:
    used = await used_today(db, user, feature)
    limit = daily_limit(feature)
    return UsageQuota(
        feature=feature.value,
        used_today=used,
        daily_limit=limit,
        remaining=max(0, limit - used),
    )


async def enforce(db: AsyncSession, user: User, feature: AIFeature) -> None:
    q = await quota(db, user, feature)
    if q.remaining <= 0:
        what = "food scans" if feature is AIFeature.FOOD_SCAN else "coach messages"
        raise AppError(
            "QUOTA_EXCEEDED",
            f"You've used today's {q.daily_limit} {what}. They reset at midnight.",
            429,
        )
