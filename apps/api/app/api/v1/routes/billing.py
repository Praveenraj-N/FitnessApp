from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import Response

from app.api.deps import CurrentUser, DbSession, Limiter, ReqCtx, VerifiedUser
from app.integrations.payments.base import PaymentProvider
from app.integrations.payments.service import get_payment_provider
from app.integrations.storage.base import ObjectStorage
from app.integrations.storage.service import get_storage
from app.jobs.queue import InProcessQueue, get_job_queue
from app.models.billing import Payment
from app.schemas.billing import (
    BillingStatus,
    CheckoutIn,
    CheckoutOut,
    MockCheckoutIn,
    PaymentOut,
    PlansOut,
    VerifyIn,
)
from app.schemas.common import Envelope, Message, ok
from app.services import billing_service as svc
from app.services.pdf import receipt_pdf

router = APIRouter(prefix="/billing", tags=["billing"])
webhooks = APIRouter(prefix="/webhooks", tags=["webhooks"])
Provider = Annotated[PaymentProvider, Depends(get_payment_provider)]
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Queue = Annotated[InProcessQueue, Depends(get_job_queue)]


@router.get("/plans", response_model=Envelope[PlansOut])
async def plans(db: DbSession) -> Envelope[PlansOut]:
    """Public pricing: plans and prices come from the database, never from the client."""
    return ok(await svc.list_plans(db))


@router.get("/subscription", response_model=Envelope[BillingStatus])
async def subscription(user: CurrentUser, db: DbSession) -> Envelope[BillingStatus]:
    return ok(await svc.status(db, user))


@router.post("/checkout", response_model=Envelope[CheckoutOut])
async def checkout(
    data: CheckoutIn,
    user: VerifiedUser,
    db: DbSession,
    provider: Provider,
    limiter: Limiter,
    ctx: ReqCtx,
) -> Envelope[CheckoutOut]:
    """Creates the provider subscription and returns what Razorpay Checkout needs."""
    await limiter.check("10/hour", "checkout:user", str(user.id))
    return ok(await svc.checkout(db, provider, user, data.plan_code, ctx))


@router.post("/verify", response_model=Envelope[BillingStatus])
async def verify(
    data: VerifyIn, user: CurrentUser, db: DbSession, provider: Provider
) -> Envelope[BillingStatus]:
    """Checks the checkout signature. It does not grant Premium; the payment webhook does."""
    return ok(await svc.verify_checkout(db, provider, user, data))


@router.post("/cancel", response_model=Envelope[BillingStatus])
async def cancel(
    user: CurrentUser, db: DbSession, provider: Provider, ctx: ReqCtx
) -> Envelope[BillingStatus]:
    """Cancels at the end of the current period; Premium stays until then."""
    return ok(await svc.cancel(db, provider, user, ctx))


@router.get("/payments", response_model=Envelope[list[PaymentOut]])
async def payments(user: CurrentUser, db: DbSession) -> Envelope[list[PaymentOut]]:
    return ok(await svc.payments(db, user))


@router.get("/receipts/{receipt_id}", response_class=Response)
async def receipt(receipt_id: UUID, user: CurrentUser, db: DbSession, storage: Storage) -> Response:
    """The receipt PDF, generated once and then served from private storage."""
    doc = await svc.owned_receipt(db, user, receipt_id)
    data = await storage.get(doc.storage_key) if doc.storage_key else None
    if data is None:
        payment = await db.get(Payment, doc.payment_id)
        assert payment is not None
        data = receipt_pdf(
            number=doc.invoice_number,
            issued_at=doc.issued_at,
            customer_name=user.name,
            customer_email=user.email,
            description=doc.description,
            amount_minor=doc.amount_minor,
            currency=doc.currency,
            method=payment.method,
            provider_payment_id=payment.provider_payment_id,
        )
        doc.storage_key = f"receipts/{user.id}/{doc.id}.pdf"
        await storage.put(doc.storage_key, data, "application/pdf")
        await db.commit()
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{doc.invoice_number}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/mock/complete", response_model=Envelope[dict[str, str]])
async def mock_complete(
    data: MockCheckoutIn, user: CurrentUser, db: DbSession, provider: Provider, queue: Queue
) -> Envelope[dict[str, str]]:
    """Test checkout, available only with the mock provider (never in production): returns what
    Razorpay Checkout would, and sends the signed webhooks Razorpay would."""
    return ok(await svc.mock_complete_checkout(db, provider, queue, user, data.subscription_id))


@webhooks.post("/razorpay", response_model=Envelope[Message])
async def razorpay_webhook(
    request: Request,
    db: DbSession,
    provider: Provider,
    x_razorpay_signature: Annotated[str, Header()] = "",
    x_razorpay_event_id: Annotated[str | None, Header()] = None,
) -> Envelope[Message]:
    """Verifies the HMAC over the raw body, stores the event once, then applies it."""
    raw = await request.body()
    outcome = await svc.ingest_webhook(db, provider, raw, x_razorpay_signature, x_razorpay_event_id)
    return ok(Message(message=outcome))
