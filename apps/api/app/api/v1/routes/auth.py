from fastapi import APIRouter, BackgroundTasks, Request, Response, status
from fastapi.responses import JSONResponse

from app.api.deps import AppSettings, Auth, CurrentUser, DbSession, Limiter, Mailer, ReqCtx
from app.core.cookies import (
    clear_session_cookies,
    csrf_cookie,
    refresh_cookie,
    set_csrf_cookie,
    set_session_cookies,
)
from app.core.errors import AppError, error_response
from app.core.security import generate_token
from app.integrations.email.base import EmailMessage, EmailSender
from app.integrations.email.service import deliver
from app.schemas.auth import (
    ChangePasswordRequest,
    CsrfResponse,
    EmailRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenRequest,
)
from app.schemas.common import Envelope, Message, ok
from app.schemas.user import UserOut
from app.services import account_service, auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

_CHECK_EMAIL = "If this email can be used, we've sent a message with next steps."


def _queue(background: BackgroundTasks, mailer: EmailSender, emails: list[EmailMessage]) -> None:
    # Sent after the response so delivery time can't reveal whether an account exists.
    for message in emails:
        background.add_task(deliver, mailer, message)


@router.get("/csrf", response_model=Envelope[CsrfResponse])
async def csrf(
    request: Request, response: Response, settings: AppSettings
) -> Envelope[CsrfResponse]:
    """Issues (or re-issues) the CSRF cookie. Call once before any POST/PUT/PATCH/DELETE."""
    token = request.cookies.get(csrf_cookie(settings)) or generate_token()
    set_csrf_cookie(response, settings, token)
    return ok(CsrfResponse(csrf_token=token))


@router.post("/register", status_code=status.HTTP_202_ACCEPTED, response_model=Envelope[Message])
async def register(
    data: RegisterRequest,
    background: BackgroundTasks,
    db: DbSession,
    settings: AppSettings,
    limiter: Limiter,
    mailer: Mailer,
    ctx: ReqCtx,
) -> Envelope[Message]:
    await limiter.check("10/hour", "register:ip", ctx.ip or "")
    await limiter.check("3/hour", "register:email", data.email.lower())
    emails: list[EmailMessage] = []
    await auth_service.register(db, settings, ctx, data, emails)
    _queue(background, mailer, emails)
    return ok(Message(message="Check your email to verify your account."))


@router.post("/login", response_model=Envelope[UserOut])
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    limiter: Limiter,
    mailer: Mailer,
    ctx: ReqCtx,
) -> Envelope[UserOut] | JSONResponse:
    await limiter.check("20/hour", "login:ip", ctx.ip or "")
    await limiter.check("5/minute", "login:ip-email", ctx.ip or "", data.email.lower())
    emails: list[EmailMessage] = []
    try:
        issued = await auth_service.login(db, settings, ctx, data.email, data.password, emails)
    except AppError as exc:
        if not emails:
            raise
        # An account waiting for deletion: refuse, but still send the fresh restore link.
        refused = error_response(request, exc.status_code, exc.code, exc.message)
        background = BackgroundTasks()
        _queue(background, mailer, emails)
        refused.background = background
        return refused
    set_session_cookies(response, settings, issued.access_token, issued.refresh_token)
    return ok(UserOut.model_validate(issued.user))


@router.post("/refresh", response_model=Envelope[UserOut])
async def refresh(
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    ctx: ReqCtx,
) -> Envelope[UserOut] | JSONResponse:
    try:
        issued = await auth_service.refresh(
            db, settings, ctx, request.cookies.get(refresh_cookie(settings))
        )
    except AppError as exc:
        # A dead session: clear every auth cookie so the web app's route guard stops
        # treating the browser as signed in.
        failed = error_response(request, exc.status_code, exc.code, exc.message)
        clear_session_cookies(failed, settings)
        return failed
    set_session_cookies(response, settings, issued.access_token, issued.refresh_token)
    return ok(UserOut.model_validate(issued.user))


