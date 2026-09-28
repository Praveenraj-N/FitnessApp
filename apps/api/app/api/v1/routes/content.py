from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.repositories import users
from app.schemas.admin import AnnouncementOut
from app.schemas.common import Envelope, ok
from app.services import admin_catalog
from app.services.user_service import user_today

router = APIRouter(prefix="/announcements", tags=["content"])


@router.get("", response_model=Envelope[list[AnnouncementOut]])
async def active(user: CurrentUser, db: DbSession) -> Envelope[list[AnnouncementOut]]:
    """Published announcements for today, newest first (at most 3)."""
    today = user_today(await users.get_profile(db, user.id))
    return ok(await admin_catalog.active_announcements(db, today))
