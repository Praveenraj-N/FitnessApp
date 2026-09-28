"""Plans, subscriptions and money. Entitlements change only through verified provider webhooks."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import BillingInterval, PaymentStatus, SubscriptionStatus


class Plan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Paid plans, seeded from seeds/plans.yaml. The free tier is having no active subscription."""

    __tablename__ = "plans"
    __table_args__ = (CheckConstraint("price_minor > 0", name="price_positive"),)

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(300))
    price_minor: Mapped[int] = mapped_column(Integer)  # paise
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    interval: Mapped[BillingInterval] = mapped_column(pg_enum(BillingInterval, "billing_interval"))
    # The provider's plan ID (Razorpay plan_...). Set per environment in the seed file.
    provider_plan_id: Mapped[str | None] = mapped_column(String(80))
    entitlements: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")


class Subscription(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        Index("ix_subscriptions_user_id_status", "user_id", "status"),
        Index("ix_subscriptions_status_updated_at", "status", "updated_at"),
    )

    # Billing records outlive the account (statutory retention); purge sets this to NULL.
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("plans.id", ondelete="RESTRICT"))
    provider: Mapped[str] = mapped_column(String(20))
    provider_subscription_id: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[SubscriptionStatus] = mapped_column(
        pg_enum(SubscriptionStatus, "subscription_status"), default=SubscriptionStatus.CREATED
    )
    current_period_start: Mapped[datetime | None]
    current_period_end: Mapped[datetime | None]
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    cancelled_at: Mapped[datetime | None]
    checkout_verified_at: Mapped[datetime | None]
    # Provider timestamp of the newest applied event; older events never overwrite newer state.
    last_event_at: Mapped[datetime | None]

    plan: Mapped[Plan] = relationship(lazy="joined")


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (Index("ix_payments_user_id_created_at", "user_id", "created_at"),)

    # Billing records outlive the account (statutory retention); purge sets this to NULL.
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    subscription_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL")
    )
    provider: Mapped[str] = mapped_column(String(20))
    provider_payment_id: Mapped[str] = mapped_column(String(80), unique=True)
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[PaymentStatus] = mapped_column(pg_enum(PaymentStatus, "payment_status"))
    method: Mapped[str | None] = mapped_column(String(30))
    failure_reason: Mapped[str | None] = mapped_column(String(300))
    paid_at: Mapped[datetime | None]


class PaymentEvent(UUIDPrimaryKeyMixin, Base):
    """Every verified webhook, stored before it's applied. The unique key makes replays no-ops."""

    __tablename__ = "payment_events"
    __table_args__ = (
        UniqueConstraint("provider", "provider_event_id", name="uq_payment_events_provider_event"),
    )

    provider: Mapped[str] = mapped_column(String(20))
    provider_event_id: Mapped[str] = mapped_column(String(100))
    event_type: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    processed_at: Mapped[datetime | None]
    processing_error: Mapped[str | None] = mapped_column(Text)


class Invoice(UUIDPrimaryKeyMixin, Base):
    """A payment receipt for each captured payment (not a GST tax invoice; see docs)."""

    __tablename__ = "invoices"
    __table_args__ = (Index("ix_invoices_user_id_issued_at", "user_id", "issued_at"),)

    # Billing records outlive the account (statutory retention); purge sets this to NULL.
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    subscription_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL")
    )
    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payments.id", ondelete="CASCADE"), unique=True
    )
    invoice_number: Mapped[str] = mapped_column(String(30), unique=True)
    amount_minor: Mapped[int] = mapped_column(Integer)
    tax_minor: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(3))
    description: Mapped[str] = mapped_column(String(200))
    # Snapshot kept when the account is purged, so the receipt still names who paid.
    billing_name: Mapped[str | None] = mapped_column(String(100))
    storage_key: Mapped[str | None] = mapped_column(String(200))
    issued_at: Mapped[datetime] = mapped_column(server_default=func.now())
