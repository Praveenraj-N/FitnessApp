"""Who gets which premium feature. Resolved on the server from the person's active subscription."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.billing import Subscription
from app.models.enums import SubscriptionStatus, UserRole
from app.models.user import User

AI_FOOD_SCAN = "ai_food_scan"
AI_COACH = "ai_coach"
ADVANCED_ANALYTICS = "advanced_analytics"
MEAL_PLANS = "meal_plans"
REPORTS = "reports"
ALL = (AI_FOOD_SCAN, AI_COACH, ADVANCED_ANALYTICS, MEAL_PLANS, REPORTS)

LABELS = {
    AI_FOOD_SCAN: "Meal photo scanning",
    AI_COACH: "FitCoach AI assistant",
    ADVANCED_ANALYTICS: "Longer trends and training analytics",
    MEAL_PLANS: "All Indian meal plans",
    REPORTS: "Weekly and monthly PDF and CSV reports",
}

# A renewal can land a little after the period end; don't lock people out in that gap.
RENEWAL_GRACE = timedelta(days=1)


def is_current(sub: Subscription, now: datetime | None = None) -> bool:
    now = now or datetime.now(UTC)
    if sub.status is not SubscriptionStatus.ACTIVE:
        return False
    return sub.current_period_end is None or sub.current_period_end + RENEWAL_GRACE > now


async def active_subscription(db: AsyncSession, user: User) -> Subscription | None:
    rows = await db.execute(
        select(Subscription)
        .where(Subscription.user_id == user.id, Subscription.status == SubscriptionStatus.ACTIVE)
        .order_by(Subscription.current_period_end.desc().nulls_last())
    )
    return next((s for s in rows.unique().scalars() if is_current(s)), None)


async def resolve(db: AsyncSession, user: User) -> set[str]:
    # Admins can reach every feature to support users; this is logged like any admin access.
    if user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN):
        return set(ALL)
    sub = await active_subscription(db, user)
    return set(sub.plan.entitlements) if sub else set()


async def has(db: AsyncSession, user: User, feature: str) -> bool:
    return feature in await resolve(db, user)
