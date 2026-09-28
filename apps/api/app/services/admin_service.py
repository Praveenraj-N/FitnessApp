"""Admin: metrics, people, billing views, the audit log and system health.

Every mutation here writes an audit entry with before/after values in the same transaction.
"""

import time
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Select, and_, distinct, func, or_, select, text, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import API_DIR, get_settings
from app.core.errors import AppError, not_found
from app.core.security import verify_password
from app.integrations.payments.service import get_payment_provider
from app.integrations.storage.base import ObjectStorage
from app.jobs.queue import get_job_queue
from app.models.ai import AIConversation, AIMessage, AIUsageEvent, FoodScan
from app.models.audit import AuditLog
from app.models.billing import Payment, PaymentEvent, Plan, Subscription
from app.models.enums import (
    AccountStatus,
    AIRole,
    BillingInterval,
    JobStatus,
    PaymentStatus,
    ScanStatus,
    SessionStatus,
    SubscriptionStatus,
    UserRole,
)
from app.models.meal_plans import Report
from app.models.nutrition import FoodLog
from app.models.progress import BodyMeasurement
from app.models.user import User, UserProfile
from app.models.workouts import WorkoutSession
from app.repositories import sessions
from app.schemas.admin import (
    AdminPaymentEventRow,
    AdminPaymentRow,
    AdminSubscriptionRow,
    AdminUserDetail,
    AdminUserRow,
    AdminUserUpdate,
    AuditRow,
    HealthCheck,
    Metric,
    Overview,
    SystemHealth,
    TimePoint,
    TimeSeries,
)
from app.schemas.common import Page
from app.services import audit_service, entitlements
from app.services.audit_service import RequestContext

TZ = "Asia/Kolkata"  # the product's home timezone for daily charts


def today_ist() -> date:
    return datetime.now(ZoneInfo(TZ)).date()


def _owned_count(model: Any, user_id: UUID, *extra: Any) -> Select[Any]:
    return select(func.count()).select_from(model).where(model.user_id == user_id, *extra)


def _since(days: int) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)


async def _count(db: AsyncSession, stmt: Select[Any]) -> int:
    return int(await db.scalar(stmt) or 0)


def _activity(since: datetime) -> Any:
    """User IDs with any meaningful activity since a moment."""
    return union(
        select(FoodLog.user_id).where(FoodLog.logged_at >= since),
        select(WorkoutSession.user_id).where(WorkoutSession.started_at >= since),
        select(BodyMeasurement.user_id).where(BodyMeasurement.created_at >= since),
        select(AIUsageEvent.user_id).where(
            AIUsageEvent.created_at >= since, AIUsageEvent.user_id.is_not(None)
        ),
    ).subquery()


async def _active_users(db: AsyncSession, days: int) -> int:
    sub = _activity(_since(days))
    return await _count(db, select(func.count(distinct(sub.c.user_id))))


def _current_premium() -> Any:
    grace = datetime.now(UTC) - entitlements.RENEWAL_GRACE
    return and_(
        Subscription.status == SubscriptionStatus.ACTIVE,
        or_(Subscription.current_period_end.is_(None), Subscription.current_period_end > grace),
    )


# --- Metrics ----------------------------------------------------------------------------------


