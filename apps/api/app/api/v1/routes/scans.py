from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import Response

from app.ai import food_scan_service as svc
from app.api.deps import AppSettings, CurrentUser, DbSession, Limiter, ScanUser
from app.api.uploads import read_upload
from app.integrations.storage.base import ObjectStorage
from app.integrations.storage.service import get_storage
from app.jobs.queue import InProcessQueue, get_job_queue
from app.schemas.ai import ScanConfirm, ScanItemCreate, ScanItemUpdate, ScanOut
from app.schemas.common import Envelope, Message, ok

router = APIRouter(prefix="/nutrition/scans", tags=["food scan"])
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Queue = Annotated[InProcessQueue, Depends(get_job_queue)]


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=Envelope[ScanOut])
async def create_scan(
    user: ScanUser,
    db: DbSession,
    storage: Storage,
    queue: Queue,
    settings: AppSettings,
    limiter: Limiter,
    file: Annotated[
        UploadFile, File(description="Meal photo: JPEG, PNG, WebP or HEIC, up to 10 MB")
    ],
) -> Envelope[ScanOut]:
    """Starts analysing a meal photo. Poll GET /nutrition/scans/{id} until it's `completed`."""
    await limiter.check("10/minute", "scan:user", str(user.id))
    data = await read_upload(file, settings.upload_max_bytes)
    return ok(await svc.create_scan(db, storage, queue, user, data))


@router.get("", response_model=Envelope[list[ScanOut]])
async def list_scans(user: CurrentUser, db: DbSession) -> Envelope[list[ScanOut]]:
    return ok(await svc.list_scans(db, user))


@router.get("/{scan_id}", response_model=Envelope[ScanOut])
async def get_scan(scan_id: UUID, user: CurrentUser, db: DbSession) -> Envelope[ScanOut]:
    return ok(await svc.get_scan(db, user, scan_id))


@router.get("/{scan_id}/image", response_class=Response)
async def scan_image(scan_id: UUID, user: CurrentUser, db: DbSession, storage: Storage) -> Response:
    data = await svc.scan_image(db, storage, user, scan_id)
    return Response(
        content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"}
    )


@router.patch("/{scan_id}/items/{item_id}", response_model=Envelope[ScanOut])
async def update_item(
    scan_id: UUID, item_id: UUID, data: ScanItemUpdate, user: CurrentUser, db: DbSession
) -> Envelope[ScanOut]:
    """Change the food or the grams. Nutrition is recalculated from the food database."""
    return ok(await svc.update_item(db, user, scan_id, item_id, data))


@router.post("/{scan_id}/items", response_model=Envelope[ScanOut])
async def add_item(
    scan_id: UUID, data: ScanItemCreate, user: CurrentUser, db: DbSession
) -> Envelope[ScanOut]:
    """Add a food the scan missed (oil, ghee, a side dish)."""
    return ok(await svc.add_item(db, user, scan_id, data))


@router.delete("/{scan_id}/items/{item_id}", response_model=Envelope[ScanOut])
async def remove_item(
    scan_id: UUID, item_id: UUID, user: CurrentUser, db: DbSession
) -> Envelope[ScanOut]:
    return ok(await svc.remove_item(db, user, scan_id, item_id))


@router.post("/{scan_id}/confirm", response_model=Envelope[ScanOut])
async def confirm(
    scan_id: UUID, data: ScanConfirm, user: CurrentUser, db: DbSession
) -> Envelope[ScanOut]:
    """Writes the reviewed foods to the diary. Nothing is saved before this."""
    return ok(await svc.confirm(db, user, scan_id, data))


@router.delete("/{scan_id}", response_model=Envelope[Message])
async def discard(
    scan_id: UUID, user: CurrentUser, db: DbSession, storage: Storage
) -> Envelope[Message]:
    """Discards the scan and deletes its photo straight away."""
    await svc.discard(db, storage, user, scan_id)
    return ok(Message(message="Scan discarded."))
