"""Registration, login, session rotation, email verification and password recovery.

Design: docs/ARCHITECTURE.md §7 and docs/SECURITY.md §2.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, unauthenticated
from app.core.security import (
    burn_password_check_time,
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    password_problem,
    verify_password,
)
from app.integrations.email.base import EmailMessage
from app.integrations.email.service import render
from app.models.auth import AuthToken, UserSession
from app.models.enums import AccountStatus, TokenPurpose
from app.models.user import User
from app.repositories import auth_tokens, sessions, users
from app.schemas.auth import RegisterRequest
from app.services import account_service, audit_service
from app.services.audit_service import RequestContext
from app.utils.ids import uuid7

# Two tabs refreshing at once both present the same token; don't treat that as theft.
REFRESH_REUSE_GRACE = timedelta(seconds=10)


@dataclass(frozen=True)
class IssuedSession:
    user: User
    family_id: UUID
    access_token: str
    refresh_token: str


def _now() -> datetime:
    return datetime.now(UTC)


def _invalid_token() -> AppError:
    return AppError("INVALID_TOKEN", "This link is invalid or has expired.", 400)


def _check_password(password: str, email: str) -> None:
    if problem := password_problem(password, email):
        raise AppError(
            "WEAK_PASSWORD", problem, 422, details=[{"field": "password", "issue": problem}]
        )


def _link(settings: Settings, path: str, token: str) -> str:
    return f"{settings.app_base_url}{path}?token={token}"


def _new_auth_token(db: AsyncSession, user_id: UUID, purpose: TokenPurpose, ttl: timedelta) -> str:
    raw = generate_token()
    db.add(
        AuthToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=_now() + ttl,
        )
    )
    return raw


def _verification_email(settings: Settings, user: User, raw_token: str) -> EmailMessage:
    return render(
        "verify_email",
        user.email,
        settings,
        name=user.name,
        link=_link(settings, "/verify-email", raw_token),
        expires_hours=settings.email_verify_token_ttl_hours,
    )


async def _issue_session(
    db: AsyncSession,
    settings: Settings,
    ctx: RequestContext,
    user: User,
    family_id: UUID | None = None,
    absolute_expires_at: datetime | None = None,
) -> IssuedSession:
    now = _now()
    family = family_id or uuid7()
    raw_refresh = generate_token()
    db.add(
        UserSession(
            user_id=user.id,
            family_id=family,
            refresh_token_hash=hash_token(raw_refresh),
            user_agent=ctx.user_agent,
            ip=ctx.ip if ctx.ip != "unknown" else None,
            expires_at=now + timedelta(days=settings.refresh_token_ttl_days),
            absolute_expires_at=absolute_expires_at
            or now + timedelta(days=settings.session_absolute_ttl_days),
        )
    )
    access = create_access_token(settings, user.id, family, user.role.value)
    return IssuedSession(user, family, access, raw_refresh)


async def register(
    db: AsyncSession,
    settings: Settings,
    ctx: RequestContext,
    data: RegisterRequest,
    emails: list[EmailMessage],
) -> None:
    """Always completes the same way so the response can't reveal whether the email exists."""
    email = data.email.lower()
    existing = await users.get_by_email(db, email)
    if existing is not None:
        burn_password_check_time(data.password)
        if existing.status is AccountStatus.ACTIVE:
            emails.append(render("account_exists", existing.email, settings))
        return

    _check_password(data.password, email)
    now = _now()
    user = User(
        email=email,
        name=data.name,
        password_hash=hash_password(data.password),
        terms_accepted_at=now,
        health_data_consent_at=now,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        # Concurrent registration with the same email; behave exactly like the exists branch.
        await db.rollback()
        return
    raw = _new_auth_token(
        db,
        user.id,
        TokenPurpose.EMAIL_VERIFY,
        timedelta(hours=settings.email_verify_token_ttl_hours),
    )
    audit_service.record(db, "auth.registered", ctx, actor_user_id=user.id)
    await db.commit()
    emails.append(_verification_email(settings, user, raw))


_LOGIN_STATUSES = (AccountStatus.ACTIVE, AccountStatus.SUSPENDED, AccountStatus.PENDING_DELETION)


async def login(
    db: AsyncSession,
    settings: Settings,
    ctx: RequestContext,
    email: str,
    password: str,
    emails: list[EmailMessage],
) -> IssuedSession:
    user = await users.get_by_email(db, email.lower())
    usable = user is not None and user.status in _LOGIN_STATUSES
    valid, new_hash = verify_password(password, user.password_hash if user and usable else None)
    if user is None or not usable or not valid:
        audit_service.record(
            db,
            "auth.login_failed",
            ctx,
            actor_user_id=user.id if user else None,
            metadata={} if user else {"reason": "unknown_email"},
        )
        await db.commit()
        raise AppError("INVALID_CREDENTIALS", "Incorrect email or password.", 401)
    if user.status is AccountStatus.SUSPENDED:
        raise AppError("ACCOUNT_SUSPENDED", "This account has been suspended.", 403)
    if user.status is AccountStatus.PENDING_DELETION:
        # The right password proves it's them; a fresh restore link covers a lost email.
        await account_service.resend_restore_link(db, settings, user, emails)
        assert user.deleted_at is not None
        when = account_service.purge_date(settings, user.deleted_at).strftime("%d %B %Y")
        raise AppError(
            "ACCOUNT_PENDING_DELETION",
            f"This account is scheduled for deletion on {when}. "
            "We've emailed you a link to restore it.",
            403,
        )

    if new_hash:
        user.password_hash = new_hash
    user.last_login_at = _now()
    issued = await _issue_session(db, settings, ctx, user)
    audit_service.record(
        db, "auth.login", ctx, actor_user_id=user.id, metadata={"session": str(issued.family_id)}
    )
    await db.commit()
    return issued


async def refresh(
    db: AsyncSession, settings: Settings, ctx: RequestContext, raw_refresh: str | None
) -> IssuedSession:
    if not raw_refresh:
        raise unauthenticated("Session expired. Please log in again.")
    now = _now()
    row = await sessions.get_by_refresh_hash(db, hash_token(raw_refresh))
    if row is None or row.revoked_at is not None:
        raise unauthenticated("Session expired. Please log in again.")

    if row.rotated_at is not None:
        if now - row.rotated_at > REFRESH_REUSE_GRACE:
            # A rotated token came back: assume it was stolen and kill the whole session.
            await sessions.revoke_family(db, row.family_id, now)
            audit_service.record(
                db,
                "auth.refresh_reuse_detected",
                ctx,
                actor_user_id=row.user_id,
                metadata={"session": str(row.family_id)},
            )
            await db.commit()
        raise unauthenticated("Session expired. Please log in again.")

    if row.expires_at <= now or row.absolute_expires_at <= now:
        raise unauthenticated("Session expired. Please log in again.")

    user = await users.get_by_id(db, row.user_id)
    if user is None or user.status is not AccountStatus.ACTIVE:
        await sessions.revoke_family(db, row.family_id, now)
        await db.commit()
        raise unauthenticated("Session expired. Please log in again.")

    row.rotated_at = now
    issued = await _issue_session(
        db,
        settings,
        ctx,
        user,
        family_id=row.family_id,
        absolute_expires_at=row.absolute_expires_at,
    )
    await db.commit()
    return issued


async def logout(db: AsyncSession, ctx: RequestContext, user: User, family_id: UUID) -> None:
    await sessions.revoke_family(db, family_id, _now())
    audit_service.record(
        db, "auth.logout", ctx, actor_user_id=user.id, metadata={"session": str(family_id)}
    )
    await db.commit()


async def logout_all(db: AsyncSession, ctx: RequestContext, user: User) -> None:
    await sessions.revoke_all_for_user(db, user.id, _now())
    audit_service.record(db, "auth.logout_all", ctx, actor_user_id=user.id)
    await db.commit()


async def verify_email(db: AsyncSession, ctx: RequestContext, raw_token: str) -> None:
    now = _now()
    token = await auth_tokens.get_usable(db, hash_token(raw_token), TokenPurpose.EMAIL_VERIFY, now)
    if token is None:
        raise _invalid_token()
    user = await users.get_by_id(db, token.user_id)
    if user is None:
        raise _invalid_token()
    token.used_at = now
    if user.email_verified_at is None:
        user.email_verified_at = now
        audit_service.record(db, "auth.email_verified", ctx, actor_user_id=user.id)
    await db.commit()


async def resend_verification(
    db: AsyncSession, settings: Settings, user: User, emails: list[EmailMessage]
) -> None:
    if user.email_verified:
        return
    now = _now()
    await auth_tokens.invalidate_unused(db, user.id, TokenPurpose.EMAIL_VERIFY, now)
    raw = _new_auth_token(
        db,
        user.id,
        TokenPurpose.EMAIL_VERIFY,
        timedelta(hours=settings.email_verify_token_ttl_hours),
    )
    await db.commit()
    emails.append(_verification_email(settings, user, raw))


async def forgot_password(
    db: AsyncSession,
    settings: Settings,
    ctx: RequestContext,
    email: str,
    emails: list[EmailMessage],
) -> None:
    user = await users.get_by_email(db, email.lower())
    if user is None or user.status is not AccountStatus.ACTIVE:
        return
    await auth_tokens.invalidate_unused(db, user.id, TokenPurpose.PASSWORD_RESET, _now())
    raw = _new_auth_token(
        db,
        user.id,
        TokenPurpose.PASSWORD_RESET,
        timedelta(minutes=settings.password_reset_token_ttl_min),
    )
    audit_service.record(db, "auth.password_reset_requested", ctx, actor_user_id=user.id)
    await db.commit()
    emails.append(
        render(
            "reset_password",
            user.email,
            settings,
            link=_link(settings, "/reset-password", raw),
            expires_minutes=settings.password_reset_token_ttl_min,
        )
    )


async def reset_password(
    db: AsyncSession,
    settings: Settings,
    ctx: RequestContext,
    raw_token: str,
    new_password: str,
    emails: list[EmailMessage],
) -> None:
    now = _now()
    token = await auth_tokens.get_usable(
        db, hash_token(raw_token), TokenPurpose.PASSWORD_RESET, now
    )
    if token is None:
        raise _invalid_token()
    user = await users.get_by_id(db, token.user_id)
    if user is None or user.status is not AccountStatus.ACTIVE:
        raise _invalid_token()
    _check_password(new_password, user.email)

    token.used_at = now
    user.password_hash = hash_password(new_password)
    # Following the emailed link proves control of the address.
    if user.email_verified_at is None:
        user.email_verified_at = now
    await auth_tokens.invalidate_unused(db, user.id, TokenPurpose.PASSWORD_RESET, now)
    await sessions.revoke_all_for_user(db, user.id, now)
    audit_service.record(db, "auth.password_reset", ctx, actor_user_id=user.id)
    await db.commit()
    emails.append(render("password_changed", user.email, settings))


async def change_password(
    db: AsyncSession,
    settings: Settings,
    ctx: RequestContext,
    user: User,
    current_family_id: UUID,
    current_password: str,
    new_password: str,
    emails: list[EmailMessage],
) -> None:
    valid, _ = verify_password(current_password, user.password_hash)
    if not valid:
        raise AppError(
            "INVALID_PASSWORD",
            "Current password is incorrect.",
            400,
            details=[{"field": "current_password", "issue": "incorrect"}],
        )
    _check_password(new_password, user.email)
    user.password_hash = hash_password(new_password)
    await sessions.revoke_all_for_user(db, user.id, _now(), except_family=current_family_id)
    audit_service.record(db, "auth.password_changed", ctx, actor_user_id=user.id)
    await db.commit()
    emails.append(render("password_changed", user.email, settings))