async def overview(db: AsyncSession) -> Overview:
    live = User.deleted_at.is_(None)
    users_total = await _count(db, select(func.count()).select_from(User).where(live))
    verified = await _count(
        db, select(func.count()).select_from(User).where(live, User.email_verified_at.is_not(None))
    )
    premium_rows = (
        await db.execute(
            select(Subscription.user_id, Plan.price_minor, Plan.interval)
            .join(Plan, Plan.id == Subscription.plan_id)
            .where(_current_premium())
        )
    ).all()
    premium_users = {r.user_id for r in premium_rows}
    mrr = sum(
        round(r.price_minor / 12) if r.interval is BillingInterval.YEAR else r.price_minor
        for r in premium_rows
    )
    revenue = await _count(
        db,
        select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
            Payment.status == PaymentStatus.CAPTURED, Payment.paid_at >= _since(30)
        ),
    )
    ai_cost = await _count(
        db,
        select(func.coalesce(func.sum(AIUsageEvent.cost_micro_usd), 0)).where(
            AIUsageEvent.created_at >= _since(30)
        ),
    )
    return Overview(
        users_total=users_total,
        users_verified=verified,
        new_users_7d=await _count(
            db, select(func.count()).select_from(User).where(live, User.created_at >= _since(7))
        ),
        new_users_30d=await _count(
            db, select(func.count()).select_from(User).where(live, User.created_at >= _since(30))
        ),
        active_1d=await _active_users(db, 1),
        active_7d=await _active_users(db, 7),
        active_30d=await _active_users(db, 30),
        premium_active=len(premium_users),
        conversion_pct=round(100 * len(premium_users) / verified, 1) if verified else 0.0,
        mrr_minor=mrr,
        revenue_30d_minor=revenue,
        food_logs_7d=await _count(
            db, select(func.count()).select_from(FoodLog).where(FoodLog.logged_at >= _since(7))
        ),
        workouts_7d=await _count(
            db,
            select(func.count())
            .select_from(WorkoutSession)
            .where(
                WorkoutSession.status == SessionStatus.COMPLETED,
                WorkoutSession.started_at >= _since(7),
            ),
        ),
        scans_7d=await _count(
            db, select(func.count()).select_from(FoodScan).where(FoodScan.created_at >= _since(7))
        ),
        coach_messages_7d=await _count(
            db,
            select(func.count())
            .select_from(AIMessage)
            .where(
                AIMessage.role == AIRole.USER,
                AIMessage.display_text.is_not(None),
                AIMessage.created_at >= _since(7),
            ),
        ),
        ai_cost_30d_usd=round(ai_cost / 1_000_000, 2),
    )


def _day(column: Any) -> Any:
    return func.date(func.timezone(TZ, column))


async def timeseries(db: AsyncSession, metric: Metric, days: int) -> TimeSeries:
    since = _since(days)
    stmt: Any
    if metric == "signups":
        stmt = select(_day(User.created_at).label("d"), func.count()).where(
            User.created_at >= since
        )
    elif metric == "food_logs":
        stmt = select(_day(FoodLog.logged_at).label("d"), func.count()).where(
            FoodLog.logged_at >= since
        )
    elif metric == "workouts":
        stmt = select(_day(WorkoutSession.started_at).label("d"), func.count()).where(
            WorkoutSession.started_at >= since, WorkoutSession.status == SessionStatus.COMPLETED
        )
    elif metric == "scans":
        stmt = select(_day(FoodScan.created_at).label("d"), func.count()).where(
            FoodScan.created_at >= since
        )
    elif metric == "revenue":
        stmt = select(
            _day(Payment.paid_at).label("d"), func.sum(Payment.amount_minor) / 100.0
        ).where(Payment.paid_at >= since, Payment.status == PaymentStatus.CAPTURED)
    else:  # active_users
        activity = union(
            select(FoodLog.user_id.label("u"), FoodLog.logged_at.label("t")).where(
                FoodLog.logged_at >= since
            ),
            select(WorkoutSession.user_id, WorkoutSession.started_at).where(
                WorkoutSession.started_at >= since
            ),
            select(BodyMeasurement.user_id, BodyMeasurement.created_at).where(
                BodyMeasurement.created_at >= since
            ),
        ).subquery()
        stmt = select(
            _day(activity.c.t).label("d"), func.count(distinct(activity.c.u))
        ).select_from(activity)
    rows = {r[0]: float(r[1] or 0) for r in (await db.execute(stmt.group_by(text("d")))).all()}
    today = today_ist()
    dates = [today - timedelta(days=i) for i in range(days - 1, -1, -1)]
    return TimeSeries(
        metric=metric, points=[TimePoint(date=d, value=rows.get(d, 0.0)) for d in dates]
    )


# --- Users ------------------------------------------------------------------------------------


async def _job_counts(db: AsyncSession) -> dict[str, int]:
    """Queue depth for the Postgres queue, plus anything running inside this API process."""
    rows = await db.execute(
        text(
            "SELECT status, count(*) FROM jobs "
            "WHERE status IN ('queued', 'running') OR finished_at > now() - interval '24 hours' "
            "GROUP BY status"
        )
    )
    counts = {str(status): int(n) for status, n in rows.all()}
    counts["running_in_process"] = get_job_queue().running
    return counts


