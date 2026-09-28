"""The Postgres job queue and worker (JOB_QUEUE=postgres in production)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text

from app import worker
from app.database.session import SessionFactory
from app.jobs.queue import _REGISTRY, PostgresQueue, job
from app.jobs.scheduled import SCHEDULE
from app.models.jobs import Job

CALLS: list[str] = []


@job("test_echo")
async def _echo(word: str, count: int = 1) -> None:
    CALLS.append(word * count)


@job("test_explode")
async def _explode() -> None:
    raise RuntimeError("boom")


@pytest.fixture(autouse=True)
async def empty_queue() -> AsyncIterator[None]:
    CALLS.clear()
    async with SessionFactory() as db:
        await db.execute(text("DELETE FROM jobs"))
        await db.commit()
    yield
    async with SessionFactory() as db:
        await db.execute(text("DELETE FROM jobs"))
        await db.commit()


async def _jobs() -> list[Job]:
    async with SessionFactory() as db:
        return list((await db.scalars(select(Job).order_by(Job.created_at))).all())


async def test_queued_jobs_run_once_with_their_arguments() -> None:
    queue = PostgresQueue()
    await queue.enqueue("test_echo", word="ha", count=3)
    await queue.enqueue("test_echo", word="hi")
    assert await worker.run_until_empty() == 2
    assert sorted(CALLS) == ["hahaha", "hi"]
    assert {j.status for j in await _jobs()} == {"done"}
    assert await worker.run_until_empty() == 0


async def test_unknown_job_names_are_refused_when_queued() -> None:
    with pytest.raises(KeyError):
        await PostgresQueue().enqueue("no_such_job")


async def test_failures_retry_with_backoff_then_fail() -> None:
    await PostgresQueue().enqueue("test_explode")
    assert await worker.run_until_empty() == 1
    [row] = await _jobs()
    assert row.status == "queued" and row.attempts == 1
    assert row.last_error == "RuntimeError: boom"
    assert row.run_at > datetime.now(UTC)  # not retried straight away

    for _ in range(2):  # skip the backoff
        async with SessionFactory() as db:
            await db.execute(text("UPDATE jobs SET run_at = now()"))
            await db.commit()
        await worker.run_until_empty()
    [row] = await _jobs()
    assert row.status == "failed" and row.attempts == 3 and row.finished_at is not None


async def test_stale_running_jobs_are_requeued() -> None:
    await PostgresQueue().enqueue("test_echo", word="again")
    async with SessionFactory() as db:
        await db.execute(
            text(
                "UPDATE jobs SET status = 'running', attempts = 1, "
                "locked_at = now() - interval '1 hour'"
            )
        )
        await db.commit()
    await worker.requeue_stale()
    assert await worker.run_until_empty() == 1
    assert CALLS == ["again"]


async def test_each_schedule_slot_is_enqueued_once() -> None:
    now = datetime.now(UTC)
    assert await worker.schedule_due(now) == len(SCHEDULE)
    assert await worker.schedule_due(now) == 0  # a second worker in the same slot
    rows = await _jobs()
    assert {r.name for r in rows} == {s.job for s in SCHEDULE}
    assert all(r.name in _REGISTRY for r in rows)
    assert await worker.run_until_empty() == len(SCHEDULE)
    assert {r.status for r in await _jobs()} == {"done"}
