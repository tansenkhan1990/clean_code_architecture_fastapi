"""Deterministic payment provider for local runs and tests.

A real gateway would be an adapter around Stripe/Adyen behind the same port.
"""

from __future__ import annotations

from dataclasses import dataclass


class PaymentProviderError(RuntimeError):
    """Unexpected provider failure: transport, timeout, 5xx."""


@dataclass
class InMemoryPaymentGateway:
    decline_reference_prefix: str = "decline_"
    provider_prefix: str = "inmem"

    async def charge(self, request: object):
        from app.application.ports.payment_gateway import (
            PaymentOutcome,
            PaymentRequest,
        )

        assert isinstance(request, PaymentRequest)
        reference = request.reference

        if reference.startswith(self.decline_reference_prefix):
            return PaymentOutcome(
                declined=True,
                provider_reference=f"{self.provider_prefix}_declined",
                decline_reason="card_declined",
            )

        if "fail-provider" in request.description:
            raise PaymentProviderError("provider unavailable")

        return PaymentOutcome(
            declined=False,
            provider_reference=f"{self.provider_prefix}_{reference}",
        )
