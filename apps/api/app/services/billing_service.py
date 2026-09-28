"""Plans, checkout and the subscription state machine.

Only a verified provider webhook changes what someone can use. The browser's checkout result
moves a subscription to "pending" (the UI shows "Activating…") and nothing more.
"""

import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import structlog
import yaml
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.database.session import SessionFactory
from app.integrations.payments.base import (
    PaymentProvider,
    ProviderSubscription,
    WebhookEvent,
    parse_event,
)
from app.integrations.payments.mock import MockPaymentProvider
from app.integrations.payments.razorpay import PaymentProviderError
from app.integrations.payments.service import get_payment_provider
from app.jobs.queue import JobQueue, job
from app.models.billing import Invoice, Payment, PaymentEvent, Plan, Subscription
from app.models.enums import (
    BillingInterval,
    NotificationType,
    PaymentStatus,
    SubscriptionStatus,
)
from app.models.user import User
from app.schemas.billing import (
    BillingPlanOut,
    BillingStatus,
    CheckoutOut,
    Feature,
    PaymentOut,
    PlansOut,
    SubscriptionOut,
    VerifyIn,
)
from app.services import audit_service, entitlements, notification_service
from app.services.audit_service import RequestContext

logger = structlog.get_logger(__name__)

PLANS_FILE = Path(__file__).resolve().parents[2] / "seeds" / "plans.yaml"
FREE_FEATURES = [
    "Food diary with Indian foods and household portions",
    "Workout plans, live logging and personal records",
    "Weight, measurements and private progress photos",
    "7-day nutrition trends and dashboard insights",
]
TERMINAL = {SubscriptionStatus.CANCELLED, SubscriptionStatus.COMPLETED, SubscriptionStatus.EXPIRED}
ALLOWED: dict[SubscriptionStatus, set[SubscriptionStatus]] = {
    SubscriptionStatus.CREATED: {
        SubscriptionStatus.PENDING,
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.HALTED,
        SubscriptionStatus.CANCELLED,
        SubscriptionStatus.EXPIRED,
    },
    SubscriptionStatus.PENDING: {
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.HALTED,
        SubscriptionStatus.CANCELLED,
        SubscriptionStatus.EXPIRED,
    },
    SubscriptionStatus.ACTIVE: {
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.HALTED,
        SubscriptionStatus.CANCELLED,
        SubscriptionStatus.COMPLETED,
    },
    SubscriptionStatus.HALTED: {
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.CANCELLED,
        SubscriptionStatus.COMPLETED,
    },
}
SYSTEM = RequestContext(ip=None, user_agent="payment-webhook")


# --- Plans ------------------------------------------------------------------------------------


async def seed_plans(db: AsyncSession) -> int:
    rows = yaml.safe_load(PLANS_FILE.read_text(encoding="utf-8"))
    existing = {p.code: p for p in (await db.execute(select(Plan))).scalars()}
    for row in rows:
        plan = existing.get(row["code"]) or Plan(code=row["code"])
        plan.name = row["name"]
        plan.description = row.get("description")
        plan.price_minor = int(row["price_minor"])
        plan.currency = row.get("currency", "INR")
        plan.interval = BillingInterval(row["interval"])
        plan.entitlements = [e for e in row["entitlements"] if e in entitlements.ALL]
        plan.sort_order = row.get("sort_order", 0)
        plan.provider_plan_id = (
            os.environ.get(row.get("provider_plan_env", "")) or plan.provider_plan_id
        )
        plan.is_active = True
        db.add(plan)
    await db.commit()
    return len(rows)


def plan_out(plan: Plan) -> BillingPlanOut:
    months = 12 if plan.interval is BillingInterval.YEAR else 1
    return BillingPlanOut(
        code=plan.code,
        name=plan.name,
        description=plan.description,
        price_minor=plan.price_minor,
        currency=plan.currency,
        interval=plan.interval,
        monthly_equivalent_minor=round(plan.price_minor / months),
        features=[Feature(code=e, label=entitlements.LABELS[e]) for e in plan.entitlements],
    )


