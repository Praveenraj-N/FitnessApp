"""Account deletion: grace period, restore link, and the purge (DATABASE.md §7)."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select, text

from app.core.config import get_settings
from app.database.session import SessionFactory
from app.integrations.payments.mock import MockPaymentProvider
from app.integrations.storage.service import get_storage
from app.models.audit import AuditLog
from app.models.billing import Invoice, Payment, Subscription
from app.models.enums import AccountStatus, PaymentStatus
from app.repositories import users
from app.services import account_service
from tests.conftest import (
    API,
    PASSWORD,
    PROFILE,
    ClientFactory,
    make_premium,
    outbox,
    signed_in,
    token_from,
)

EMAIL = "leaving@example.com"
CONFIRM = {"password": PASSWORD, "confirmation": "DELETE"}


async def _delete(client: AsyncClient, body: dict[str, str] = CONFIRM) -> dict:
    response = await client.request("DELETE", f"{API}/users/me", json=body)
    return {"status": response.status_code, **response.json()}


async def _status(email: str) -> AccountStatus | None:
    async with SessionFactory() as db:
        user = await users.get_by_email(db, email)
        return user.status if user else None


async def _age_request(email: str, days: int) -> None:
    async with SessionFactory() as db:
        user = await users.get_by_email(db, email)
        assert user is not None and user.deleted_at is not None
        user.deleted_at = user.deleted_at - timedelta(days=days)
        await db.commit()


async def _purge() -> int:
    async with SessionFactory() as db:
        return await account_service.purge_due(
            db, get_settings(), MockPaymentProvider("mock-secret"), get_storage(), []
        )


async def test_deletion_needs_password_and_confirmation(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, EMAIL)
    wrong = await _delete(client, {"password": "not-my-password", "confirmation": "DELETE"})
    assert wrong["status"] == 400
    assert wrong["error"]["code"] == "INVALID_PASSWORD"
    unconfirmed = await _delete(client, {"password": PASSWORD, "confirmation": "yes"})
    assert unconfirmed["status"] == 422
    assert await _status(EMAIL) is AccountStatus.ACTIVE


async def test_deletion_signs_out_and_blocks_login_until_restored(
    make_client: ClientFactory,
) -> None:
    client = await signed_in(make_client, EMAIL)
    outbox().clear()
    result = await _delete(client)
    assert result["status"] == 200, result
    assert await _status(EMAIL) is AccountStatus.PENDING_DELETION
    delete_on = datetime.fromisoformat(result["data"]["delete_on"])
    assert timedelta(days=13) < delete_on - datetime.now(UTC) <= timedelta(days=14)
    assert outbox()[-1].subject.endswith("account will be deleted")

    # The old session is gone.
    assert (await client.get(f"{API}/users/me")).status_code == 401

    # The right password during the grace period is refused, but sends a fresh restore link.
    other = await make_client()
    outbox().clear()
    refused = await other.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "ACCOUNT_PENDING_DELETION"
    assert len(outbox()) == 1
    fresh = token_from(outbox()[-1])

    # A wrong password reveals nothing and sends nothing.
    outbox().clear()
    wrong = await other.post(
        f"{API}/auth/login", json={"email": EMAIL, "password": "wrong-pass-123"}
    )
    assert wrong.status_code == 401
    assert outbox() == []

    restored = await other.post(f"{API}/auth/restore-account", json={"token": fresh})
    assert restored.status_code == 200, restored.text
    assert await _status(EMAIL) is AccountStatus.ACTIVE
    again = await other.post(f"{API}/auth/restore-account", json={"token": fresh})
    assert again.status_code == 400
    login = await other.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert login.status_code == 200


async def test_older_restore_links_stop_working(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, EMAIL)
    await _delete(client)
    first = token_from(outbox()[-1])
    other = await make_client()
    await other.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    response = await other.post(f"{API}/auth/restore-account", json={"token": first})
    assert response.status_code == 400


async def test_deletion_stops_premium_renewal(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, EMAIL)
    await make_premium(EMAIL)
    assert (await _delete(client))["status"] == 200
    async with SessionFactory() as db:
        sub = (await db.execute(select(Subscription))).scalar_one()
        assert sub.cancel_at_period_end is True


async def test_super_admin_cannot_delete_themselves(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, EMAIL)
    async with SessionFactory() as db:
        await db.execute(
            text("UPDATE users SET role = 'super_admin' WHERE email = :e"), {"e": EMAIL}
        )
        await db.commit()
    result = await _delete(client)
    assert result["status"] == 409
    assert await _status(EMAIL) is AccountStatus.ACTIVE


async def test_purge_waits_for_the_grace_period(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, EMAIL)
    await _delete(client)
    await _age_request(EMAIL, 13)
    assert await _purge() == 0
    assert await _status(EMAIL) is AccountStatus.PENDING_DELETION


async def test_purge_deletes_data_keeps_billing_and_scrubs_audit(
    make_client: ClientFactory,
) -> None:
    client = await signed_in(make_client, EMAIL)
    assert (await client.put(f"{API}/users/me/profile", json=PROFILE)).status_code == 200
    await make_premium(EMAIL)
    async with SessionFactory() as db:
        user = await users.get_by_email(db, EMAIL)
        assert user is not None
        user_id = user.id
        sub = (await db.execute(select(Subscription))).scalar_one()
        payment = Payment(
            user_id=user_id,
            subscription_id=sub.id,
            provider="mock",
            provider_payment_id="pay_purge_test",
            amount_minor=19900,
            currency="INR",
            status=PaymentStatus.CAPTURED,
        )
        db.add(payment)
        await db.flush()
        db.add(
            Invoice(
                user_id=user_id,
                subscription_id=sub.id,
                payment_id=payment.id,
                invoice_number="FT-TEST-0001",
                amount_minor=19900,
                currency="INR",
                description="Premium monthly",
            )
        )
        db.add(
            AuditLog(action="test.with_email", actor_user_id=user_id, metadata_={"email": EMAIL})
        )
        await db.commit()

    await _delete(client)
    await _age_request(EMAIL, 15)
    outbox().clear()
    assert await _purge() == 1
    assert await _purge() == 0  # idempotent

    async with SessionFactory() as db:
        assert await users.get_by_email(db, EMAIL) is None
        profile_rows = await db.scalar(
            text("SELECT count(*) FROM user_profiles WHERE user_id = :id"), {"id": user_id}
        )
        assert profile_rows == 0
        invoice = (await db.execute(select(Invoice))).scalar_one()
        assert invoice.user_id is None
        assert invoice.billing_name == "Test User"
        assert (await db.execute(select(Payment))).scalar_one().user_id is None
        assert (await db.execute(select(Subscription))).scalar_one().user_id is None
        logs = (await db.execute(select(AuditLog))).scalars().all()
        assert all(log.actor_user_id is None for log in logs)
        assert all("email" not in log.metadata_ for log in logs)
        assert any(log.action == "account.purged" and log.target_id == str(user_id) for log in logs)

    # The address is free again.
    await signed_in(make_client, EMAIL)
