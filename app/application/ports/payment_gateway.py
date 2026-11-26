from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class PaymentRequest:
    amount_in_minor_units: int
    currency: str
    reference: str
    description: str


@dataclass(frozen=True, slots=True)
class PaymentOutcome:
    """Provider outcome; declined payments are expected, not exceptions."""

    declined: bool
    provider_reference: str
    decline_reason: str | None = None
    failure_reason: str | None = None


@runtime_checkable
class PaymentGateway(Protocol):
    async def charge(self, request: PaymentRequest) -> PaymentOutcome: ...
