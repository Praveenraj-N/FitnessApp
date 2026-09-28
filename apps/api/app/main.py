from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai import food_scan_service
from app.api.v1.router import api_router
from app.core.config import Environment, Settings, get_settings
from app.core.cookies import CSRF_HEADER
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.observability import init_sentry
from app.database.session import engine
from app.jobs.queue import InProcessQueue, get_job_queue
from app.middleware.http import CsrfMiddleware, RequestContextMiddleware, SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    queue = get_job_queue()
    if isinstance(queue, InProcessQueue) and settings.app_env is not Environment.TEST:
        # In-process jobs don't survive a restart; pick up scans that were mid-flight.
        await food_scan_service.resume_pending(queue)
    yield
    await queue.drain()
    await engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    init_sentry(settings, component="api")
    docs_enabled = not settings.is_production

    app = FastAPI(
        title="FitTrack AI API",
        version="0.1.0",
        lifespan=lifespan,
        openapi_url=f"{settings.api_prefix}/openapi.json" if docs_enabled else None,
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
    )
    register_exception_handlers(app)

    # Added in reverse: the last one added runs first on the way in.
    app.add_middleware(CsrfMiddleware, settings=settings)
    if not settings.is_production and settings.cors_origins:
        # Production is same-origin via the Next.js proxy, so CORS stays off there.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Content-Type", CSRF_HEADER],
        )
    app.add_middleware(SecurityHeadersMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
