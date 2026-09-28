"""Weekly and monthly reports (PDF or CSV) built from the person's own logs.

Generated in the background and stored privately; every number comes from existing data.
"""

import csv
import io
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.database.session import SessionFactory
from app.integrations.storage.base import ObjectStorage
from app.integrations.storage.service import get_storage
from app.jobs.queue import JobQueue, job
from app.models.enums import JobStatus, ReportFormat, ReportType
from app.models.meal_plans import Report
from app.models.user import User
from app.repositories import users
from app.repositories import workouts as workout_repo
from app.schemas.nutrition import NutritionAnalytics
from app.schemas.reports import ReportCreate, ReportOut
from app.services import nutrition_service, progress_service, workout_service
from app.services.pdf import Document
from app.services.user_service import user_today

logger = structlog.get_logger(__name__)
TYPES_LABEL = {ReportType.WEEKLY: "Weekly report", ReportType.MONTHLY: "Monthly report"}


def period_for(kind: ReportType, today: date, anchor: date | None) -> tuple[date, date]:
    """The last complete week (Mon-Sun) or month, or the one containing `anchor`."""
    if kind is ReportType.WEEKLY:
        if anchor is None:
            start = today - timedelta(days=today.weekday() + 7)
        else:
            start = anchor - timedelta(days=anchor.weekday())
        return start, start + timedelta(days=6)
    base = anchor or (today.replace(day=1) - timedelta(days=1))
    start = base.replace(day=1)
    next_month = (start + timedelta(days=32)).replace(day=1)
    return start, next_month - timedelta(days=1)


def report_out(r: Report) -> ReportOut:
    return ReportOut(
        id=r.id,
        type=r.type,
        format=r.format,
        period_start=r.period_start,
        period_end=r.period_end,
        status=r.status,
        error=r.error,
        created_at=r.created_at,
        completed_at=r.completed_at,
    )


async def create(db: AsyncSession, queue: JobQueue, user: User, data: ReportCreate) -> ReportOut:
    today = user_today(await users.get_profile(db, user.id))
    start, end = period_for(data.type, today, data.period_start)
    if start > today:
        raise AppError("VALIDATION_ERROR", "Choose a period that has started.", 422)
    report = Report(
        user_id=user.id,
        type=data.type,
        format=data.format,
        period_start=start,
        period_end=end,
        status=JobStatus.PENDING,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    await queue.enqueue("generate_report", report_id=report.id)
    return report_out(report)


async def list_reports(db: AsyncSession, user: User) -> list[ReportOut]:
    rows = await db.execute(
        select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()).limit(50)
    )
    return [report_out(r) for r in rows.scalars()]


async def download(
    db: AsyncSession, storage: ObjectStorage, user: User, report_id: UUID
) -> tuple[bytes, str, str]:
    report = await db.get(Report, report_id)
    if report is None or report.user_id != user.id:
        raise not_found("Report not found.")
    if report.status is not JobStatus.COMPLETED or not report.storage_key:
        raise AppError("REPORT_NOT_READY", "This report isn't ready yet.", 409)
    data = await storage.get(report.storage_key)
    if data is None:
        raise not_found("Report not found.")
    ext = report.format.value
    name = f"fittrack-{report.type.value}-{report.period_start.isoformat()}.{ext}"
    media = "application/pdf" if report.format is ReportFormat.PDF else "text/csv"
    return data, name, media


# --- Building ---------------------------------------------------------------------------------


@dataclass
class ReportData:
    title: str
    start: date
    end: date
    nutrition: NutritionAnalytics
    sessions: list[tuple[date, str, int, float | None]]
    weights: list[tuple[date, float]]
    measurements: list[tuple[date, dict[str, float]]]
    records: list[tuple[date, str, str, float]]


async def _gather(db: AsyncSession, user: User, report: Report) -> ReportData:
    start, end = report.period_start, report.period_end
    nutrition = await nutrition_service.analytics(db, user, start, end)
    sessions, _ = await workout_repo.completed_sessions_page(
        db, user.id, exercise_id=None, muscle=None, limit=500, offset=0
    )
    in_range = [s for s in sessions if start <= s.session_date <= end]
    rows = await progress_service._measurements(db, user.id, start, end)
    records = await workout_service.records(db, user)
    return ReportData(
        title=f"{TYPES_LABEL[report.type]}: {start:%d %b} to {end:%d %b %Y}",
        start=start,
        end=end,
        nutrition=nutrition,
        sessions=[
            (
                s.session_date,
                s.name,
                sum(1 for x in s.sets if x.set_type.value == "working"),
                float(s.total_volume_kg) if s.total_volume_kg is not None else None,
            )
            for s in sorted(in_range, key=lambda s: s.session_date)
        ],
        weights=[(m.measured_on, float(m.weight_kg)) for m in rows if m.weight_kg is not None],
        measurements=[
            (
                m.measured_on,
                {
                    f: float(getattr(m, f))
                    for f in ("waist_cm", "chest_cm", "hip_cm", "body_fat_pct")
                    if getattr(m, f) is not None
                },
            )
            for m in rows
            if any(
                getattr(m, f) is not None
                for f in ("waist_cm", "chest_cm", "hip_cm", "body_fat_pct")
            )
        ],
        records=[
            (r.achieved_at.date(), r.exercise_name, r.record_type.value.replace("_", " "), r.value)
            for r in records.timeline
            if start <= r.achieved_at.date() <= end
        ],
    )


