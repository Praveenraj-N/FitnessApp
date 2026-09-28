"""Unexpected errors return the standard envelope, never a stack trace or exception text."""

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.errors import register_exception_handlers


async def test_unhandled_exceptions_hide_details() -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret connection string postgres://user:pw@db")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    text = response.text
    assert "Traceback" not in text and "RuntimeError" not in text and "postgres://" not in text
