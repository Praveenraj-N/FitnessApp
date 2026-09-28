"""A Razorpay simulator for development and tests. No money moves.

It produces Razorpay-shaped checkout results and webhooks and signs them with HMAC, so the real
signature checks, parser and state machine run exactly as they would against Razorpay.
"""

import json
import secrets
from calendar import monthrange
from datetime import UTC, datetime, timedelta
from typing import Any

from app.integrations.payments.base import (
    ProviderSubscription,
    hmac_sha256,
    parse_subscription,
    signature_matches,
)
from app.models.enums import BillingInterval

# Provider-side state lives in memory; it's a simulator, not a database.
_SUBSCRIPTIONS: dict[str, dict[str, Any]] = {}


def add_interval(start: datetime, interval: BillingInterval) -> datetime:
    if interval is BillingInterval.YEAR:
        return start.replace(year=start.year + 1)
    month = start.month % 12 + 1
    year = start.year + (start.month == 12)
    return start.replace(year=year, month=month, day=min(start.day, monthrange(year, month)[1]))


class MockPaymentProvider:
    name = "mock"
    key_id = "rzp_test_mock"

    def __init__(self, secret: str) -> None:
        self._secret = secret

    async def create_subscription(
        self, *, plan_id: str, total_count: int, notes: dict[str, str]
    ) -> ProviderSubscription:
        sub_id = f"sub_mock_{secrets.token_hex(7)}"
        _SUBSCRIPTIONS[sub_id] = {
            "id": sub_id,
            "plan_id": plan_id,
            "status": "created",
            "notes": notes,
        }
        return parse_subscription(_SUBSCRIPTIONS[sub_id])

    async def cancel_subscription(self, subscription_id: str, *, at_cycle_end: bool) -> None:
        entity = _SUBSCRIPTIONS.get(subscription_id)
        if entity is not None and not at_cycle_end:
            entity["status"] = "cancelled"

    async def fetch_subscription(self, subscription_id: str) -> ProviderSubscription:
        entity = _SUBSCRIPTIONS.get(subscription_id, {"id": subscription_id, "status": "expired"})
        return parse_subscription(entity)

    def verify_checkout(self, *, payment_id: str, subscription_id: str, signature: str) -> bool:
        return signature_matches(
            self._secret, f"{payment_id}|{subscription_id}".encode(), signature
        )

    def verify_webhook(self, raw_body: bytes, signature: str) -> bool:
        return signature_matches(self._secret, raw_body, signature)

    # --- Simulator controls (mock only) ------------------------------------------------------

    def sign(self, raw_body: bytes) -> str:
        return hmac_sha256(self._secret, raw_body)

    def event(
        self,
        event_type: str,
        *,
        subscription: dict[str, Any] | None = None,
        payment: dict[str, Any] | None = None,
        created_at: datetime | None = None,
    ) -> tuple[str, bytes, str]:
        """A signed webhook: (event id, raw body, signature)."""
        payload: dict[str, Any] = {}
        if subscription is not None:
            payload["subscription"] = {"entity": subscription}
        if payment is not None:
            payload["payment"] = {"entity": payment}
        body = json.dumps(
            {
                "entity": "event",
                "event": event_type,
                "contains": list(payload),
                "payload": payload,
                "created_at": int((created_at or datetime.now(UTC)).timestamp()),
            }
        ).encode()
        return f"evt_mock_{secrets.token_hex(8)}", body, self.sign(body)

    def complete_checkout(
        self, subscription_id: str, *, amount_minor: int, currency: str, interval: BillingInterval
    ) -> tuple[dict[str, str], list[tuple[str, bytes, str]]]:
        """What Razorpay Checkout hands the browser, plus the webhooks Razorpay would then send."""
        now = datetime.now(UTC).replace(microsecond=0)
        entity = _SUBSCRIPTIONS.setdefault(subscription_id, {"id": subscription_id})
        entity.update(
            status="active",
            current_start=int(now.timestamp()),
            current_end=int(add_interval(now, interval).timestamp()),
        )
        payment_id = f"pay_mock_{secrets.token_hex(7)}"
        payment = {
            "id": payment_id,
            "amount": amount_minor,
            "currency": currency,
            "status": "captured",
            "method": "upi",
            "created_at": int(now.timestamp()),
        }
        handler = {
            "razorpay_payment_id": payment_id,
            "razorpay_subscription_id": subscription_id,
            "razorpay_signature": self.sign(f"{payment_id}|{subscription_id}".encode()),
        }
        events = [
            self.event("subscription.activated", subscription=dict(entity), created_at=now),
            self.event(
                "subscription.charged",
                subscription=dict(entity),
                payment=payment,
                created_at=now + timedelta(seconds=1),
            ),
        ]
        return handler, events
