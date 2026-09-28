"""Background jobs behind a small interface.

Development and tests use `InProcessQueue`: jobs run as asyncio tasks in the API process, through
the same code path a worker would use. A Redis-backed queue (ARQ) implements the same Protocol
for multi-instance production and is wired in with deployment.
"""

import asyncio
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Any, Protocol

import structlog

logger = structlog.get_logger(__name__)

JobFunc = Callable[..., Awaitable[None]]
_REGISTRY: dict[str, JobFunc] = {}


def job(name: str) -> Callable[[JobFunc], JobFunc]:
    """Registers a job function under a stable name (the name is what gets queued)."""

    def register(func: JobFunc) -> JobFunc:
        _REGISTRY[name] = func
        return func

    return register


class JobQueue(Protocol):
    async def enqueue(self, name: str, **kwargs: Any) -> None: ...


class InProcessQueue:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()

    async def enqueue(self, name: str, **kwargs: Any) -> None:
        func = _REGISTRY.get(name)
        if func is None:
            raise KeyError(f"Unknown job {name!r}")
        task = asyncio.create_task(self._run(name, func, kwargs))
        # Keep a reference so the task isn't garbage-collected mid-run.
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    async def _run(name: str, func: JobFunc, kwargs: dict[str, Any]) -> None:
        try:
            await func(**kwargs)
        except Exception:
            # Jobs record their own failure state; this only stops a crash going unnoticed.
            logger.exception("job_failed", job=name)

    async def drain(self) -> None:
        """Waits for every queued job (tests, and graceful shutdown)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)


@lru_cache
def get_job_queue() -> InProcessQueue:
    return InProcessQueue()
