from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import AIFeature, AIRole, ScanStatus
from app.models.nutrition import Nutrient


class FoodScan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One meal photo. The model names foods and portions; nutrition always comes from our DB."""

    __tablename__ = "food_scans"
    __table_args__ = (
        Index("ix_food_scans_user_id_created_at", "user_id", "created_at"),
        Index("ix_food_scans_status", "status"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Null once the image is deleted (discarded, confirmed-and-purged or expired).
    image_key: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[ScanStatus] = mapped_column(
        pg_enum(ScanStatus, "scan_status"), default=ScanStatus.PENDING
    )
    provider: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(80))
    is_food_image: Mapped[bool | None] = mapped_column(Boolean)
    raw_response: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    completed_at: Mapped[datetime | None]
    confirmed_at: Mapped[datetime | None]

    items: Mapped[list["FoodScanItem"]] = relationship(
        back_populates="scan",
        cascade="all, delete-orphan",
        order_by="FoodScanItem.position",
        lazy="selectin",
    )


class FoodScanItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A detected (or user-added) food. `food_id` and `grams` are the current, editable values;
    the detected_* and matched_* columns keep what the model and matcher proposed."""

    __tablename__ = "food_scan_items"
    __table_args__ = (
        Index("ix_food_scan_items_scan_id", "scan_id"),
        CheckConstraint("grams IS NULL OR (grams >= 1 AND grams <= 2000)", name="grams_range"),
    )

    scan_id: Mapped[UUID] = mapped_column(ForeignKey("food_scans.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    detected_label: Mapped[str | None] = mapped_column(String(120))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    household_measure: Mapped[str | None] = mapped_column(String(120))
    model_notes: Mapped[str | None] = mapped_column(String(300))
    estimated_grams: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    matched_food_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("food_items.id", ondelete="SET NULL")
    )
    match_score: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    candidate_food_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(Uuid()), default=list, server_default="{}"
    )
    food_id: Mapped[UUID | None] = mapped_column(ForeignKey("food_items.id", ondelete="SET NULL"))
    grams: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    calories: Mapped[Decimal | None] = mapped_column(Nutrient)
    protein_g: Mapped[Decimal | None] = mapped_column(Nutrient)
    carbs_g: Mapped[Decimal | None] = mapped_column(Nutrient)
    fat_g: Mapped[Decimal | None] = mapped_column(Nutrient)
    user_added: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    user_edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    food_log_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("food_logs.id", ondelete="SET NULL")
    )

    scan: Mapped[FoodScan] = relationship(back_populates="items")


class AIConversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (Index("ix_ai_conversations_user_id_updated_at", "user_id", "updated_at"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))


class AIMessage(UUIDPrimaryKeyMixin, Base):
    """Content is stored exactly as sent to or received from the model (content blocks), so the
    conversation replays byte-for-byte on the next turn."""

    __tablename__ = "ai_messages"
    __table_args__ = (
        Index("ix_ai_messages_conversation_id_created_at", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE")
    )
    role: Mapped[AIRole] = mapped_column(pg_enum(AIRole, "ai_role"))
    content: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # What the user sees for this message (user text or the final answer); tool turns have none.
    display_text: Mapped[str | None] = mapped_column(Text)
    tools_used: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), default=list, server_default="{}"
    )
    # Set when the safety pre-filter answered instead of the model.
    safety_category: Mapped[str | None] = mapped_column(String(40))
    provider: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AIUsageEvent(Base):
    """One model call. Append-only; drives quotas, cost tracking and admin metrics."""

    __tablename__ = "ai_usage_events"
    __table_args__ = (
        Index("ix_ai_usage_events_user_feature_created", "user_id", "feature", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    feature: Mapped[AIFeature] = mapped_column(pg_enum(AIFeature, "ai_feature"))
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_micro_usd: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error_code: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