async def _premium_ids(db: AsyncSession, user_ids: list[UUID]) -> set[UUID]:
    if not user_ids:
        return set()
    rows = await db.execute(
        select(Subscription.user_id).where(Subscription.user_id.in_(user_ids), _current_premium())
    )
    return {uid for uid in rows.scalars() if uid is not None}


def _row(u: User, premium: bool) -> AdminUserRow:
    return AdminUserRow(
        id=u.id,
        email=u.email,
        name=u.name,
        role=u.role,
        status=u.status,
        email_verified=u.email_verified_at is not None,
        is_premium=premium,
        created_at=u.created_at,
        last_login_at=u.last_login_at,
    )


async def list_users(
    db: AsyncSession,
    *,
    q: str | None,
    role: UserRole | None,
    status: AccountStatus | None,
    limit: int,
    offset: int,
) -> Page[AdminUserRow]:
    stmt = select(User).where(User.deleted_at.is_(None))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(pattern), User.name.ilike(pattern)))
    if role:
        stmt = stmt.where(User.role == role)
    if status:
        stmt = stmt.where(User.status == status)
    total = await _count(db, select(func.count()).select_from(stmt.subquery()))
    users = list(
        (await db.execute(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)))
        .unique()
        .scalars()
    )
    premium = await _premium_ids(db, [u.id for u in users])
    return Page(items=[_row(u, u.id in premium) for u in users], total=total)


async def _user(db: AsyncSession, user_id: UUID) -> User:
    user = await db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise not_found("User not found.")
    return user


