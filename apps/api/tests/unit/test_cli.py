from httpx import AsyncClient
from sqlalchemy import select

from app.cli import set_role
from app.database.session import SessionFactory
from app.models.audit import AuditLog
from app.models.enums import UserRole
from tests.conftest import API, ClientFactory, signed_in


async def test_set_role_promotes_and_audits(make_client: ClientFactory) -> None:
    client: AsyncClient = await signed_in(make_client, "owner@example.com")
    result = await set_role("OWNER@example.com", UserRole.SUPER_ADMIN)
    assert result == "owner@example.com: user -> super_admin"

    me = (await client.get(f"{API}/users/me")).json()["data"]
    assert me["user"]["role"] == "super_admin"
    async with SessionFactory() as db:
        entry = (
            await db.execute(select(AuditLog).where(AuditLog.action == "admin.role_changed"))
        ).scalar_one()
    assert entry.metadata_ == {"from": "user", "to": "super_admin", "source": "cli"}


async def test_set_role_unknown_email() -> None:
    assert "No account" in await set_role("ghost@example.com", UserRole.ADMIN)
