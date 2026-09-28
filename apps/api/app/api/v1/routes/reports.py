from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response

from app.api.deps import CurrentUser, DbSession, Limiter, ReportsUser
from app.integrations.storage.base import ObjectStorage
from app.integrations.storage.service import get_storage
from app.jobs.queue import InProcessQueue, get_job_queue
from app.schemas.common import Envelope, ok
from app.schemas.reports import ReportCreate, ReportOut
from app.services import report_service as svc

router = APIRouter(prefix="/reports", tags=["reports"])
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Queue = Annotated[InProcessQueue, Depends(get_job_queue)]


@router.get("", response_model=Envelope[list[ReportOut]])
async def list_reports(user: CurrentUser, db: DbSession) -> Envelope[list[ReportOut]]:
    return ok(await svc.list_reports(db, user))


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=Envelope[ReportOut])
async def create_report(
    data: ReportCreate, user: ReportsUser, db: DbSession, queue: Queue, limiter: Limiter
) -> Envelope[ReportOut]:
    """Premium. Generates in the background; poll the list until it's `completed`."""
    await limiter.check("20/hour", "reports:user", str(user.id))
    return ok(await svc.create(db, queue, user, data))


@router.get("/{report_id}/download", response_class=Response)
async def download(report_id: UUID, user: CurrentUser, db: DbSession, storage: Storage) -> Response:
    data, name, media = await svc.download(db, storage, user, report_id)
    return Response(
        content=data,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "private, no-store",
        },
    )