async def user_detail(db: AsyncSession, user_id: UUID) -> AdminUserDetail:
    u = await _user(db, user_id)
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == u.id))
    ).scalar_one_or_none()
    sub = (
        (
            await db.execute(
                select(Subscription)
                .where(Subscription.user_id == u.id)
                .order_by(Subscription.created_at.desc())
                .limit(1)
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    now = datetime.now(UTC)
    premium = await _premium_ids(db, [u.id])
    return AdminUserDetail(
        **_row(u, u.id in premium).model_dump(),
        onboarded=profile is not None,
        goal=profile.fitness_goal.value if profile else None,
        diet=profile.diet_preference.value if profile else None,
        food_logs=await _count(db, _owned_count(FoodLog, u.id)),
        workouts=await _count(
            db, _owned_count(WorkoutSession, u.id, WorkoutSession.status == SessionStatus.COMPLETED)
        ),
        weigh_ins=await _count(
            db, _owned_count(BodyMeasurement, u.id, BodyMeasurement.weight_kg.is_not(None))
        ),
        scans=await _count(db, _owned_count(FoodScan, u.id)),
        coach_messages=await _count(
            db,
            select(func.count())
            .select_from(AIMessage)
            .join(AIConversation, AIConversation.id == AIMessage.conversation_id)
            .where(
                AIConversation.user_id == u.id,
                AIMessage.role == AIRole.USER,
                AIMessage.display_text.is_not(None),
            ),
        ),
        active_sessions=len(await sessions.list_active_heads(db, u.id, now)),
        subscription_status=sub.status if sub else None,
        subscription_plan=sub.plan.name if sub else None,
        subscription_period_end=sub.current_period_end if sub else None,
    )


_RANK = {UserRole.USER: 0, UserRole.ADMIN: 1, UserRole.SUPER_ADMIN: 2}


async def update_user(
    db: AsyncSession, actor: User, user_id: UUID, data: AdminUserUpdate, ctx: RequestContext
) -> AdminUserDetail:
    target = await _user(db, user_id)
    if target.id == actor.id:
        raise AppError("FORBIDDEN", "You can't change your own account here.", 403)
    if _RANK[target.role] >= _RANK[actor.role]:
        raise AppError("FORBIDDEN", "You can only manage accounts below your own role.", 403)
    before = {"status": target.status.value, "role": target.role.value}

    if data.role is not None and data.role != target.role:
        if actor.role is not UserRole.SUPER_ADMIN:
            raise AppError("FORBIDDEN", "Only a super admin can change roles.", 403)
        valid, _ = verify_password(data.current_password or "", actor.password_hash)
        if not valid:
            raise AppError(
                "REAUTH_REQUIRED",
                "Enter your own password to change someone's role.",
                403,
                details=[{"field": "current_password", "issue": "incorrect"}],
            )
        target.role = data.role

    if data.status is not None and data.status != target.status:
        target.status = data.status
        if data.status is AccountStatus.SUSPENDED:
            # Every device is signed out straight away; the access check runs on each request.
            await sessions.revoke_all_for_user(db, target.id, datetime.now(UTC))

    after = {"status": target.status.value, "role": target.role.value}
    if after != before:
        audit_service.record(
            db,
            "admin.user_updated",
            ctx,
            actor_user_id=actor.id,
            target_type="user",
            target_id=str(target.id),
            metadata={"before": before, "after": after, "reason": data.reason},
        )
    await db.commit()
    return await user_detail(db, target.id)


# --- Billing views ----------------------------------------------------------------------------


async def payments(
    db: AsyncSession, *, status: PaymentStatus | None, limit: int, offset: int
) -> Page[AdminPaymentRow]:
    stmt = select(Payment, User.email).outerjoin(User, User.id == Payment.user_id)
    if status:
        stmt = stmt.where(Payment.status == status)
    total = await _count(db, select(func.count()).select_from(stmt.subquery()))
    rows = (
        await db.execute(stmt.order_by(Payment.created_at.desc()).limit(limit).offset(offset))
    ).all()
    return Page(
        items=[
            AdminPaymentRow(
                id=p.id,
                user_email=email,
                amount_minor=p.amount_minor,
                currency=p.currency,
                status=p.status,
                method=p.method,
                provider=p.provider,
                provider_payment_id=p.provider_payment_id,
                failure_reason=p.failure_reason,
                paid_at=p.paid_at,
                created_at=p.created_at,
            )
            for p, email in rows
        ],
        total=total,
    )


async def subscriptions(
    db: AsyncSession, *, status: SubscriptionStatus | None, limit: int, offset: int
) -> Page[AdminSubscriptionRow]:
    stmt = select(Subscription, User.email).outerjoin(User, User.id == Subscription.user_id)
    if status:
        stmt = stmt.where(Subscription.status == status)
    total = await _count(db, select(func.count()).select_from(stmt.subquery()))
    rows = (
        (
            await db.execute(
                stmt.order_by(Subscription.created_at.desc()).limit(limit).offset(offset)
            )
        )
        .unique()
        .all()
    )
    return Page(
        items=[
            AdminSubscriptionRow(
                id=s.id,
                user_email=email,
                plan=s.plan.name,
                status=s.status,
                provider=s.provider,
                provider_subscription_id=s.provider_subscription_id,
                current_period_end=s.current_period_end,
                cancel_at_period_end=s.cancel_at_period_end,
                created_at=s.created_at,
            )
            for s, email in rows
        ],
        total=total,
    )


async def payment_events(
    db: AsyncSession, *, failed_only: bool, limit: int, offset: int
) -> Page[AdminPaymentEventRow]:
    stmt = select(PaymentEvent)
    if failed_only:
        stmt = stmt.where(
            or_(PaymentEvent.processing_error.is_not(None), PaymentEvent.processed_at.is_(None))
        )
    total = await _count(db, select(func.count()).select_from(stmt.subquery()))
    rows = (
        await db.execute(stmt.order_by(PaymentEvent.received_at.desc()).limit(limit).offset(offset))
    ).scalars()
    return Page(
        items=[
            AdminPaymentEventRow(
                id=e.id,
                provider=e.provider,
                provider_event_id=e.provider_event_id,
                event_type=e.event_type,
                received_at=e.received_at,
                processed_at=e.processed_at,
                processing_error=e.processing_error,
            )
            for e in rows
        ],
        total=total,
    )


# --- Audit log --------------------------------------------------------------------------------


async def audit_logs(
    db: AsyncSession,
    *,
    action: str | None,
    actor: str | None,
    target_id: str | None,
    limit: int,
    offset: int,
) -> Page[AuditRow]:
    stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.actor_user_id)
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action, autoescape=True))
    if actor:
        stmt = stmt.where(User.email.ilike(f"%{actor.strip()}%"))
    if target_id:
        stmt = stmt.where(AuditLog.target_id == target_id)
    total = await _count(db, select(func.count()).select_from(stmt.subquery()))
    rows = (await db.execute(stmt.order_by(AuditLog.id.desc()).limit(limit).offset(offset))).all()
    return Page(
        items=[
            AuditRow(
                id=a.id,
                action=a.action,
                actor_email=email,
                target_type=a.target_type,
                target_id=a.target_id,
                ip=str(a.ip) if a.ip else None,
                metadata=a.metadata_,
                created_at=a.created_at,
            )
            for a, email in rows
        ],
        total=total,
    )


