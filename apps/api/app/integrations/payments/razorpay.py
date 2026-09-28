"""Razorpay Subscriptions over its REST API. Card and UPI details never touch our servers:
the browser completes payment in Razorpay Checkout."""

from typing import Any

import httpx
import structlog

from app.integrations.payments.base import (
    ProviderSubscription,
    parse_subscription,
    signature_matches,
)

logger = structlog.get_logger(__name__)


class PaymentProviderError(Exception):
    pass


class RazorpayProvider:
    name = "razorpay"

    def __init__(
        self,
        *,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        api_base: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.key_id = key_id
        self._key_secret = key_secret
        self._webhook_secret = webhook_secret
        self._client = httpx.AsyncClient(
            base_url=api_base,
            auth=(key_id, key_secret),
            timeout=15,
            transport=transport,
        )

    async def _request(
        self, method: str, path: str, json: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        try:
            response = await self._client.request(method, path, json=json)
        except httpx.HTTPError as exc:
            logger.warning("razorpay_unreachable", path=path, error=type(exc).__name__)
            raise PaymentProviderError("Payments are unavailable right now.") from exc
        if response.status_code >= 400:
            # Razorpay's error body is safe to log (no card data); it helps support.
            logger.warning(
                "razorpay_error", path=path, status=response.status_code, body=response.text[:500]
            )
            raise PaymentProviderError("The payment provider rejected the request.")
        data: dict[str, Any] = response.json()
        return data

    async def create_subscription(
        self, *, plan_id: str, total_count: int, notes: dict[str, str]
    ) -> ProviderSubscription:
        data = await self._request(
            "POST",
            "/subscriptions",
            {"plan_id": plan_id, "total_count": total_count, "customer_notify": 1, "notes": notes},
        )
        return parse_subscription(data)

    async def cancel_subscription(self, subscription_id: str, *, at_cycle_end: bool) -> None:
        await self._request(
            "POST",
            f"/subscriptions/{subscription_id}/cancel",
            {"cancel_at_cycle_end": int(at_cycle_end)},
        )

    async def fetch_subscription(self, subscription_id: str) -> ProviderSubscription:
        return parse_subscription(await self._request("GET", f"/subscriptions/{subscription_id}"))

    def verify_checkout(self, *, payment_id: str, subscription_id: str, signature: str) -> bool:
        # Razorpay signs "payment_id|subscription_id" with the key secret.
        return signature_matches(
            self._key_secret, f"{payment_id}|{subscription_id}".encode(), signature
        )

    def verify_webhook(self, raw_body: bytes, signature: str) -> bool:
        return signature_matches(self._webhook_secret, raw_body, signature)
