import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.database.session import SessionFactory
from app.integrations.payments.mock import MockPaymentProvider
from app.integrations.payments.razorpay import RazorpayProvider
from app.integrations.payments.service import get_payment_provider
from app.jobs.queue import _REGISTRY, get_job_queue
from app.main import app
from app.models.billing import Payment, Subscription
from app.models.enums import SubscriptionStatus
from app.services import billing_service
from tests.conftest import API, PROFILE, ClientFactory, signed_in

B = f"{API}/billing"


def mock() -> MockPaymentProvider:
    provider = get_payment_provider()
    assert isinstance(provider, MockPaymentProvider)
    return provider


async def member(
    make_client: ClientFactory, email: str = "payer@example.com", verify: bool = True
) -> AsyncClient:
    client = await signed_in(make_client, email, verify=verify)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    return client


async def status(client: AsyncClient) -> dict[str, Any]:
    return (await client.get(f"{B}/subscription")).json()["data"]  # type: ignore[no-any-return]


async def start_checkout(client: AsyncClient, plan: str = "premium_monthly") -> str:
    response = await client.post(f"{B}/checkout", json={"plan_code": plan})
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert body["provider"] == "mock" and body["key_id"] == "rzp_test_mock"
    return str(body["subscription_id"])


async def post_webhook(client: AsyncClient, event: tuple[str, bytes, str]) -> httpx.Response:
    event_id, body, signature = event
    return await client.post(
        f"{API}/webhooks/razorpay",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature,
            "X-Razorpay-Event-Id": event_id,
        },
    )


async def buy(client: AsyncClient, plan: str = "premium_monthly") -> str:
    sub_id = await start_checkout(client, plan)
    handler = (await client.post(f"{B}/mock/complete", json={"subscription_id": sub_id})).json()[
        "data"
    ]
    verified = await client.post(f"{B}/verify", json=handler)
    assert verified.status_code == 200, verified.text
    await get_job_queue().drain()
    return sub_id


async def test_plans_are_public_and_priced_by_the_server(client: AsyncClient) -> None:
    data = (await client.get(f"{B}/plans")).json()["data"]
    assert data["provider"] == "mock" and data["is_test_mode"] is True
    codes = {p["code"]: p for p in data["plans"]}
    assert codes["premium_monthly"]["price_minor"] == 19900
    assert codes["premium_yearly"]["monthly_equivalent_minor"] == round(149900 / 12)
    assert any(f["code"] == "ai_coach" for f in codes["premium_monthly"]["features"])
    assert data["free_features"]


async def test_free_accounts_are_refused_premium_features(make_client: ClientFactory) -> None:
    client = await member(make_client)
    today = datetime.now(UTC).date()
    checks = [
        await client.post(f"{API}/nutrition/scans", files={"file": ("m.jpg", b"x", "image/jpeg")}),
        await client.post(f"{API}/ai/conversations"),
        await client.get(f"{API}/workouts/analytics"),
        await client.get(
            f"{API}/nutrition/analytics",
            params={"start": (today - timedelta(days=29)).isoformat(), "end": today.isoformat()},
        ),
    ]
    for response in checks:
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "PREMIUM_REQUIRED"
    week = await client.get(
        f"{API}/nutrition/analytics",
        params={"start": (today - timedelta(days=6)).isoformat(), "end": today.isoformat()},
    )
    assert week.status_code == 200


class HeldQueue:
    """Holds jobs until released, so the test controls when the webhooks arrive."""

    def __init__(self) -> None:
        self.jobs: list[tuple[str, dict[str, Any]]] = []

    async def enqueue(self, name: str, **kwargs: Any) -> None:
        self.jobs.append((name, kwargs))

    async def release(self) -> None:
        for name, kwargs in self.jobs:
            await _REGISTRY[name](**kwargs)
        self.jobs.clear()


async def test_mock_purchase_grants_premium_only_after_the_webhook(
    make_client: ClientFactory,
) -> None:
    held = HeldQueue()
    app.dependency_overrides[get_job_queue] = lambda: held
    try:
        await _purchase_flow(make_client, held)
    finally:
        app.dependency_overrides.pop(get_job_queue, None)


