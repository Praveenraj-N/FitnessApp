from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import func, select, text, update

from app.database.session import SessionFactory
from app.models.audit import AuditLog
from app.models.auth import AuthToken, UserSession
from app.models.enums import AccountStatus, TokenPurpose
from app.models.user import User
from tests.conftest import (
    API,
    PASSWORD,
    ClientFactory,
    login,
    outbox,
    register,
    signed_in,
    token_from,
)

NEW_PASSWORD = "a-brand-new-passphrase"


async def _user(email: str) -> User:
    async with SessionFactory() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one()
        return user


async def _audit_actions() -> list[str]:
    async with SessionFactory() as db:
        rows = await db.execute(select(AuditLog.action).order_by(AuditLog.id))
        return list(rows.scalars())


# --- CSRF -----------------------------------------------------------------------------------


async def test_unsafe_request_without_csrf_header_is_rejected(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/login",
        json={"email": "a@example.com", "password": "x"},
        headers={"X-CSRF-Token": ""},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


async def test_csrf_header_must_match_cookie(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/login",
        json={"email": "a@example.com", "password": "x"},
        headers={"X-CSRF-Token": "forged-value"},
    )
    assert response.status_code == 403


# --- Registration ---------------------------------------------------------------------------


async def test_register_creates_unverified_user_and_sends_verification(
    client: AsyncClient,
) -> None:
    await register(client, "New.User@Example.com")
    user = await _user("new.user@example.com")
    assert user.email == "new.user@example.com"
    assert user.email_verified_at is None
    assert user.password_hash and user.password_hash.startswith("$argon2id$")
    assert user.terms_accepted_at and user.health_data_consent_at
    assert outbox()[-1].subject.startswith("Verify your email")
    assert "auth.registered" in await _audit_actions()


async def test_register_existing_email_is_indistinguishable(client: AsyncClient) -> None:
    await register(client, "taken@example.com")
    first = await client.post(
        f"{API}/auth/register",
        json={
            "email": "TAKEN@example.com",
            "password": "another-good-passphrase",
            "name": "Someone",
            "accept_terms": True,
            "health_data_consent": True,
        },
    )
    assert first.status_code == 202
    assert first.json()["data"]["message"] == "Check your email to verify your account."
    assert outbox()[-1].subject.startswith("You already have")
    async with SessionFactory() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 1


async def test_register_rejects_weak_and_common_passwords(client: AsyncClient) -> None:
    for password in ("short", "password123", "weak@example.com"):
        response = await client.post(
            f"{API}/auth/register",
            json={
                "email": "weak@example.com",
                "password": password,
                "name": "Weak",
                "accept_terms": True,
                "health_data_consent": True,
            },
        )
        assert response.status_code == 422, password
        assert response.json()["error"]["code"] in {"WEAK_PASSWORD", "VALIDATION_ERROR"}


async def test_register_requires_consent(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={
            "email": "c@example.com",
            "password": PASSWORD,
            "name": "C",
            "accept_terms": True,
            "health_data_consent": False,
        },
    )
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert any(d["field"] == "health_data_consent" for d in body["error"]["details"])


# --- Email verification ---------------------------------------------------------------------


async def test_verify_email_is_single_use(client: AsyncClient) -> None:
    token = await register(client, "v@example.com")
    ok = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert ok.status_code == 200
    assert (await _user("v@example.com")).email_verified_at is not None
    again = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "INVALID_TOKEN"


async def test_expired_verification_token_is_rejected(client: AsyncClient) -> None:
    token = await register(client, "late@example.com")
    async with SessionFactory() as db:
        await db.execute(
            update(AuthToken).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await db.commit()
    response = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert response.status_code == 400


async def test_resend_verification_invalidates_previous_link(
    make_client: ClientFactory,
) -> None:
    client = await signed_in(make_client, "resend@example.com", verify=False)
    old_token = token_from(outbox()[0])
    response = await client.post(f"{API}/auth/resend-verification")
    assert response.status_code == 200
    new_token = token_from(outbox()[-1])
    assert new_token != old_token
    stale = await client.post(f"{API}/auth/verify-email", json={"token": old_token})
    assert stale.status_code == 400
    fresh = await client.post(f"{API}/auth/verify-email", json={"token": new_token})
    assert fresh.status_code == 200


# --- Login ----------------------------------------------------------------------------------


async def test_login_sets_httponly_cookies_and_returns_user(client: AsyncClient) -> None:
    await register(client, "login@example.com")
    response = await client.post(
        f"{API}/auth/login", json={"email": "LOGIN@example.com", "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.json()["data"]["email"] == "login@example.com"
    set_cookies = response.headers.get_list("set-cookie")
    access = next(c for c in set_cookies if c.startswith("ft_access="))
    refresh = next(c for c in set_cookies if c.startswith("ft_refresh="))
    assert "HttpOnly" in access and "SameSite=lax" in access
    assert "HttpOnly" in refresh and "Path=/api/v1/auth" in refresh
    hint = next(c for c in set_cookies if c.startswith("ft_session="))
    assert "Path=/" in hint and "HttpOnly" in hint
    me = await client.get(f"{API}/users/me")
    assert me.status_code == 200
    assert me.json()["data"]["user"]["email_verified"] is False
    assert (await _user("login@example.com")).last_login_at is not None


async def test_wrong_password_and_unknown_email_look_identical(client: AsyncClient) -> None:
    await register(client, "known@example.com")
    wrong = await client.post(
        f"{API}/auth/login", json={"email": "known@example.com", "password": "not-the-password"}
    )
    unknown = await client.post(
        f"{API}/auth/login", json={"email": "nobody@example.com", "password": "not-the-password"}
    )
    assert wrong.status_code == unknown.status_code == 401
    wrong_error, unknown_error = wrong.json()["error"], unknown.json()["error"]
    assert (wrong_error["code"], wrong_error["message"]) == (
        unknown_error["code"],
        unknown_error["message"],
    )
    assert (await _audit_actions()).count("auth.login_failed") == 2


async def test_login_is_rate_limited(client: AsyncClient) -> None:
    await register(client, "brute@example.com")
    for _ in range(5):
        response = await client.post(
            f"{API}/auth/login", json={"email": "brute@example.com", "password": "guess-guess-1"}
        )
        assert response.status_code == 401
    blocked = await client.post(
        f"{API}/auth/login", json={"email": "brute@example.com", "password": PASSWORD}
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert int(blocked.headers["Retry-After"]) >= 1


async def test_suspended_user_cannot_log_in(client: AsyncClient) -> None:
    await register(client, "suspended@example.com")
    async with SessionFactory() as db:
        await db.execute(update(User).values(status=AccountStatus.SUSPENDED))
        await db.commit()
    response = await client.post(
        f"{API}/auth/login", json={"email": "suspended@example.com", "password": PASSWORD}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_SUSPENDED"


# --- Sessions: refresh, rotation, logout ------------------------------------------------------


async def test_refresh_rotates_token(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, "rotate@example.com")
    old_refresh = client.cookies.get("ft_refresh")
    response = await client.post(f"{API}/auth/refresh")
    assert response.status_code == 200
    assert client.cookies.get("ft_refresh") != old_refresh
    assert (await client.get(f"{API}/users/me")).status_code == 200


async def test_refresh_reuse_after_grace_revokes_session(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, "stolen@example.com")
    old_refresh = client.cookies.get("ft_refresh")
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200
    async with SessionFactory() as db:
        await db.execute(
            update(UserSession)
            .where(UserSession.rotated_at.is_not(None))
            .values(rotated_at=datetime.now(UTC) - timedelta(minutes=5))
        )
        await db.commit()

    attacker = await make_client()
    attacker.cookies.set("ft_refresh", old_refresh or "", path="/api/v1/auth")
    replay = await attacker.post(f"{API}/auth/refresh")
    assert replay.status_code == 401

    # The legitimate holder of the newest token is signed out too.
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
    assert (await client.get(f"{API}/users/me")).status_code == 401
    assert "auth.refresh_reuse_detected" in await _audit_actions()


async def test_concurrent_refresh_within_grace_does_not_revoke(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, "twotabs@example.com")
    old_refresh = client.cookies.get("ft_refresh")
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200

    other_tab = await make_client()
    other_tab.cookies.set("ft_refresh", old_refresh or "", path="/api/v1/auth")
    assert (await other_tab.post(f"{API}/auth/refresh")).status_code == 401
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200


async def test_refresh_without_cookie_is_unauthenticated(client: AsyncClient) -> None:
    response = await client.post(f"{API}/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    assert any(c.startswith('ft_session=""') for c in response.headers.get_list("set-cookie"))


async def test_logout_revokes_access_token_immediately(make_client: ClientFactory) -> None:
    client = await signed_in(make_client, "bye@example.com")
    access = client.cookies.get("ft_access") or ""
    logout = await client.post(f"{API}/auth/logout")
    assert logout.status_code == 200
    assert any(c.startswith('ft_session=""') for c in logout.headers.get_list("set-cookie"))

    replay = await make_client()
    replay.cookies.set("ft_access", access)
    assert (await replay.get(f"{API}/users/me")).status_code == 401


async def test_logout_all_signs_out_every_device(make_client: ClientFactory) -> None:
    phone = await signed_in(make_client, "multi@example.com")
    laptop = await make_client()
    await login(laptop, "multi@example.com")
    assert (await phone.post(f"{API}/auth/logout-all")).status_code == 200
    assert (await laptop.get(f"{API}/users/me")).status_code == 401


# --- Password reset & change ----------------------------------------------------------------


async def test_forgot_password_unknown_email_is_indistinguishable(client: AsyncClient) -> None:
    response = await client.post(f"{API}/auth/forgot-password", json={"email": "ghost@example.com"})
    assert response.status_code == 202
    assert outbox() == []


async def test_password_reset_flow(make_client: ClientFactory) -> None:
    session = await signed_in(make_client, "forgot@example.com")
    client = await make_client()
    response = await client.post(
        f"{API}/auth/forgot-password", json={"email": "forgot@example.com"}
    )
    assert response.status_code == 202
    token = token_from(outbox()[-1])

    reset = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert reset.status_code == 200
    assert outbox()[-1].subject.endswith("password was changed")
    # Existing sessions are revoked, the old password no longer works, the new one does.
    assert (await session.get(f"{API}/users/me")).status_code == 401
    old = await client.post(
        f"{API}/auth/login", json={"email": "forgot@example.com", "password": PASSWORD}
    )
    assert old.status_code == 401
    await login(client, "forgot@example.com", NEW_PASSWORD)
    # Single use.
    again = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": "yet-another-pass-1"}
    )
    assert again.status_code == 400


async def test_new_reset_request_invalidates_older_link(client: AsyncClient) -> None:
    await register(client, "twice@example.com")
    await client.post(f"{API}/auth/forgot-password", json={"email": "twice@example.com"})
    first = token_from(outbox()[-1])
    await client.post(f"{API}/auth/forgot-password", json={"email": "twice@example.com"})
    second = token_from(outbox()[-1])
    stale = await client.post(
        f"{API}/auth/reset-password", json={"token": first, "new_password": NEW_PASSWORD}
    )
    assert stale.status_code == 400
    fresh = await client.post(
        f"{API}/auth/reset-password", json={"token": second, "new_password": NEW_PASSWORD}
    )
    assert fresh.status_code == 200


async def test_reset_marks_unverified_email_verified(client: AsyncClient) -> None:
    await register(client, "unverified@example.com")
    await client.post(f"{API}/auth/forgot-password", json={"email": "unverified@example.com"})
    token = token_from(outbox()[-1])
    await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert (await _user("unverified@example.com")).email_verified_at is not None


async def test_reset_rejects_weak_password_without_consuming_token(client: AsyncClient) -> None:
    await register(client, "weakreset@example.com")
    await client.post(f"{API}/auth/forgot-password", json={"email": "weakreset@example.com"})
    token = token_from(outbox()[-1])
    weak = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": "password123"}
    )
    assert weak.status_code == 422
    ok = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert ok.status_code == 200


async def test_change_password_keeps_current_session_only(make_client: ClientFactory) -> None:
    current = await signed_in(make_client, "change@example.com")
    other = await make_client()
    await login(other, "change@example.com")

    wrong = await current.post(
        f"{API}/auth/change-password",
        json={"current_password": "not-my-password", "new_password": NEW_PASSWORD},
    )
    assert wrong.status_code == 400
    assert wrong.json()["error"]["code"] == "INVALID_PASSWORD"

    changed = await current.post(
        f"{API}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200
    assert (await current.get(f"{API}/users/me")).status_code == 200
    assert (await other.get(f"{API}/users/me")).status_code == 401
    assert "auth.password_changed" in await _audit_actions()


async def test_tokens_are_stored_hashed(client: AsyncClient) -> None:
    raw = await register(client, "hashed@example.com")
    async with SessionFactory() as db:
        stored = await db.scalar(
            select(AuthToken.token_hash).where(AuthToken.purpose == TokenPurpose.EMAIL_VERIFY)
        )
        raw_matches = await db.scalar(
            text("SELECT count(*) FROM auth_tokens WHERE encode(token_hash, 'escape') = :raw"),
            {"raw": raw},
        )
    assert stored is not None and len(stored) == 32
    assert raw_matches == 0
