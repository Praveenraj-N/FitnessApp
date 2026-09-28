from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

import structlog
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.cookies import access_cookie
from app.core.errors import AppError, unauthenticated
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.core.security import decode_access_token
from app.database.session import get_db
from app.integrations.email.base import EmailSender
from app.integrations.email.service import get_email_sender
from app.models.enums import AccountStatus, UserRole
from app.models.user import User
from app.repositories import sessions, users
from app.services.audit_service import RequestContext

DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
Limiter = Annotated[RateLimiter, Depends(get_rate_limiter)]
Mailer = Annotated[EmailSender, Depends(get_email_sender)]


def get_request_context(request: Request) -> RequestContext:
    return RequestContext.from_request(request)


ReqCtx = Annotated[RequestContext, Depends(get_request_context)]


@dataclass(frozen=True)
class AuthContext:
    user: User
    session_family_id: UUID


async def get_auth_context(request: Request, db: DbSession, settings: AppSettings) -> AuthContext:
    token = request.cookies.get(access_cookie(settings))
    claims = decode_access_token(settings, token) if token else None
    if claims is None:
        raise unauthenticated()
    # Checked on every request so logout and "sign out other devices" take effect immediately.
    if not await sessions.is_family_active(db, claims.session_family_id, claims.user_id):
        raise unauthenticated("Session expired. Please log in again.")
    user = await users.get_by_id(db, claims.user_id)
    if user is None or user.status is not AccountStatus.ACTIVE:
        raise unauthenticated()
    structlog.contextvars.bind_contextvars(user_id=str(user.id))
    return AuthContext(user, claims.session_family_id)


Auth = Annotated[AuthContext, Depends(get_auth_context)]


async def get_current_user(auth: Auth) -> User:
    return auth.user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_verified_email(user: CurrentUser) -> User:
    if not user.email_verified:
        raise AppError("EMAIL_NOT_VERIFIED", "Verify your email address to use this feature.", 403)
    return user


VerifiedUser = Annotated[User, Depends(require_verified_email)]


async def require_ai_access(user: VerifiedUser, settings: AppSettings) -> User:
    """AI features cost money per call: a verified email always, and premium once it exists."""
    if settings.ai_require_premium:
        raise AppError("PREMIUM_REQUIRED", "This feature is part of FitTrack Premium.", 403)
    return user


AIUser = Annotated[User, Depends(require_ai_access)]

_ROLE_RANK = {UserRole.USER: 0, UserRole.ADMIN: 1, UserRole.SUPER_ADMIN: 2}


def require_role(minimum: UserRole):  # type: ignore[no-untyped-def]
    async def _check(user: CurrentUser) -> User:
        if _ROLE_RANK[user.role] < _ROLE_RANK[minimum]:
            raise AppError("FORBIDDEN", "You don't have access to this resource.", 403)
        return user

    return _check
