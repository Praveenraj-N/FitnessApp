"""Account deletion: a grace period, a restore link, then a purge.

Retention rules: docs/DATABASE.md §7. Deleting the `users` row cascades to everything the person
logged; billing rows are unlinked first (kept for statutory retention) and audit entries lose
their actor and any email in their metadata.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import generate_token, hash_token, verify_password
from app.integrations.email.base import EmailMessage
from app.integrations.email.service import render
from app.integrations.payments.base import PaymentProvider
from app.integrations.payments.razorpay import PaymentProviderError
from app.integrations.storage.base import ObjectStorage
from app.models.ai import FoodScan
from app.models.audit import AuditLog
from app.models.auth import AuthToken
from app.models.billing import Invoice, Payment, Subscription
from app.models.enums import AccountStatus, SubscriptionStatus, TokenPurpose, UserRole
from app.models.meal_plans import Report
from app.models.progress import ProgressPhoto
from app.models.user import User, UserProfile
from app.repositories import auth_tokens, sessions, users
from app.services import audit_service, entitlements
from app.services.audit_service import RequestContext

logger = structlog.get_logger(__name__)

_date = "%d %B %Y"
_RENEWING = (SubscriptionStatus.ACTIVE, SubscriptionStatus.PENDING, SubscriptionStatus.HALTED)


def _now() -> datetime:
    return datetime.now(UTC)


def purge_date(settings: Settings, requested_at: datetime) -> datetime:
    return requested_at + timedelta(days=settings.account_deletion_grace_days)


def _restore_email(settings: Settings, user: User, raw_token: str) -> EmailMessage:
    assert user.deleted_at is not None
    return render(
        "account_deletion_scheduled",
        user.email,
        settings,
        link=f"{settings.app_base_url}/restore-account?token={raw_token}",
        delete_on=purge_date(settings, user.deleted_at).strftime(_date),
    )


async def _new_restore_token(db: AsyncSession, settings: Settings, user: User) -> str:
    """One live restore link at a time, valid until the purge."""
    assert user.deleted_at is not None
    now = _now()
    await auth_tokens.invalidate_unused(db, user.id, TokenPurpose.ACCOUNT_RESTORE, now)
    raw = generate_token()
    db.add(
        AuthToken(
            user_id=user.id,
            purpose=TokenPurpose.ACCOUNT_RESTORE,
            token_hash=hash_token(raw),
            expires_at=purge_date(settings, user.deleted_at),
        )
    )
    return raw


async def request_deletion(
    db: AsyncSession,
    settings: Settings,
    provider: PaymentProvider,
    ctx: RequestContext,
    user: User,
    password: str,
    emails: list[EmailMessage],
) -> datetime:
    """Starts the grace period. Returns the date the data will be deleted."""
    valid, _ = verify_password(password, user.password_hash)
    if not valid:
        raise AppError(
            "INVALID_PASSWORD",
            "That password is incorrect.",
            400,
            details=[{"field": "password", "issue": "incorrect"}],
        )
    if user.role is UserRole.SUPER_ADMIN:
        raise AppError(
            "SUPER_ADMIN_DELETION",
            "Hand the super admin role to someone else before deleting this account.",
            409,
        )

    sub = await entitlements.active_subscription(db, user)
    if sub is not None and not sub.cancel_at_period_end:
        # Stop renewals first. If the provider is down, don't start a deletion that can't
        # stop billing; the person can try again.
        try:
            await provider.cancel_subscription(sub.provider_subscription_id, at_cycle_end=True)
        except PaymentProviderError as exc:
            raise AppError(
                "PAYMENTS_UNAVAILABLE",
                "We couldn't cancel your Premium renewal just now, so nothing was deleted. "
                "Try again in a few minutes.",
                503,
            ) from exc
        sub.cancel_at_period_end = True
        audit_service.record(
            db,
            "billing.cancel_requested",
            ctx,
            actor_user_id=user.id,
            target_type="subscription",
            target_id=str(sub.id),
            metadata={"reason": "account_deletion"},
        )

    now = _now()
    user.status = AccountStatus.PENDING_DELETION
    user.deleted_at = now
    await sessions.revoke_all_for_user(db, user.id, now)
    raw = await _new_restore_token(db, settings, user)
    audit_service.record(db, "account.deletion_requested", ctx, actor_user_id=user.id)
    await db.commit()
    emails.append(_restore_email(settings, user, raw))
    return purge_date(settings, now)


async def resend_restore_link(
    db: AsyncSession, settings: Settings, user: User, emails: list[EmailMessage]
) -> None:
    """Used when someone logs in with the right password during the grace period."""
    raw = await _new_restore_token(db, settings, user)
    await db.commit()
    emails.append(_restore_email(settings, user, raw))


async def restore(db: AsyncSession, ctx: RequestContext, raw_token: str) -> None:
    now = _now()
    token = await auth_tokens.get_usable(
        db, hash_token(raw_token), TokenPurpose.ACCOUNT_RESTORE, now
    )
    user = await users.get_by_id(db, token.user_id) if token else None
    if token is None or user is None or user.status is not AccountStatus.PENDING_DELETION:
        raise AppError("INVALID_TOKEN", "This link is invalid or has expired.", 400)
    token.used_at = now
    user.status = AccountStatus.ACTIVE
    user.deleted_at = None
    audit_service.record(db, "account.restored", ctx, actor_user_id=user.id)
    await db.commit()


# --- Purge ------------------------------------------------------------------------------------


async def _storage_keys(db: AsyncSession, user_id: UUID) -> list[str]:
    keys: list[str] = []
    for photo, thumb in await db.execute(
        select(ProgressPhoto.storage_key, ProgressPhoto.thumbnail_key).where(
            ProgressPhoto.user_id == user_id
        )
    ):
        keys += [photo, thumb]
    for stmt in (
        select(FoodScan.image_key).where(FoodScan.user_id == user_id),
        select(Report.storage_key).where(Report.user_id == user_id),
        select(UserProfile.avatar_key).where(UserProfile.user_id == user_id),
        # Receipt PDFs print the email; the invoice row keeps the accounting facts.
        select(Invoice.storage_key).where(Invoice.user_id == user_id),
    ):
        keys += [k for k in (await db.scalars(stmt)) if k]
    return keys


async def _purge_one(
    db: AsyncSession, provider: PaymentProvider, user_id: UUID, name: str | None
) -> list[str] | None:
    """Returns the storage keys to delete, or None if the account must wait for another run."""
    open_subs = (
        await db.scalars(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.cancel_at_period_end.is_(False),
                Subscription.status.in_(_RENEWING),
            )
        )
    ).all()
    for sub in open_subs:
        try:
            await provider.cancel_subscription(sub.provider_subscription_id, at_cycle_end=True)
        except PaymentProviderError:
            logger.warning("purge_cancel_failed", subscription=str(sub.id))
            return None
        sub.cancel_at_period_end = True

    keys = await _storage_keys(db, user_id)
    await db.execute(
        update(Invoice)
        .where(Invoice.user_id == user_id)
        .values(billing_name=name, storage_key=None, user_id=None)
    )
    await db.execute(update(Payment).where(Payment.user_id == user_id).values(user_id=None))
    await db.execute(
        update(Subscription).where(Subscription.user_id == user_id).values(user_id=None)
    )
    # Audit rows stay for a year; strip the email from any that mention this person.
    await db.execute(
        update(AuditLog)
        .where(
            or_(
                AuditLog.actor_user_id == user_id,
                (AuditLog.target_type == "user") & (AuditLog.target_id == str(user_id)),
            ),
            AuditLog.metadata_.has_key("email"),
        )
        .values(metadata_=AuditLog.metadata_.op("-")("email"))
    )
    await db.execute(delete(User).where(User.id == user_id))
    audit_service.record(
        db,
        "account.purged",
        RequestContext(ip=None, user_agent="purge-job"),
        actor_user_id=None,
        target_type="user",
        target_id=str(user_id),
    )
    return keys


async def purge_due(
    db: AsyncSession,
    settings: Settings,
    provider: PaymentProvider,
    storage: ObjectStorage,
    emails: list[EmailMessage],
    now: datetime | None = None,
) -> int:
    """Permanently deletes accounts whose grace period is over. Safe to run repeatedly."""
    cutoff = (now or _now()) - timedelta(days=settings.account_deletion_grace_days)
    due = (
        await db.execute(
            select(User.id, User.email, User.name).where(
                User.status == AccountStatus.PENDING_DELETION, User.deleted_at <= cutoff
            )
        )
    ).all()
    purged = 0
    for user_id, email, name in due:
        keys = await _purge_one(db, provider, user_id, name)
        if keys is None:
            await db.rollback()
            continue
        await db.commit()
        purged += 1
        for key in keys:
            try:
                await storage.delete(key)
            except Exception:
                # The rows are gone either way; an orphaned object is logged for cleanup.
                logger.exception("purge_object_failed", key=key)
        emails.append(render("account_deleted", email, settings))
    return purged