async def list_plans(db: AsyncSession) -> PlansOut:
    plans = (
        await db.execute(select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.sort_order))
    ).scalars()
    provider = get_payment_provider()
    return PlansOut(
        free_features=FREE_FEATURES,
        plans=[plan_out(p) for p in plans],
        provider=provider.name,
        is_test_mode=provider.name == "mock" or provider.key_id.startswith("rzp_test_"),
    )


# --- Status -----------------------------------------------------------------------------------


def subscription_out(sub: Subscription) -> SubscriptionOut:
    return SubscriptionOut(
        id=sub.id,
        plan=plan_out(sub.plan),
        status=sub.status,
        provider=sub.provider,
        current_period_start=sub.current_period_start,
        current_period_end=sub.current_period_end,
        cancel_at_period_end=sub.cancel_at_period_end,
        cancelled_at=sub.cancelled_at,
    )


async def status(db: AsyncSession, user: User) -> BillingStatus:
    granted = await entitlements.resolve(db, user)
    active = await entitlements.active_subscription(db, user)
    shown = active
    if shown is None:
        # Most recent checkout that's awaiting its webhook, so the UI can say "Activating…".
        shown = (
            await db.execute(
                select(Subscription)
                .where(
                    Subscription.user_id == user.id,
                    Subscription.status == SubscriptionStatus.PENDING,
                )
                .order_by(Subscription.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    return BillingStatus(
        is_premium=active is not None,
        entitlements=sorted(granted),
        subscription=subscription_out(shown) if shown else None,
        activating=active is None and shown is not None,
    )


# --- Checkout ---------------------------------------------------------------------------------


async def checkout(
    db: AsyncSession, provider: PaymentProvider, user: User, plan_code: str, ctx: RequestContext
) -> CheckoutOut:
    plan = (
        await db.execute(select(Plan).where(Plan.code == plan_code, Plan.is_active.is_(True)))
    ).scalar_one_or_none()
    if plan is None:
        raise AppError("VALIDATION_ERROR", "Choose one of the available plans.", 422)
    if await entitlements.active_subscription(db, user) is not None:
        raise AppError("ALREADY_SUBSCRIBED", "You already have Premium.", 409)
    if provider.name != "mock" and not plan.provider_plan_id:
        logger.error("plan_missing_provider_id", plan=plan.code)
        raise AppError("PAYMENTS_UNAVAILABLE", "Payments aren't set up yet. Try again later.", 503)
    total = 10 if plan.interval is BillingInterval.YEAR else 120
    try:
        created = await provider.create_subscription(
            plan_id=plan.provider_plan_id or f"plan_mock_{plan.code}",
            total_count=total,
            notes={"user_id": str(user.id), "plan_code": plan.code},
        )
    except PaymentProviderError as exc:
        raise AppError("PAYMENTS_UNAVAILABLE", "Payments are unavailable right now.", 503) from exc
    db.add(
        Subscription(
            user_id=user.id,
            plan_id=plan.id,
            provider=provider.name,
            provider_subscription_id=created.id,
            status=SubscriptionStatus.CREATED,
        )
    )
    audit_service.record(
        db, "billing.checkout_started", ctx, actor_user_id=user.id, metadata={"plan": plan.code}
    )
    await db.commit()
    return CheckoutOut(
        provider=provider.name,
        key_id=provider.key_id,
        subscription_id=created.id,
        name=get_settings().app_name,
        description=plan.name,
        prefill_email=user.email,
        prefill_name=user.name,
    )


async def _owned_by_provider_id(db: AsyncSession, user: User, provider_id: str) -> Subscription:
    sub = (
        await db.execute(
            select(Subscription).where(Subscription.provider_subscription_id == provider_id)
        )
    ).scalar_one_or_none()
    if sub is None or sub.user_id != user.id:
        raise not_found("Subscription not found.")
    return sub


async def verify_checkout(
    db: AsyncSession, provider: PaymentProvider, user: User, data: VerifyIn
) -> BillingStatus:
    sub = await _owned_by_provider_id(db, user, data.razorpay_subscription_id)
    valid = provider.verify_checkout(
        payment_id=data.razorpay_payment_id,
        subscription_id=data.razorpay_subscription_id,
        signature=data.razorpay_signature,
    )
    if not valid:
        logger.warning("checkout_signature_invalid", subscription=sub.provider_subscription_id)
        raise AppError("INVALID_SIGNATURE", "We couldn't confirm that payment.", 400)
    # This only says the browser finished checkout. Premium starts when the webhook arrives.
    # A conditional update: the webhook may already have activated it, and must not be undone.
    await db.execute(
        update(Subscription)
        .where(Subscription.id == sub.id, Subscription.status == SubscriptionStatus.CREATED)
        .values(status=SubscriptionStatus.PENDING)
    )
    await db.execute(
        update(Subscription)
        .where(Subscription.id == sub.id)
        .values(checkout_verified_at=datetime.now(UTC))
    )
    await db.commit()
    await db.refresh(sub)
    return await status(db, user)


async def cancel(
    db: AsyncSession, provider: PaymentProvider, user: User, ctx: RequestContext
) -> BillingStatus:
    sub = await entitlements.active_subscription(db, user)
    if sub is None:
        raise AppError("NO_SUBSCRIPTION", "You don't have an active subscription.", 409)
    if not sub.cancel_at_period_end:
        try:
            await provider.cancel_subscription(sub.provider_subscription_id, at_cycle_end=True)
        except PaymentProviderError as exc:
            raise AppError(
                "PAYMENTS_UNAVAILABLE", "Couldn't cancel right now. Try again soon.", 503
            ) from exc
        sub.cancel_at_period_end = True
        audit_service.record(
            db,
            "billing.cancel_requested",
            ctx,
            actor_user_id=user.id,
            target_type="subscription",
            target_id=str(sub.id),
        )
        await db.commit()
    return await status(db, user)


# --- Webhooks and the state machine -----------------------------------------------------------


async def ingest_webhook(
    db: AsyncSession,
    provider: PaymentProvider,
    raw_body: bytes,
    signature: str,
    event_id: str | None,
) -> str:
    """Verifies, stores and applies one webhook. Returns "applied", "duplicate" or "ignored"."""
    if not provider.verify_webhook(raw_body, signature):
        logger.warning("webhook_signature_invalid", provider=provider.name)
        raise AppError("INVALID_SIGNATURE", "Invalid signature.", 400)
    body = json.loads(raw_body)
    eid = event_id or "sha256:" + hashlib.sha256(raw_body).hexdigest()
    event = parse_event(eid, body)

    stored = (
        await db.execute(
            select(PaymentEvent).where(
                PaymentEvent.provider == provider.name, PaymentEvent.provider_event_id == eid
            )
        )
    ).scalar_one_or_none()
    if stored is not None and stored.processed_at is not None:
        return "duplicate"
    if stored is None:
        stored = PaymentEvent(
            provider=provider.name, provider_event_id=eid, event_type=event.type, payload=body
        )
        db.add(stored)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()  # a concurrent delivery got there first
            return "duplicate"

    outcome = await apply_event(db, provider.name, event)
    stored.processed_at = datetime.now(UTC)
    await db.commit()
    return outcome


def _transition(sub: Subscription, incoming: SubscriptionStatus) -> bool:
    if incoming == sub.status and incoming is not SubscriptionStatus.ACTIVE:
        return False
    if incoming not in ALLOWED.get(sub.status, set()):
        logger.info("subscription_transition_ignored", from_=sub.status.value, to=incoming.value)
        return False
    return True


async def apply_event(db: AsyncSession, provider: str, event: WebhookEvent) -> str:
    sub_id = event.subscription.id if event.subscription else None
    sub = (
        (
            await db.execute(
                # Row lock: concurrent webhooks for one subscription apply one at a time.
                select(Subscription)
                .where(Subscription.provider_subscription_id == sub_id)
                .with_for_update(of=Subscription)
            )
        ).scalar_one_or_none()
        if sub_id
        else None
    )
    if sub is None:
        logger.info("webhook_unknown_subscription", event=event.type)
        return "ignored"

    changed = False
    newer = sub.last_event_at is None or event.occurred_at >= sub.last_event_at
    if event.subscription and newer:
        changed = await _apply_subscription(db, sub, event.subscription)
        sub.last_event_at = event.occurred_at
    if event.payment:
        await _apply_payment(db, provider, sub, event)
    audit_service.record(
        db,
        "billing.payment_event",
        SYSTEM,
        target_type="subscription",
        target_id=str(sub.id),
        metadata={
            "event": event.type,
            "status": sub.status.value,
            "applied": changed,
            "in_order": newer,
        },
    )
    return "applied"


async def _apply_subscription(
    db: AsyncSession, sub: Subscription, incoming: ProviderSubscription
) -> bool:
    before = sub.status
    if incoming.current_start:
        sub.current_period_start = incoming.current_start
    if incoming.current_end:
        sub.current_period_end = incoming.current_end
    if not _transition(sub, incoming.status):
        return False
    sub.status = incoming.status
    if incoming.status in TERMINAL:
        sub.cancelled_at = sub.cancelled_at or datetime.now(UTC)
    if before != sub.status:
        audit_service.record(
            db,
            "billing.subscription_changed",
            SYSTEM,
            actor_user_id=None,
            target_type="subscription",
            target_id=str(sub.id),
            metadata={"from": before.value, "to": sub.status.value, "user_id": str(sub.user_id)},
        )
        await _notify_change(db, sub)
    return True


_SUBSCRIPTION_COPY = {
    SubscriptionStatus.ACTIVE: (
        "Premium is active",
        "Thanks for subscribing. AI food scan, FitCoach, meal plans and reports are unlocked.",
    ),
    SubscriptionStatus.HALTED: (
        "Your Premium renewal failed",
        "We couldn't take the renewal payment. Update your payment method to keep Premium.",
    ),
}


async def _notify_change(db: AsyncSession, sub: Subscription) -> None:
    copy = _SUBSCRIPTION_COPY.get(sub.status)
    if copy is None or sub.user_id is None:
        return
    await notification_service.notify(
        db,
        sub.user_id,
        NotificationType.SUBSCRIPTION,
        title=copy[0],
        body=copy[1],
        link="/settings/billing",
        # Once per subscription per state, however many webhooks repeat it.
        dedupe_key=f"subscription:{sub.id}:{sub.status.value}",
    )


async def _apply_payment(
    db: AsyncSession, provider: str, sub: Subscription, event: WebhookEvent
) -> None:
    p = event.payment
    assert p is not None
    payment = (
        await db.execute(select(Payment).where(Payment.provider_payment_id == p.id))
    ).scalar_one_or_none()
    if payment is None:
        payment = Payment(
            user_id=sub.user_id,
            subscription_id=sub.id,
            provider=provider,
            provider_payment_id=p.id,
            amount_minor=p.amount_minor,
            currency=p.currency,
            status=p.status,
        )
        db.add(payment)
    elif payment.status is PaymentStatus.CAPTURED and p.status is not PaymentStatus.REFUNDED:
        return  # captured is final unless refunded
    payment.status = p.status
    payment.method = p.method
    payment.failure_reason = p.failure_reason
    if p.status is PaymentStatus.CAPTURED:
        payment.paid_at = p.created_at or event.occurred_at
        await db.flush()
        await _issue_receipt(db, sub, payment)


async def _issue_receipt(db: AsyncSession, sub: Subscription, payment: Payment) -> None:
    exists = (
        await db.execute(select(Invoice).where(Invoice.payment_id == payment.id))
    ).scalar_one_or_none()
    if exists:
        return
    issued = payment.paid_at or datetime.now(UTC)
    db.add(
        Invoice(
            user_id=sub.user_id,
            subscription_id=sub.id,
            payment_id=payment.id,
            invoice_number=f"FT-{issued:%Y%m}-{payment.id.hex[-8:].upper()}",
            amount_minor=payment.amount_minor,
            tax_minor=0,
            currency=payment.currency,
            description=f"FitTrack {sub.plan.name}",
            issued_at=issued,
        )
    )


# --- Mock checkout (development and tests only) -----------------------------------------------


async def mock_complete_checkout(
    db: AsyncSession, provider: PaymentProvider, queue: JobQueue, user: User, subscription_id: str
) -> dict[str, str]:
    """Stands in for Razorpay Checkout: returns what its handler would give the browser, and
    queues the signed webhooks Razorpay would send."""
    if not isinstance(provider, MockPaymentProvider):
        raise not_found("Not found.")
    sub = await _owned_by_provider_id(db, user, subscription_id)
    handler, events = provider.complete_checkout(
        subscription_id,
        amount_minor=sub.plan.price_minor,
        currency=sub.plan.currency,
        interval=sub.plan.interval,
    )
    for event_id, body, signature in events:
        await queue.enqueue(
            "deliver_mock_webhook", event_id=event_id, body=body.decode(), signature=signature
        )
    return handler


@job("deliver_mock_webhook")
async def deliver_mock_webhook(event_id: str, body: str, signature: str) -> None:
    async with SessionFactory() as db:
        await ingest_webhook(db, get_payment_provider(), body.encode(), signature, event_id)


# --- History, receipts, reconciliation --------------------------------------------------------


async def payments(db: AsyncSession, user: User) -> list[PaymentOut]:
    rows = (
        await db.execute(
            select(Payment, Invoice)
            .outerjoin(Invoice, Invoice.payment_id == Payment.id)
            .where(Payment.user_id == user.id)
            .order_by(Payment.created_at.desc())
            .limit(100)
        )
    ).all()
    return [
        PaymentOut(
            id=p.id,
            amount_minor=p.amount_minor,
            currency=p.currency,
            status=p.status,
            method=p.method,
            failure_reason=p.failure_reason,
            paid_at=p.paid_at,
            created_at=p.created_at,
            receipt_id=i.id if i else None,
            receipt_number=i.invoice_number if i else None,
        )
        for p, i in rows
    ]


async def owned_receipt(db: AsyncSession, user: User, receipt_id: UUID) -> Invoice:
    receipt = await db.get(Invoice, receipt_id)
    if receipt is None or receipt.user_id != user.id:
        raise not_found("Receipt not found.")
    return receipt


async def reconcile(db: AsyncSession, provider: PaymentProvider) -> int:
    """Catches missed webhooks: asks the provider about checkouts stuck for a day and active
    subscriptions past their period end."""
    now = datetime.now(UTC)
    stuck = (
        await db.execute(
            select(Subscription).where(
                Subscription.provider == provider.name,
                (
                    Subscription.status.in_(
                        [SubscriptionStatus.CREATED, SubscriptionStatus.PENDING]
                    )
                    & (Subscription.created_at < now - timedelta(hours=24))
                )
                | (
                    (Subscription.status == SubscriptionStatus.ACTIVE)
                    & (Subscription.current_period_end < now - entitlements.RENEWAL_GRACE)
                ),
            )
        )
    ).scalars()
    count = 0
    for sub in list(stuck):
        try:
            remote = await provider.fetch_subscription(sub.provider_subscription_id)
        except PaymentProviderError:
            continue
        # Abandoned checkouts never reach the provider's "active"; close them out.
        if remote.status in (SubscriptionStatus.CREATED, SubscriptionStatus.PENDING):
            remote = ProviderSubscription(remote.id, SubscriptionStatus.EXPIRED)
        event = WebhookEvent(f"reconcile:{sub.id}:{now:%Y%m%d}", "reconcile", now, remote, None)
        await apply_event(db, provider.name, event)
        count += 1
    await db.commit()
    return count
