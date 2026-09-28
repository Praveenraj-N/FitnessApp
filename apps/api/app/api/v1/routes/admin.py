"""Admin API. Every route requires the admin role (checked on the router, so no route can
forget it), and every change is audit-logged by the service it calls."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status

from app.api.deps import DbSession, ReqCtx, require_role
from app.api.uploads import read_upload
from app.integrations.storage.base import ObjectStorage
from app.integrations.storage.service import get_storage
from app.models.enums import AccountStatus, FoodSource, PaymentStatus, SubscriptionStatus, UserRole
from app.models.user import User
from app.schemas.admin import (
    AdminExerciseIn,
    AdminExerciseRow,
    AdminExerciseUpdate,
    AdminFoodCreate,
    AdminFoodDetail,
    AdminFoodRow,
    AdminFoodUpdate,
    AdminMealPlanRow,
    AdminMealPlanUpdate,
    AdminPaymentEventRow,
    AdminPaymentRow,
    AdminSubscriptionRow,
    AdminUserDetail,
    AdminUserRow,
    AdminUserUpdate,
    AnnouncementIn,
    AnnouncementOut,
    AuditRow,
    ImportResult,
    Metric,
    Overview,
    SystemHealth,
    TimeSeries,
)
from app.schemas.common import Envelope, Message, Page, ok
from app.services import admin_catalog as catalog
from app.services import admin_service as svc

AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]
router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_role(UserRole.ADMIN))]
)
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
CSV_MAX_BYTES = 2 * 1024 * 1024


# --- Metrics ----------------------------------------------------------------------------------


@router.get("/metrics/overview", response_model=Envelope[Overview])
async def overview(db: DbSession) -> Envelope[Overview]:
    return ok(await svc.overview(db))


@router.get("/metrics/timeseries", response_model=Envelope[TimeSeries])
async def timeseries(
    db: DbSession, metric: Metric, days: Annotated[int, Query(ge=7, le=90)] = 30
) -> Envelope[TimeSeries]:
    return ok(await svc.timeseries(db, metric, days))


# --- Users ------------------------------------------------------------------------------------


@router.get("/users", response_model=Envelope[Page[AdminUserRow]])
async def users(
    db: DbSession,
    q: str | None = None,
    role: UserRole | None = None,
    account_status: Annotated[AccountStatus | None, Query(alias="status")] = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> Envelope[Page[AdminUserRow]]:
    return ok(
        await svc.list_users(db, q=q, role=role, status=account_status, limit=limit, offset=offset)
    )


@router.get("/users/{user_id}", response_model=Envelope[AdminUserDetail])
async def user(user_id: UUID, db: DbSession) -> Envelope[AdminUserDetail]:
    return ok(await svc.user_detail(db, user_id))


@router.patch("/users/{user_id}", response_model=Envelope[AdminUserDetail])
async def update_user(
    user_id: UUID, data: AdminUserUpdate, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AdminUserDetail]:
    """Suspend or reactivate (admins), or change a role (super admins, with their password)."""
    return ok(await svc.update_user(db, actor, user_id, data, ctx))


# --- Foods ------------------------------------------------------------------------------------


@router.get("/foods", response_model=Envelope[Page[AdminFoodRow]])
async def foods(
    db: DbSession,
    q: str | None = None,
    source: FoodSource | None = None,
    verified: bool | None = None,
    active: bool | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> Envelope[Page[AdminFoodRow]]:
    return ok(
        await catalog.list_foods(
            db, q=q, source=source, verified=verified, active=active, limit=limit, offset=offset
        )
    )


@router.post(
    "/foods", status_code=status.HTTP_201_CREATED, response_model=Envelope[AdminFoodDetail]
)
async def create_food(
    data: AdminFoodCreate, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AdminFoodDetail]:
    return ok(await catalog.create_food(db, actor, data, ctx))


@router.post("/foods/import", response_model=Envelope[ImportResult])
async def import_foods(
    actor: AdminUser,
    db: DbSession,
    ctx: ReqCtx,
    file: Annotated[UploadFile, File(description="UTF-8 CSV, up to 2 MB and 2,000 rows")],
    dry_run: bool = True,
) -> Envelope[ImportResult]:
    """Creates or updates admin foods keyed by `ref`. Dry run by default; any row error saves
    nothing."""
    content = await read_upload(file, CSV_MAX_BYTES)
    return ok(await catalog.import_foods(db, actor, content, dry_run=dry_run, ctx=ctx))


@router.get("/foods/{food_id}", response_model=Envelope[AdminFoodDetail])
async def food(food_id: UUID, db: DbSession) -> Envelope[AdminFoodDetail]:
    return ok(await catalog.get_food(db, food_id))


@router.patch("/foods/{food_id}", response_model=Envelope[AdminFoodDetail])
async def update_food(
    food_id: UUID, data: AdminFoodUpdate, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AdminFoodDetail]:
    """Deactivate with `is_active: false` (foods are never deleted: diary entries point to them)."""
    return ok(await catalog.update_food(db, actor, food_id, data, ctx))


@router.post("/foods/{food_id}/verify", response_model=Envelope[AdminFoodDetail])
async def verify_food(
    food_id: UUID, actor: AdminUser, db: DbSession, ctx: ReqCtx, verified: bool = True
) -> Envelope[AdminFoodDetail]:
    return ok(await catalog.verify_food(db, actor, food_id, verified, ctx))


# --- Exercises --------------------------------------------------------------------------------


@router.get("/exercises", response_model=Envelope[Page[AdminExerciseRow]])
async def exercises(
    db: DbSession,
    q: str | None = None,
    active: bool | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> Envelope[Page[AdminExerciseRow]]:
    return ok(await catalog.list_exercises(db, q=q, active=active, limit=limit, offset=offset))


@router.post(
    "/exercises", status_code=status.HTTP_201_CREATED, response_model=Envelope[AdminExerciseRow]
)
async def create_exercise(
    data: AdminExerciseIn, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AdminExerciseRow]:
    return ok(await catalog.create_exercise(db, actor, data, ctx))


@router.patch("/exercises/{exercise_id}", response_model=Envelope[AdminExerciseRow])
async def update_exercise(
    exercise_id: UUID, data: AdminExerciseUpdate, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AdminExerciseRow]:
    return ok(await catalog.update_exercise(db, actor, exercise_id, data, ctx))


# --- Meal plans and announcements -------------------------------------------------------------


@router.get("/meal-plans", response_model=Envelope[list[AdminMealPlanRow]])
async def meal_plans(db: DbSession) -> Envelope[list[AdminMealPlanRow]]:
    return ok(await catalog.list_meal_plans(db))


@router.patch("/meal-plans/{slug}", response_model=Envelope[AdminMealPlanRow])
async def update_meal_plan(
    slug: str, data: AdminMealPlanUpdate, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AdminMealPlanRow]:
    return ok(await catalog.update_meal_plan(db, actor, slug, data, ctx))


@router.get("/announcements", response_model=Envelope[list[AnnouncementOut]])
async def announcements(db: DbSession) -> Envelope[list[AnnouncementOut]]:
    return ok(await catalog.list_announcements(db))


@router.post(
    "/announcements", status_code=status.HTTP_201_CREATED, response_model=Envelope[AnnouncementOut]
)
async def create_announcement(
    data: AnnouncementIn, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AnnouncementOut]:
    return ok(await catalog.save_announcement(db, actor, data, ctx))


@router.put("/announcements/{announcement_id}", response_model=Envelope[AnnouncementOut])
async def update_announcement(
    announcement_id: UUID, data: AnnouncementIn, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[AnnouncementOut]:
    return ok(await catalog.save_announcement(db, actor, data, ctx, announcement_id))


@router.delete("/announcements/{announcement_id}", response_model=Envelope[Message])
async def delete_announcement(
    announcement_id: UUID, actor: AdminUser, db: DbSession, ctx: ReqCtx
) -> Envelope[Message]:
    await catalog.delete_announcement(db, actor, announcement_id, ctx)
    return ok(Message(message="Announcement deleted."))


# --- Billing views, audit log, health ---------------------------------------------------------


@router.get("/payments", response_model=Envelope[Page[AdminPaymentRow]])
async def payments(
    db: DbSession,
    payment_status: Annotated[PaymentStatus | None, Query(alias="status")] = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> Envelope[Page[AdminPaymentRow]]:
    return ok(await svc.payments(db, status=payment_status, limit=limit, offset=offset))


@router.get("/subscriptions", response_model=Envelope[Page[AdminSubscriptionRow]])
async def subscriptions(
    db: DbSession,
    subscription_status: Annotated[SubscriptionStatus | None, Query(alias="status")] = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> Envelope[Page[AdminSubscriptionRow]]:
    return ok(await svc.subscriptions(db, status=subscription_status, limit=limit, offset=offset))


@router.get("/payment-events", response_model=Envelope[Page[AdminPaymentEventRow]])
async def payment_events(
    db: DbSession, failed_only: bool = False, limit: Limit = 25, offset: Offset = 0
) -> Envelope[Page[AdminPaymentEventRow]]:
    return ok(await svc.payment_events(db, failed_only=failed_only, limit=limit, offset=offset))


@router.get("/audit-logs", response_model=Envelope[Page[AuditRow]])
async def audit_logs(
    db: DbSession,
    action: str | None = None,
    actor: str | None = None,
    target_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Envelope[Page[AuditRow]]:
    return ok(
        await svc.audit_logs(
            db, action=action, actor=actor, target_id=target_id, limit=limit, offset=offset
        )
    )


@router.get("/system/health", response_model=Envelope[SystemHealth])
async def system_health(db: DbSession, storage: Storage) -> Envelope[SystemHealth]:
    return ok(await svc.health(db, storage))
