"""Background jobs behind a small interface.

* `InProcessQueue` (JOB_QUEUE=in_process, the default for development and tests): jobs run as
  asyncio tasks in the API process, through the same functions a worker runs.
* `PostgresQueue` (JOB_QUEUE=postgres, production): jobs are rows in `jobs`, run by
  `python -m app.worker`. They survive restarts and are retried with backoff. Postgres is used
  instead of Redis so production needs one fewer service; `SELECT ... FOR UPDATE SKIP LOCKED` is
  plenty at this scale (see docs/DEPLOYMENT.md).
"""

import asyncio
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Any, Protocol
from uuid import UUID

import structlog
from sqlalchemy.dialects.postgresql import insert

from app.core.config import JobQueueKind, get_settings
from app.database.session import SessionFactory
from app.models.jobs import Job

logger = structlog.get_logger(__name__)

JobFunc = Callable[..., Awaitable[None]]
_REGISTRY: dict[str, JobFunc] = {}


def job(name: str) -> Callable[[JobFunc], JobFunc]:
    """Registers a job function under a stable name (the name is what gets queued)."""

    def register(func: JobFunc) -> JobFunc:
        _REGISTRY[name] = func
        return func

    return register


def registered(name: str) -> JobFunc:
    func = _REGISTRY.get(name)
    if func is None:
        raise KeyError(f"Unknown job {name!r}")
    return func


class JobQueue(Protocol):
    async def enqueue(self, name: str, **kwargs: Any) -> None: ...

    async def drain(self) -> None: ...


# Job arguments are JSON in Postgres; UUIDs are tagged so they come back as UUIDs.
def encode(kwargs: dict[str, Any]) -> dict[str, Any]:
    return {k: {"__uuid__": str(v)} if isinstance(v, UUID) else v for k, v in kwargs.items()}


def decode(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        k: UUID(v["__uuid__"]) if isinstance(v, dict) and "__uuid__" in v else v
        for k, v in payload.items()
    }


class InProcessQueue:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def running(self) -> int:
        return len(self._tasks)

    async def enqueue(self, name: str, **kwargs: Any) -> None:
        func = registered(name)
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


class PostgresQueue:
    """Writes a row per job in its own short transaction; the worker does the rest."""

    running = 0

    async def enqueue(self, name: str, **kwargs: Any) -> None:
        await enqueue_row(name, kwargs)

    async def drain(self) -> None:
        """Nothing to wait for: jobs live in the database, not in this process."""


async def enqueue_row(
    name: str, kwargs: dict[str, Any], *, dedupe_key: str | None = None, max_attempts: int = 3
) -> bool:
    """Inserts a job row. Returns False when `dedupe_key` was already queued."""
    registered(name)  # fail fast on typos, in the caller's process
    async with SessionFactory() as db:
        stmt = insert(Job).values(
            name=name, payload=encode(kwargs), dedupe_key=dedupe_key, max_attempts=max_attempts
        )
        if dedupe_key is not None:
            stmt = stmt.on_conflict_do_nothing(
                index_elements=[Job.dedupe_key], index_where=Job.dedupe_key.is_not(None)
            )
        result = await db.execute(stmt.returning(Job.id))
        created = result.first() is not None
        await db.commit()
    return created


@lru_cache
def get_job_queue() -> InProcessQueue | PostgresQueue:
    if get_settings().job_queue is JobQueueKind.POSTGRES:
        return PostgresQueue()
    return InProcessQueue()
