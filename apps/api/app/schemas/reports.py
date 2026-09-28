from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import JobStatus, ReportFormat, ReportType


class ReportCreate(BaseModel):
    type: ReportType
    format: ReportFormat = ReportFormat.PDF
    period_start: date | None = Field(
        default=None,
        description="Any date in the week or month to report on (default: the last full one).",
    )


class ReportOut(BaseModel):
    id: UUID
    type: ReportType
    format: ReportFormat
    period_start: date
    period_end: date
    status: JobStatus
    error: str | None
    created_at: datetime
    completed_at: datetime | None
