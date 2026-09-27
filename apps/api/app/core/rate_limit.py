import time
from functools import lru_cache
from typing import cast

from limits import parse
from limits.aio.storage import Storage
from limits.aio.strategies import MovingWindowRateLimiter
from limits.storage import storage_from_string

from app.core.config import get_settings
from app.core.errors import AppError


class RateLimiter:
    """Named, explicit limits so a route can key on IP, email, or user as appropriate."""

    def __init__(self, storage_uri: str, enabled: bool = True) -> None:
        # An async+... URI always yields an async storage.
        self._storage = cast(Storage, storage_from_string(storage_uri))
        self._limiter = MovingWindowRateLimiter(self._storage)
        self.enabled = enabled

    async def check(self, limit: str, scope: str, *identifiers: str) -> None:
        """Consumes one hit for `limit` (e.g. "5/minute"); raises RATE_LIMITED when exhausted."""
        if not self.enabled:
            return
        item = parse(limit)
        if not await self._limiter.hit(item, scope, *identifiers):
            reset_at, _remaining = await self._limiter.get_window_stats(item, scope, *identifiers)
            retry_after = max(1, int(reset_at - time.time()))
            raise AppError(
                "RATE_LIMITED",
                "Too many requests. Please wait and try again.",
                429,
                headers={"Retry-After": str(retry_after)},
            )

    async def reset(self) -> None:
        await self._storage.reset()


@lru_cache
def get_rate_limiter() -> RateLimiter:
    settings = get_settings()
    return RateLimiter(settings.rate_limit_storage_uri, settings.rate_limit_enabled)
