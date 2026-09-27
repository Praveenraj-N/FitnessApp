from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import PhotoPose

Length = Numeric(5, 1)


class BodyMeasurement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One row per day; logging again on the same day updates it."""

    __tablename__ = "body_measurements"
    __table_args__ = (
        UniqueConstraint("user_id", "measured_on", name="uq_body_measurements_user_id_measured_on"),
        CheckConstraint("weight_kg IS NULL OR weight_kg BETWEEN 20 AND 500", name="weight_range"),
        CheckConstraint(
            "body_fat_pct IS NULL OR body_fat_pct BETWEEN 1 AND 75", name="body_fat_range"
        ),
        CheckConstraint(
            "(waist_cm IS NULL OR waist_cm BETWEEN 30 AND 300) AND "
            "(chest_cm IS NULL OR chest_cm BETWEEN 30 AND 300) AND "
            "(hip_cm IS NULL OR hip_cm BETWEEN 30 AND 300) AND "
            "(arm_cm IS NULL OR arm_cm BETWEEN 10 AND 100) AND "
            "(thigh_cm IS NULL OR thigh_cm BETWEEN 20 AND 150) AND "
            "(neck_cm IS NULL OR neck_cm BETWEEN 15 AND 80)",
            name="lengths_range",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    measured_on: Mapped[date]
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    body_fat_pct: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    waist_cm: Mapped[Decimal | None] = mapped_column(Length)
    chest_cm: Mapped[Decimal | None] = mapped_column(Length)
    hip_cm: Mapped[Decimal | None] = mapped_column(Length)
    arm_cm: Mapped[Decimal | None] = mapped_column(Length)
    thigh_cm: Mapped[Decimal | None] = mapped_column(Length)
    neck_cm: Mapped[Decimal | None] = mapped_column(Length)
    notes: Mapped[str | None] = mapped_column(String(300))


class ProgressPhoto(UUIDPrimaryKeyMixin, Base):
    """Metadata only; the images live in object storage under private keys."""

    __tablename__ = "progress_photos"
    __table_args__ = (Index("ix_progress_photos_user_id_taken_on", "user_id", "taken_on"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    taken_on: Mapped[date]
    pose: Mapped[PhotoPose] = mapped_column(pg_enum(PhotoPose, "photo_pose"))
    storage_key: Mapped[str] = mapped_column(Text)
    thumbnail_key: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
