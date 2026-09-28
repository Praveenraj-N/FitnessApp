from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response, status

from app.api.deps import AppSettings, Auth, CurrentUser, DbSession, Limiter, Mailer, ReqCtx
from app.core.cookies import clear_session_cookies
from app.integrations.email.base import EmailMessage
from app.integrations.email.service import deliver
from app.integrations.payments.base import PaymentProvider
from app.integrations.payments.service import get_payment_provider
from app.schemas.common import Envelope, Message, ok
from app.schemas.user import (
    DeleteAccountRequest,
    DeletionScheduled,
    GoalCreate,
    GoalOut,
    GoalResult,
    MeOut,
    MetricsOut,
    ProfileIn,
    ProfileOut,
    SessionOut,
    UserOut,
    UserUpdate,
)
from app.services import account_service, audit_service, export_service, user_service

router = APIRouter(prefix="/users/me", tags=["users"])

Provider = Annotated[PaymentProvider, Depends(get_payment_provider)]


@router.get("", response_model=Envelope[MeOut])
async def get_me(user: CurrentUser, db: DbSession) -> Envelope[MeOut]:
    return ok(await user_service.get_me(db, user))


@router.patch("", response_model=Envelope[UserOut])
async def update_me(
    data: UserUpdate, user: CurrentUser, db: DbSession, ctx: ReqCtx
) -> Envelope[UserOut]:
    return ok(await user_service.update_user(db, ctx, user, data))


@router.get("/profile", response_model=Envelope[ProfileOut])
async def get_profile(user: CurrentUser, db: DbSession) -> Envelope[ProfileOut]:
    return ok(await user_service.get_profile(db, user))


@router.put("/profile", response_model=Envelope[ProfileOut])
async def put_profile(data: ProfileIn, user: CurrentUser, db: DbSession) -> Envelope[ProfileOut]:
    return ok(await user_service.upsert_profile(db, user, data))


@router.get("/metrics", response_model=Envelope[MetricsOut])
async def get_metrics(user: CurrentUser, db: DbSession) -> Envelope[MetricsOut]:
    """Estimated BMI, BMR, TDEE and suggested targets from the saved profile."""
    return ok(await user_service.get_metrics(db, user))


@router.get("/goals", response_model=Envelope[list[GoalOut]])
async def list_goals(user: CurrentUser, db: DbSession) -> Envelope[list[GoalOut]]:
    return ok(await user_service.list_goals(db, user))


@router.post("/goals", status_code=status.HTTP_201_CREATED, response_model=Envelope[GoalResult])
async def create_goal(
    data: GoalCreate, user: CurrentUser, db: DbSession, ctx: ReqCtx
) -> Envelope[GoalResult]:
    return ok(await user_service.create_goal(db, ctx, user, data))


@router.get("/sessions", response_model=Envelope[list[SessionOut]])
async def list_sessions(auth: Auth, db: DbSession) -> Envelope[list[SessionOut]]:
    return ok(await user_service.list_sessions(db, auth.user, auth.session_family_id))


@router.delete("/sessions/{session_id}", response_model=Envelope[Message])
async def revoke_session(
    session_id: UUID, user: CurrentUser, db: DbSession, ctx: ReqCtx
) -> Envelope[Message]:
    await user_service.revoke_session(db, ctx, user, session_id)
    return ok(Message(message="Signed out of that device."))


@router.get(
    "/export",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}, "description": "ZIP of CSV files"}},
)
async def export_data(user: CurrentUser, db: DbSession, limiter: Limiter, ctx: ReqCtx) -> Response:
    """Everything you've logged, as CSV files in a ZIP."""
    await limiter.check("5/hour", "export:user", str(user.id))
    data = await export_service.build_export(db, user)
    audit_service.record(db, "account.data_exported", ctx, actor_user_id=user.id)
    await db.commit()
    filename = f"fittrack-export-{date.today().isoformat()}.zip"
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("", response_model=Envelope[DeletionScheduled])
async def delete_account(
    data: DeleteAccountRequest,
    user: CurrentUser,
    response: Response,
    background: BackgroundTasks,
    db: DbSession,
    settings: AppSettings,
    provider: Provider,
    limiter: Limiter,
    mailer: Mailer,
    ctx: ReqCtx,
) -> Envelope[DeletionScheduled]:
    """Signs out everywhere and deletes everything after a grace period (see DATABASE.md §7).

    An emailed link restores the account until then. Premium stops renewing straight away.
    """
    await limiter.check("5/15minutes", "delete-account:user", str(user.id))
    emails: list[EmailMessage] = []
    when = await account_service.request_deletion(
        db, settings, provider, ctx, user, data.password, emails
    )
    for message in emails:
        background.add_task(deliver, mailer, message)
    clear_session_cookies(response, settings)
    return ok(
        DeletionScheduled(
            delete_on=when,
            message="Your account will be deleted. We've emailed you a link to restore it.",
        )
    )
