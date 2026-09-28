from functools import lru_cache

from app.core.config import PaymentProvider as ProviderName
from app.core.config import get_settings
from app.integrations.payments.base import PaymentProvider
from app.integrations.payments.mock import MockPaymentProvider
from app.integrations.payments.razorpay import RazorpayProvider


@lru_cache
def get_payment_provider() -> PaymentProvider:
    settings = get_settings()
    if settings.payment_provider is ProviderName.RAZORPAY:
        return RazorpayProvider(
            key_id=settings.razorpay_key_id,
            key_secret=settings.razorpay_key_secret,
            webhook_secret=settings.razorpay_webhook_secret,
            api_base=settings.razorpay_api_base,
        )
    return MockPaymentProvider(settings.mock_payment_secret)