async def _purchase_flow(make_client: ClientFactory, held: HeldQueue) -> None:
    client = await member(make_client)
    sub_id = await start_checkout(client)
    handler = (await client.post(f"{B}/mock/complete", json={"subscription_id": sub_id})).json()[
        "data"
    ]
    assert [name for name, _ in held.jobs] == ["deliver_mock_webhook", "deliver_mock_webhook"]

    # The browser's success callback alone never grants anything.
    bad = await client.post(f"{B}/verify", json={**handler, "razorpay_signature": "0" * 64})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "INVALID_SIGNATURE"
    verified = (await client.post(f"{B}/verify", json=handler)).json()["data"]
    assert verified["activating"] is True and verified["is_premium"] is False
    assert (await client.get(f"{API}/workouts/analytics")).status_code == 403

    await held.release()  # the signed webhooks arrive
    data = await status(client)
    assert data["is_premium"] is True and data["activating"] is False
    assert data["subscription"]["status"] == "active"
    assert set(data["entitlements"]) >= {"ai_food_scan", "ai_coach", "meal_plans", "reports"}
    assert (await client.get(f"{API}/workouts/analytics")).status_code == 200

    payments = (await client.get(f"{B}/payments")).json()["data"]
    assert len(payments) == 1 and payments[0]["status"] == "captured"
    assert payments[0]["amount_minor"] == 19900 and payments[0]["receipt_number"].startswith("FT-")
    pdf = await client.get(f"{B}/receipts/{payments[0]['receipt_id']}")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "attachment" in pdf.headers["content-disposition"]

    again = await client.post(f"{B}/checkout", json={"plan_code": "premium_yearly"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "ALREADY_SUBSCRIBED"


async def test_webhooks_are_verified_idempotent_and_ordered(make_client: ClientFactory) -> None:
    client = await member(make_client)
    sub_id = await buy(client)
    provider = mock()

    forged = await client.post(
        f"{API}/webhooks/razorpay",
        content=b'{"event":"subscription.cancelled"}',
        headers={"X-Razorpay-Signature": "deadbeef", "Content-Type": "application/json"},
    )
    assert forged.status_code == 400

    # A replayed charge doesn't create a second payment.
    payment = {
        "id": "pay_dup_1",
        "amount": 19900,
        "currency": "INR",
        "status": "captured",
        "method": "card",
    }
    charged = provider.event(
        "subscription.charged", subscription={"id": sub_id, "status": "active"}, payment=payment
    )
    first = await post_webhook(client, charged)
    second = await post_webhook(client, charged)
    assert first.json()["data"]["message"] == "applied"
    assert second.json()["data"]["message"] == "duplicate"
    async with SessionFactory() as db:
        count = len(
            (
                await db.execute(select(Payment).where(Payment.provider_payment_id == "pay_dup_1"))
            ).all()
        )
    assert count == 1

    # Out of order: a newer cancellation, then an older "active" arrives late. Cancelled wins.
    now = datetime.now(UTC)
    cancelled = provider.event(
        "subscription.cancelled",
        subscription={"id": sub_id, "status": "cancelled"},
        created_at=now + timedelta(minutes=5),
    )
    stale = provider.event(
        "subscription.activated", subscription={"id": sub_id, "status": "active"}, created_at=now
    )
    await post_webhook(client, cancelled)
    await post_webhook(client, stale)
    data = await status(client)
    assert data["is_premium"] is False
    async with SessionFactory() as db:
        sub = (
            await db.execute(
                select(Subscription).where(Subscription.provider_subscription_id == sub_id)
            )
        ).scalar_one()
    assert sub.status is SubscriptionStatus.CANCELLED

    # Even a newer event can't reopen a finished subscription.
    reopen = provider.event(
        "subscription.activated",
        subscription={"id": sub_id, "status": "active"},
        created_at=now + timedelta(hours=1),
    )
    await post_webhook(client, reopen)
    assert (await status(client))["is_premium"] is False


async def test_cancel_keeps_premium_until_the_period_ends(make_client: ClientFactory) -> None:
    client = await member(make_client)
    sub_id = await buy(client)
    data = (await client.post(f"{B}/cancel")).json()["data"]
    assert data["is_premium"] is True and data["subscription"]["cancel_at_period_end"] is True

    end = mock().event(
        "subscription.cancelled",
        subscription={"id": sub_id, "status": "cancelled"},
        created_at=datetime.now(UTC) + timedelta(days=30),
    )
    await post_webhook(client, end)
    assert (await status(client))["is_premium"] is False
    assert (await client.post(f"{B}/cancel")).status_code == 409


async def test_failed_renewal_halts_premium(make_client: ClientFactory) -> None:
    client = await member(make_client)
    sub_id = await buy(client)
    later = datetime.now(UTC) + timedelta(days=31)
    failed = {
        "id": "pay_fail_1",
        "amount": 19900,
        "currency": "INR",
        "status": "failed",
        "error_description": "Insufficient funds",
    }
    await post_webhook(
        client,
        mock().event(
            "payment.failed",
            subscription={"id": sub_id, "status": "active"},
            payment=failed,
            created_at=later,
        ),
    )
    await post_webhook(
        client,
        mock().event(
            "subscription.halted",
            subscription={"id": sub_id, "status": "halted"},
            created_at=later + timedelta(minutes=1),
        ),
    )
    assert (await status(client))["is_premium"] is False
    history = (await client.get(f"{B}/payments")).json()["data"]
    assert history[0]["status"] == "failed" and history[0]["failure_reason"] == "Insufficient funds"
    titles = [
        n["title"] for n in (await client.get(f"{API}/notifications")).json()["data"]["items"]
    ]
    assert titles == ["Your Premium renewal failed", "Premium is active"]


async def test_checkout_rules(make_client: ClientFactory) -> None:
    unverified = await member(make_client, "new@example.com", verify=False)
    assert (
        await unverified.post(f"{B}/checkout", json={"plan_code": "premium_monthly"})
    ).status_code == 403
    client = await member(make_client)
    assert (await client.post(f"{B}/checkout", json={"plan_code": "platinum"})).status_code == 422
    sub_id = await start_checkout(client)
    stranger = await member(make_client, "stranger@example.com")
    handler = (await client.post(f"{B}/mock/complete", json={"subscription_id": sub_id})).json()[
        "data"
    ]
    assert (await stranger.post(f"{B}/verify", json=handler)).status_code == 404


async def test_reconcile_closes_abandoned_checkouts(make_client: ClientFactory) -> None:
    client = await member(make_client)
    sub_id = await start_checkout(client)
    async with SessionFactory() as db:
        await db.execute(
            update(Subscription)
            .where(Subscription.provider_subscription_id == sub_id)
            .values(created_at=datetime.now(UTC) - timedelta(days=2))
        )
        await db.commit()
        assert await billing_service.reconcile(db, mock()) >= 1
        sub = (
            await db.execute(
                select(Subscription).where(Subscription.provider_subscription_id == sub_id)
            )
        ).scalar_one()
    assert sub.status is SubscriptionStatus.EXPIRED


# --- Razorpay adapter contract ----------------------------------------------------------------


async def test_razorpay_requests_and_signatures() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/subscriptions"):
            return httpx.Response(
                200, json={"id": "sub_TEST123", "entity": "subscription", "status": "created"}
            )
        if request.url.path.endswith("/cancel"):
            return httpx.Response(200, json={"id": "sub_TEST123", "status": "active"})
        return httpx.Response(
            200,
            json={
                "id": "sub_TEST123",
                "status": "active",
                "current_start": 1790000000,
                "current_end": 1792592000,
            },
        )

    rp = RazorpayProvider(
        key_id="rzp_test_key",
        key_secret="key_secret",
        webhook_secret="hook_secret",
        api_base="https://api.razorpay.com/v1",
        transport=httpx.MockTransport(handler),
    )
    created = await rp.create_subscription(
        plan_id="plan_ABC", total_count=120, notes={"user_id": "u1"}
    )
    await rp.cancel_subscription("sub_TEST123", at_cycle_end=True)
    fetched = await rp.fetch_subscription("sub_TEST123")

    assert created.id == "sub_TEST123" and created.status is SubscriptionStatus.CREATED
    assert fetched.status is SubscriptionStatus.ACTIVE and fetched.current_end is not None
    assert seen[0].headers["authorization"].startswith("Basic ")
    assert json.loads(seen[0].content) == {
        "plan_id": "plan_ABC",
        "total_count": 120,
        "customer_notify": 1,
        "notes": {"user_id": "u1"},
    }
    assert seen[1].url.path == "/v1/subscriptions/sub_TEST123/cancel"
    assert json.loads(seen[1].content) == {"cancel_at_cycle_end": 1}

    # Signatures: HMAC-SHA256 hex, checkout over "payment_id|subscription_id".
    good = hmac.new(b"key_secret", b"pay_1|sub_TEST123", hashlib.sha256).hexdigest()
    assert rp.verify_checkout(payment_id="pay_1", subscription_id="sub_TEST123", signature=good)
    assert not rp.verify_checkout(payment_id="pay_2", subscription_id="sub_TEST123", signature=good)
    body = b'{"event":"subscription.charged"}'
    assert rp.verify_webhook(body, hmac.new(b"hook_secret", body, hashlib.sha256).hexdigest())
    assert not rp.verify_webhook(
        body + b" ", hmac.new(b"hook_secret", body, hashlib.sha256).hexdigest()
    )


@pytest.mark.parametrize("value", ["", "not-a-signature"])
async def test_empty_or_garbage_signatures_fail(value: str) -> None:
    assert not mock().verify_webhook(b"{}", value)


async def test_verify_after_the_webhook_never_undoes_activation(make_client: ClientFactory) -> None:
    """The webhook can beat the browser's verify call; verify must not undo the activation."""
    client = await member(make_client)
    sub_id = await start_checkout(client)
    handler = (await client.post(f"{B}/mock/complete", json={"subscription_id": sub_id})).json()[
        "data"
    ]
    await get_job_queue().drain()  # webhooks first
    assert (await status(client))["is_premium"] is True
    verified = (await client.post(f"{B}/verify", json=handler)).json()["data"]
    assert verified["is_premium"] is True and verified["activating"] is False
