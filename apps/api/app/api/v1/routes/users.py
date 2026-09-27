from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import Auth, CurrentUser, DbSession, ReqCtx
from app.schemas.common import Envelope, Message, ok
from app.schemas.user import (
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
from app.services import user_service

router = APIRouter(prefix="/users/me", tags=["users"])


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
