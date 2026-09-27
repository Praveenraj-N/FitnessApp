from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Environment, get_settings


def _create_engine() -> AsyncEngine:
    settings = get_settings()
    if settings.app_env is Environment.TEST:
        # Tests span event loops; pooled asyncpg connections are bound to the loop that made them.
        return create_async_engine(settings.effective_database_url, poolclass=NullPool)
    return create_async_engine(
        settings.effective_database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )


engine = _create_engine()
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Services commit explicitly; anything left uncommitted is rolled back on exit."""
    async with SessionFactory() as session:
        yield session
