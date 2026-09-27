from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import DbSession
from app.core.errors import AppError
from app.schemas.common import Envelope, ok

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=Envelope[dict[str, str]])
async def live() -> Envelope[dict[str, str]]:
    return ok({"status": "ok"})


@router.get("/ready", response_model=Envelope[dict[str, str]])
async def ready(db: DbSession) -> Envelope[dict[str, str]]:
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        raise AppError("NOT_READY", "Database unavailable.", 503) from exc
    return ok({"status": "ok", "database": "ok"})
