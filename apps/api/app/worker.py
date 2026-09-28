"""Background worker: runs queued jobs and the recurring schedule.

    uv run python -m app.worker            # run until stopped (SIGTERM/Ctrl+C finish current jobs)
    uv run python -m app.worker --once     # run every due job once, then exit (tests, cron hosts)

Any number of workers can run: jobs are claimed with `FOR UPDATE SKIP LOCKED`, and each schedule
slot is enqueued once thanks to the unique `dedupe_key`.
"""

import argparse
import asyncio
import contextlib
import os
import signal
import socket
import sys
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import text

# Importing these registers their @job functions.
import app.ai.food_scan_service
import app.jobs.scheduled
import app.services.billing_service
import app.services.report_service  # noqa: F401
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.observability import init_sentry
from app.database.session import SessionFactory, engine
from app.jobs.queue import decode, enqueue_row, registered
from app.jobs.scheduled import SCHEDULE

logger = structlog.get_logger(__name__)

WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
STALE_AFTER = timedelta(minutes=15)

_CLAIM = text(
    """
    UPDATE jobs SET status = 'running', attempts = attempts + 1,
                    locked_at = now(), locked_by = :worker
    WHERE id = (
        SELECT id FROM jobs
        WHERE status = 'queued' AND run_at <= now()
        ORDER BY run_at
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING id, name, payload, attempts, max_attempts
    """
)
# A worker that died mid-job leaves it 'running'; put it back in the queue.
_REQUEUE_STALE = text(
    """
    UPDATE jobs
    SET status = CASE WHEN attempts >= max_attempts THEN 'failed' ELSE 'queued' END,
        finished_at = CASE WHEN attempts >= max_attempts THEN now() END,
        last_error = coalesce(last_error, 'worker stopped while running this job'),
        locked_at = NULL, locked_by = NULL
    WHERE status = 'running' AND locked_at < now() - make_interval(secs => :stale)
    """
)


def _slot_key(name: str, every: timedelta, now: datetime) -> str:
    slot = int(now.timestamp() // every.total_seconds())
    return f"cron:{name}:{slot}"


async def schedule_due(now: datetime | None = None) -> int:
    """Enqueues the current slot of every scheduled task (no-op if already enqueued)."""
    now = now or datetime.now(UTC)
    created = 0
    for task in SCHEDULE:
        if await enqueue_row(
            task.job, {}, dedupe_key=_slot_key(task.job, task.every, now), max_attempts=1
        ):
            created += 1
    return created


async def run_one() -> bool:
    """Claims and runs a single job. Returns False when the queue is empty."""
    settings = get_settings()
    async with SessionFactory() as db:
        row = (await db.execute(_CLAIM, {"worker": WORKER_ID})).first()
        await db.commit()
    if row is None:
        return False

    log = logger.bind(job=row.name, job_id=str(row.id), attempt=row.attempts)
    error: str | None = None
    try:
        await asyncio.wait_for(
            registered(row.name)(**decode(row.payload)), timeout=settings.job_timeout_seconds
        )
    except Exception as exc:
        log.exception("job_failed")
        error = f"{type(exc).__name__}: {exc}"[:2000]

    async with SessionFactory() as db:
        if error is None:
            await db.execute(
                text("UPDATE jobs SET status = 'done', finished_at = now() WHERE id = :id"),
                {"id": row.id},
            )
        elif row.attempts < row.max_attempts:
            # Exponential backoff: 30 s, 2 min, 8 min...
            delay = 30 * 4 ** (row.attempts - 1)
            await db.execute(
                text(
                    "UPDATE jobs SET status = 'queued', last_error = :err, locked_at = NULL, "
                    "run_at = now() + make_interval(secs => :delay) WHERE id = :id"
                ),
                {"id": row.id, "err": error, "delay": delay},
            )
        else:
            await db.execute(
                text(
                    "UPDATE jobs SET status = 'failed', last_error = :err, finished_at = now() "
                    "WHERE id = :id"
                ),
                {"id": row.id, "err": error},
            )
        await db.commit()
    return True


async def requeue_stale() -> None:
    async with SessionFactory() as db:
        await db.execute(_REQUEUE_STALE, {"stale": STALE_AFTER.total_seconds()})
        await db.commit()


async def run_until_empty() -> int:
    ran = 0
    while await run_one():
        ran += 1
    return ran


async def _consume(stop: asyncio.Event) -> None:
    poll = get_settings().worker_poll_seconds
    while not stop.is_set():
        try:
            if await run_one():
                continue
        except Exception:
            logger.exception("worker_loop_error")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=poll)


async def _schedule(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await requeue_stale()
            await schedule_due()
        except Exception:
            logger.exception("scheduler_error")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=30)


async def main(once: bool = False) -> int:
    settings = get_settings()
    configure_logging(settings)
    init_sentry(settings, component="worker")
    try:
        if once:
            await requeue_stale()
            await schedule_due()
            ran = await run_until_empty()
            logger.info("worker_once_finished", jobs=ran)
            return 0

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            # Windows has no signal handlers here; Ctrl+C raises KeyboardInterrupt instead.
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, stop.set)
        logger.info("worker_started", worker=WORKER_ID, concurrency=settings.worker_concurrency)
        await asyncio.gather(
            _schedule(stop), *(_consume(stop) for _ in range(settings.worker_concurrency))
        )
        return 0
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("--once", action="store_true", help="Run due jobs once, then exit")
    args = parser.parse_args()
    try:
        sys.exit(asyncio.run(main(once=args.once)))
    except KeyboardInterrupt:
        sys.exit(0)
