from fastapi import APIRouter

from app.api.v1.routes import (
    admin,
    ai,
    auth,
    billing,
    content,
    health,
    meal_plans,
    notifications,
    nutrition,
    progress,
    reports,
    scans,
    tools,
    users,
    workouts,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(tools.router)
api_router.include_router(scans.router)
api_router.include_router(nutrition.router)
api_router.include_router(workouts.router)
api_router.include_router(workouts.achievements_router)
api_router.include_router(progress.router)
api_router.include_router(ai.router)
api_router.include_router(billing.router)
api_router.include_router(billing.webhooks)
api_router.include_router(meal_plans.router)
api_router.include_router(reports.router)
api_router.include_router(content.router)
api_router.include_router(notifications.router)
api_router.include_router(admin.router)