def _csv(d: ReportData) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    n = d.nutrition
    w.writerow(["FitTrack AI", d.title])
    w.writerow(["All nutrition and strength values are estimates."])
    w.writerow([])
    w.writerow(["Nutrition by day"])
    w.writerow(
        ["date", "calories", "protein_g", "carbs_g", "fat_g", "target_calories", "target_protein_g"]
    )
    for day in n.days:
        w.writerow(
            [
                day.date,
                round(day.calories),
                round(day.protein_g, 1),
                round(day.carbs_g, 1),
                round(day.fat_g, 1),
                day.target_calories,
                day.target_protein_g,
            ]
        )
    w.writerow([])
    w.writerow(["Workouts"])
    w.writerow(["date", "workout", "working_sets", "volume_kg"])
    w.writerows(d.sessions)
    w.writerow([])
    w.writerow(["Weigh-ins"])
    w.writerow(["date", "weight_kg"])
    w.writerows(d.weights)
    w.writerow([])
    w.writerow(["Personal records"])
    w.writerow(["date", "exercise", "record", "value"])
    w.writerows(d.records)
    return out.getvalue().encode("utf-8-sig")  # BOM so Excel reads the encoding


def _pdf(d: ReportData) -> bytes:
    n = d.nutrition
    doc = Document(d.title)
    doc.para(
        "All nutrition and strength values are estimates based on what you logged.",
        muted=True,
        size=9,
    )

    doc.heading("Nutrition")
    logged = n.days_logged
    if logged == 0:
        doc.para("No food logged in this period.")
    else:
        avg = n.average
        doc.pairs(
            [
                ("Days logged", f"{logged} of {len(n.days)}"),
                ("Average calories", f"{avg.calories:,.0f} kcal"),
                ("Average protein", f"{avg.protein_g:.0f} g"),
                ("Protein target reached", f"{n.protein_target_days} days"),
                ("Within 10% of calorie target", f"{n.calorie_target_days} days"),
            ]
        )
        doc.ln(2)
        doc.grid(
            ["Day", "kcal", "Protein g", "Carbs g", "Fat g", "Target kcal"],
            [
                [
                    day.date.strftime("%a %d %b"),
                    f"{day.calories:,.0f}",
                    f"{day.protein_g:.0f}",
                    f"{day.carbs_g:.0f}",
                    f"{day.fat_g:.0f}",
                    f"{day.target_calories:,.0f}" if day.target_calories else None,
                ]
                for day in n.days
                if day.calories > 0
            ],
            [36, 26, 28, 28, 26, 30],
        )

    doc.heading("Training")
    if not d.sessions:
        doc.para("No workouts logged in this period.")
    else:
        volume = sum(v or 0 for *_, v in d.sessions)
        doc.pairs([("Workouts", str(len(d.sessions))), ("Total volume", f"{volume:,.0f} kg")])
        doc.ln(2)
        doc.grid(
            ["Date", "Workout", "Working sets", "Volume kg"],
            [
                [s[0].strftime("%a %d %b"), s[1], s[2], f"{s[3]:,.0f}" if s[3] else None]
                for s in d.sessions
            ],
            [36, 76, 30, 32],
        )
    if d.records:
        doc.heading("Personal records")
        doc.grid(
            ["Date", "Exercise", "Record", "Value"],
            [[r[0].strftime("%d %b"), r[1], r[2], f"{r[3]:g}"] for r in d.records],
            [30, 70, 44, 30],
        )

    doc.heading("Body")
    if not d.weights and not d.measurements:
        doc.para("No weigh-ins or measurements in this period.")
    if d.weights:
        first, last = d.weights[0], d.weights[-1]
        doc.pairs(
            [
                ("Weigh-ins", str(len(d.weights))),
                ("First", f"{first[1]:.1f} kg on {first[0]:%d %b}"),
                ("Last", f"{last[1]:.1f} kg on {last[0]:%d %b}"),
                ("Change", f"{last[1] - first[1]:+.1f} kg"),
            ]
        )
    return doc.bytes()


@job("generate_report")
async def generate_report_job(report_id: UUID) -> None:
    async with SessionFactory() as db:
        await generate(db, get_storage(), report_id)


async def generate(db: AsyncSession, storage: ObjectStorage, report_id: UUID) -> None:
    report = await db.get(Report, report_id)
    if report is None or report.status is not JobStatus.PENDING:
        return
    user = await users.get_by_id(db, report.user_id)
    if user is None:
        return
    report.status = JobStatus.RUNNING
    await db.commit()
    try:
        data = await _gather(db, user, report)
        body = _pdf(data) if report.format is ReportFormat.PDF else _csv(data)
        key = f"reports/{user.id}/{report.id}.{report.format.value}"
        await storage.put(
            key, body, "application/pdf" if report.format is ReportFormat.PDF else "text/csv"
        )
        report.storage_key = key
        report.status = JobStatus.COMPLETED
    except Exception:
        logger.exception("report_failed", report_id=str(report_id))
        await db.rollback()
        report = await db.get(Report, report_id)
        assert report is not None
        report.status = JobStatus.FAILED
        report.error = "The report couldn't be generated. Try again."
    report.completed_at = datetime.now(UTC)
    await db.commit()