@router.post("/logout", response_model=Envelope[Message])
async def logout(
    auth: Auth, response: Response, db: DbSession, settings: AppSettings, ctx: ReqCtx
) -> Envelope[Message]:
    await auth_service.logout(db, ctx, auth.user, auth.session_family_id)
    clear_session_cookies(response, settings)
    return ok(Message(message="Logged out."))


@router.post("/logout-all", response_model=Envelope[Message])
async def logout_all(
    user: CurrentUser, response: Response, db: DbSession, settings: AppSettings, ctx: ReqCtx
) -> Envelope[Message]:
    await auth_service.logout_all(db, ctx, user)
    clear_session_cookies(response, settings)
    return ok(Message(message="Logged out of all devices."))


@router.post("/verify-email", response_model=Envelope[Message])
async def verify_email(
    data: TokenRequest, db: DbSession, limiter: Limiter, ctx: ReqCtx
) -> Envelope[Message]:
    await limiter.check("30/hour", "verify:ip", ctx.ip or "")
    await auth_service.verify_email(db, ctx, data.token)
    return ok(Message(message="Email verified."))


@router.post("/resend-verification", response_model=Envelope[Message])
async def resend_verification(
    user: CurrentUser,
    background: BackgroundTasks,
    db: DbSession,
    settings: AppSettings,
    limiter: Limiter,
    mailer: Mailer,
) -> Envelope[Message]:
    await limiter.check("3/hour", "resend:user", str(user.id))
    emails: list[EmailMessage] = []
    await auth_service.resend_verification(db, settings, user, emails)
    _queue(background, mailer, emails)
    return ok(Message(message="If your email isn't verified yet, we've sent a new link."))


@router.post(
    "/forgot-password", status_code=status.HTTP_202_ACCEPTED, response_model=Envelope[Message]
)
async def forgot_password(
    data: EmailRequest,
    background: BackgroundTasks,
    db: DbSession,
    settings: AppSettings,
    limiter: Limiter,
    mailer: Mailer,
    ctx: ReqCtx,
) -> Envelope[Message]:
    await limiter.check("10/hour", "forgot:ip", ctx.ip or "")
    await limiter.check("3/hour", "forgot:email", data.email.lower())
    emails: list[EmailMessage] = []
    await auth_service.forgot_password(db, settings, ctx, data.email, emails)
    _queue(background, mailer, emails)
    return ok(Message(message=_CHECK_EMAIL))


@router.post("/reset-password", response_model=Envelope[Message])
async def reset_password(
    data: ResetPasswordRequest,
    background: BackgroundTasks,
    db: DbSession,
    settings: AppSettings,
    limiter: Limiter,
    mailer: Mailer,
    ctx: ReqCtx,
) -> Envelope[Message]:
    await limiter.check("10/hour", "reset:ip", ctx.ip or "")
    emails: list[EmailMessage] = []
    await auth_service.reset_password(db, settings, ctx, data.token, data.new_password, emails)
    _queue(background, mailer, emails)
    return ok(Message(message="Password updated. You can now log in."))


@router.post("/change-password", response_model=Envelope[Message])
async def change_password(
    data: ChangePasswordRequest,
    auth: Auth,
    background: BackgroundTasks,
    db: DbSession,
    settings: AppSettings,
    limiter: Limiter,
    mailer: Mailer,
    ctx: ReqCtx,
) -> Envelope[Message]:
    await limiter.check("5/15minutes", "change-password:user", str(auth.user.id))
    emails: list[EmailMessage] = []
    await auth_service.change_password(
        db,
        settings,
        ctx,
        auth.user,
        auth.session_family_id,
        data.current_password,
        data.new_password,
        emails,
    )
    _queue(background, mailer, emails)
    return ok(Message(message="Password changed. Other devices have been signed out."))


@router.post("/restore-account", response_model=Envelope[Message])
async def restore_account(
    data: TokenRequest, db: DbSession, limiter: Limiter, ctx: ReqCtx
) -> Envelope[Message]:
    """Cancels a pending deletion using the emailed link. Then log in as usual."""
    await limiter.check("30/hour", "restore:ip", ctx.ip or "")
    await account_service.restore(db, ctx, data.token)
    return ok(Message(message="Your account is restored. You can log in again."))
