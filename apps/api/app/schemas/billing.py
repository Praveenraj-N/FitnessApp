from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import BillingInterval, PaymentStatus, SubscriptionStatus


class Feature(BaseModel):
    code: str
    label: str


class BillingPlanOut(BaseModel):
    code: str
    name: str
    description: str | None
    price_minor: int = Field(description="Price in paise.")
    currency: str
    interval: BillingInterval
    monthly_equivalent_minor: int
    features: list[Feature]


class PlansOut(BaseModel):
    free_features: list[str]
    plans: list[BillingPlanOut]
    provider: str
    is_test_mode: bool


class SubscriptionOut(BaseModel):
    id: UUID
    plan: BillingPlanOut
    status: SubscriptionStatus
    provider: str
    current_period_start: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    cancelled_at: datetime | None


class BillingStatus(BaseModel):
    is_premium: bool
    entitlements: list[str]
    subscription: SubscriptionOut | None = Field(
        description="The active subscription, else the newest one awaiting payment confirmation."
    )
    activating: bool = Field(description="Checkout verified; waiting for the payment webhook.")


class CheckoutIn(BaseModel):
    plan_code: str = Field(min_length=1, max_length=40)


class CheckoutOut(BaseModel):
    provider: str
    key_id: str
    subscription_id: str
    name: str
    description: str
    prefill_email: str
    prefill_name: str | None


class VerifyIn(BaseModel):
    razorpay_payment_id: str = Field(min_length=1, max_length=80)
    razorpay_subscription_id: str = Field(min_length=1, max_length=80)
    razorpay_signature: str = Field(min_length=1, max_length=200)


class MockCheckoutIn(BaseModel):
    subscription_id: str = Field(min_length=1, max_length=80)


class PaymentOut(BaseModel):
    id: UUID
    amount_minor: int
    currency: str
    status: PaymentStatus
    method: str | None
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime
    receipt_id: UUID | None
    receipt_number: str | None