# --- System health ----------------------------------------------------------------------------


async def health(db: AsyncSession, storage: ObjectStorage) -> SystemHealth:
    settings = get_settings()
    checks: list[HealthCheck] = []

    started = time.monotonic()
    try:
        await db.execute(text("SELECT 1"))
        current = await db.scalar(text("SELECT version_num FROM alembic_version"))
        cfg = Config(str(API_DIR / "alembic.ini"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
        ms = int((time.monotonic() - started) * 1000)
        checks.append(HealthCheck(name="Database", status="ok", detail="Reachable", latency_ms=ms))
        checks.append(
            HealthCheck(
                name="Migrations",
                status="ok" if current == head else "degraded",
                detail=f"At {current}" + ("" if current == head else f"; latest is {head}"),
            )
        )
    except Exception as exc:  # the page must render even when the database is struggling
        checks.append(HealthCheck(name="Database", status="down", detail=type(exc).__name__))

    started = time.monotonic()
    try:
        key = "health/probe.txt"
        await storage.put(key, b"ok", "text/plain")
        ok = await storage.get(key) == b"ok"
        await storage.delete(key)
        checks.append(
            HealthCheck(
                name="File storage",
                status="ok" if ok else "degraded",
                detail=f"{settings.storage_provider.value}: write and read back",
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )
    except Exception as exc:
        checks.append(HealthCheck(name="File storage", status="down", detail=type(exc).__name__))

    mock = "mock"
    checks += [
        HealthCheck(
            name="Food scan AI",
            status="info",
            detail=f"{settings.ai_vision_provider.value}"
            + (
                " (demo mode)"
                if settings.ai_vision_provider.value == mock
                else f", {settings.ai_vision_model}"
            ),
        ),
        HealthCheck(
            name="FitCoach AI",
            status="info",
            detail=f"{settings.ai_llm_provider.value}"
            + (
                " (demo mode)"
                if settings.ai_llm_provider.value == mock
                else f", {settings.ai_coach_model}"
            ),
        ),
        HealthCheck(
            name="Payments",
            status="info",
            detail=get_payment_provider().name
            + (" (test mode, no money moves)" if get_payment_provider().name == mock else ""),
        ),
        HealthCheck(name="Email", status="info", detail=settings.email_provider.value),
    ]

    since = _since(1)
    counts = {
        "failed_scans": await _count(
            db,
            select(func.count())
            .select_from(FoodScan)
            .where(FoodScan.status == ScanStatus.FAILED, FoodScan.created_at >= since),
        ),
        "failed_ai_calls": await _count(
            db,
            select(func.count())
            .select_from(AIUsageEvent)
            .where(AIUsageEvent.success.is_(False), AIUsageEvent.created_at >= since),
        ),
        "failed_reports": await _count(
            db,
            select(func.count())
            .select_from(Report)
            .where(Report.status == JobStatus.FAILED, Report.created_at >= since),
        ),
        "webhook_errors": await _count(
            db,
            select(func.count())
            .select_from(PaymentEvent)
            .where(PaymentEvent.received_at >= since, PaymentEvent.processing_error.is_not(None)),
        ),
        "unprocessed_webhooks": await _count(
            db,
            select(func.count())
            .select_from(PaymentEvent)
            .where(
                PaymentEvent.processed_at.is_(None),
                PaymentEvent.received_at < datetime.now(UTC) - timedelta(minutes=10),
            ),
        ),
    }
    if counts["unprocessed_webhooks"]:
        checks.append(
            HealthCheck(
                name="Payment webhooks",
                status="degraded",
                detail=f"{counts['unprocessed_webhooks']} not applied after 10 minutes",
            )
        )
    statuses = {c.status for c in checks}
    overall = "down" if "down" in statuses else "degraded" if "degraded" in statuses else "ok"
    return SystemHealth(
        status=overall,
        checks=checks,
        counts_24h=counts,
        jobs=await _job_counts(db),
    )
