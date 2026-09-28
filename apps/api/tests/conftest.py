import os

# Must be set before any app module reads settings.
os.environ["APP_ENV"] = "test"
os.environ["EMAIL_PROVIDER"] = "memory"
os.environ["RATE_LIMIT_ENABLED"] = "true"
os.environ["RATE_LIMIT_STORAGE_URI"] = "async+memory://"
os.environ["COOKIE_SECURE"] = "false"
os.environ["STORAGE_PROVIDER"] = "local"
os.environ["STORAGE_LOCAL_DIR"] = __import__("tempfile").mkdtemp(prefix="fittrack-test-storage-")
os.environ["JWT_SECRET"] = "test-only-jwt-secret-" + "x" * 40

import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from alembic import command
from app.core.rate_limit import get_rate_limiter
from app.database.session import SessionFactory
from app.integrations.email.adapters import MemoryEmailSender
from app.integrations.email.base import EmailMessage
from app.integrations.email.service import get_email_sender
from app.main import app
from app.models.billing import Plan, Subscription
from app.models.enums import SubscriptionStatus
from app.repositories import users
from app.services import billing_service, meal_plan_service
from app.services.food_seed import seed_foods
from app.services.workout_seed import seed_workouts
from app.utils.ids import uuid7

API = "/api/v1"
PASSWORD = "correct-horse-battery"
_TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Runs the real migrations (down then up) against the test database once per session."""
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    asyncio.run(_seed_foods())


async def _seed_foods() -> None:
    async with SessionFactory() as session:
        await seed_foods(session)
        await seed_workouts(session)
        await billing_service.seed_plans(session)
        await meal_plan_service.seed_meal_plans(session)


@pytest.fixture(autouse=True)
async def clean_state() -> AsyncIterator[None]:
    yield
    async with SessionFactory() as session:
        # Row deletes (not TRUNCATE ... CASCADE) so the seeded global foods survive; user-owned
        # rows, including custom foods, go with their user via ON DELETE CASCADE.
        # Billing rows outlive their user by design (ON DELETE SET NULL), so clear them first.
        await session.execute(text("DELETE FROM invoices"))
        await session.execute(text("DELETE FROM payments"))
        await session.execute(text("DELETE FROM subscriptions"))
        await session.execute(text("DELETE FROM users"))
        await session.execute(text("DELETE FROM audit_logs"))
        await session.commit()
    await get_rate_limiter().reset()
    outbox().clear()


def outbox() -> list[EmailMessage]:
    sender = get_email_sender()
    assert isinstance(sender, MemoryEmailSender)
    return sender.outbox


def token_from(message: EmailMessage) -> str:
    match = _TOKEN_RE.search(message.text)
    assert match, f"no token link in email: {message.subject}"
    return match.group(1)


ClientFactory = Callable[[], Awaitable[AsyncClient]]


@pytest.fixture
async def make_client() -> AsyncIterator[ClientFactory]:
    """Each client is an independent browser: own cookie jar and CSRF token."""
    clients: list[AsyncClient] = []

    async def factory() -> AsyncClient:
        client = AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://testserver",
        )
        response = await client.get(f"{API}/auth/csrf")
        client.headers["X-CSRF-Token"] = response.json()["data"]["csrf_token"]
        clients.append(client)
        return client

    yield factory
    for client in clients:
        await client.aclose()


@pytest.fixture
async def client(make_client: ClientFactory) -> AsyncClient:
    return await make_client()


async def register(client: AsyncClient, email: str, password: str = PASSWORD) -> str:
    """Registers and returns the raw email-verification token."""
    response = await client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": password,
            "name": "Test User",
            "accept_terms": True,
            "health_data_consent": True,
        },
    )
    assert response.status_code == 202, response.text
    return token_from(outbox()[-1])


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> None:
    response = await client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text


async def signed_in(
    make_client: ClientFactory, email: str = "user@example.com", verify: bool = True
) -> AsyncClient:
    client = await make_client()
    token = await register(client, email)
    if verify:
        response = await client.post(f"{API}/auth/verify-email", json={"token": token})
        assert response.status_code == 200, response.text
    await login(client, email)
    return client


PROFILE = {
    "date_of_birth": "1996-01-15",
    "sex_for_calculation": "male",
    "height_cm": 175,
    "weight_kg": 70,
    "activity_level": "moderate",
    "fitness_goal": "weight_loss",
    "diet_preference": "non_vegetarian",
    "allergies": ["peanuts"],
    "timezone": "Asia/Kolkata",
}


async def make_premium(email: str) -> None:
    """Gives an account an active Premium subscription directly (billing flows are tested
    separately through signed webhooks)."""
    async with SessionFactory() as db:
        user = await users.get_by_email(db, email)
        assert user is not None
        plan = (await db.execute(select(Plan).where(Plan.code == "premium_monthly"))).scalar_one()
        now = datetime.now(UTC)
        db.add(
            Subscription(
                user_id=user.id,
                plan_id=plan.id,
                provider="mock",
                provider_subscription_id=f"sub_test_{uuid7().hex[-12:]}",
                status=SubscriptionStatus.ACTIVE,
                current_period_start=now,
                current_period_end=now + timedelta(days=30),
            )
        )
        await db.commit()
