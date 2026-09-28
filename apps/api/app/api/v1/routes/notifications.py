from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Envelope, Message, Page, ok
from app.schemas.notifications import NotificationOut, PreferenceOut, PreferencesIn, UnreadCount
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Envelope[Page[NotificationOut]])
async def list_notifications(
    user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> Envelope[Page[NotificationOut]]:
    """Newest first."""
    return ok(await notification_service.list_for(db, user, limit=limit, offset=offset))


@router.get("/unread-count", response_model=Envelope[UnreadCount])
async def unread_count(user: CurrentUser, db: DbSession) -> Envelope[UnreadCount]:
    return ok(UnreadCount(unread=await notification_service.unread_count(db, user)))


@router.post("/read-all", response_model=Envelope[Message])
async def read_all(user: CurrentUser, db: DbSession) -> Envelope[Message]:
    count = await notification_service.mark_all_read(db, user)
    return ok(Message(message=f"Marked {count} as read."))


@router.post("/{notification_id}/read", response_model=Envelope[Message])
async def read_one(notification_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[Message]:
    await notification_service.mark_read(db, user, notification_id)
    return ok(Message(message="Marked as read."))


@router.get("/preferences", response_model=Envelope[list[PreferenceOut]])
async def get_preferences(user: CurrentUser, db: DbSession) -> Envelope[list[PreferenceOut]]:
    return ok(await notification_service.get_preferences(db, user))


@router.put("/preferences", response_model=Envelope[list[PreferenceOut]])
async def put_preferences(
    data: PreferencesIn, user: CurrentUser, db: DbSession
) -> Envelope[list[PreferenceOut]]:
    """Only the types sent change."""
    return ok(await notification_service.set_preferences(db, user, data.preferences))
