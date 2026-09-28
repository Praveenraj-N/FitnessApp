"""Payment provider interface and Razorpay-shaped webhook parsing.

Both adapters speak Razorpay's wire format (the mock simulates it), so signature checks, event
parsing and the subscription state machine are the same code in development and production.
"""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from app.models.enums import PaymentStatus, SubscriptionStatus


@dataclass(frozen=True)
class ProviderSubscription:
    id: str
    status: SubscriptionStatus
    current_start: datetime | None = None
    current_end: datetime | None = None


@dataclass(frozen=True)
class ProviderPayment:
    id: str
    amount_minor: int
    currency: str
    status: PaymentStatus
    method: str | None = None
    failure_reason: str | None = None
    created_at: datetime | None = None


@dataclass(frozen=True)
class WebhookEvent:
    id: str
    type: str
    occurred_at: datetime
    subscription: ProviderSubscription | None
    payment: ProviderPayment | None


class PaymentProvider(Protocol):
    name: str
    key_id: str  # public key the browser needs for checkout

    async def create_subscription(
        self, *, plan_id: str, total_count: int, notes: dict[str, str]
    ) -> ProviderSubscription: ...

    async def cancel_subscription(self, subscription_id: str, *, at_cycle_end: bool) -> None: ...

    async def fetch_subscription(self, subscription_id: str) -> ProviderSubscription: ...

    def verify_checkout(self, *, payment_id: str, subscription_id: str, signature: str) -> bool: ...

    def verify_webhook(self, raw_body: bytes, signature: str) -> bool: ...


def hmac_sha256(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def signature_matches(secret: str, message: bytes, signature: str) -> bool:
    return bool(signature) and hmac.compare_digest(hmac_sha256(secret, message), signature)


# Razorpay subscription statuses → ours. "authenticated" means the mandate is set up but the
# first charge hasn't happened; "pending" means a renewal charge is being retried.
_SUB_STATUS = {
    "created": SubscriptionStatus.CREATED,
    "authenticated": SubscriptionStatus.PENDING,
    "active": SubscriptionStatus.ACTIVE,
    "pending": SubscriptionStatus.ACTIVE,
    "halted": SubscriptionStatus.HALTED,
    "paused": SubscriptionStatus.HALTED,
    "cancelled": SubscriptionStatus.CANCELLED,
    "completed": SubscriptionStatus.COMPLETED,
    "expired": SubscriptionStatus.EXPIRED,
}
_PAY_STATUS = {
    "created": PaymentStatus.CREATED,
    "authorized": PaymentStatus.AUTHORIZED,
    "captured": PaymentStatus.CAPTURED,
    "failed": PaymentStatus.FAILED,
    "refunded": PaymentStatus.REFUNDED,
}


def _ts(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if value else None


def parse_subscription(entity: dict[str, Any]) -> ProviderSubscription:
    return ProviderSubscription(
        id=str(entity["id"]),
        status=_SUB_STATUS.get(str(entity.get("status")), SubscriptionStatus.CREATED),
        current_start=_ts(entity.get("current_start")),
        current_end=_ts(entity.get("current_end")),
    )


def parse_payment(entity: dict[str, Any]) -> ProviderPayment:
    return ProviderPayment(
        id=str(entity["id"]),
        amount_minor=int(entity["amount"]),
        currency=str(entity.get("currency", "INR")),
        status=_PAY_STATUS.get(str(entity.get("status")), PaymentStatus.CREATED),
        method=entity.get("method"),
        failure_reason=(entity.get("error_description") or None),
        created_at=_ts(entity.get("created_at")),
    )


def parse_event(event_id: str, body: dict[str, Any]) -> WebhookEvent:
    payload = body.get("payload", {})
    sub = payload.get("subscription", {}).get("entity")
    pay = payload.get("payment", {}).get("entity")
    return WebhookEvent(
        id=event_id,
        type=str(body.get("event", "")),
        occurred_at=_ts(body.get("created_at")) or datetime.now(UTC),
        subscription=parse_subscription(sub) if sub else None,
        payment=parse_payment(pay) if pay else None,
    )
