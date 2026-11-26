"""Payment domain events."""

from __future__ import annotations

from app.domain.payment.payment import Payment
from app.domain.shared.events import DomainEvent


def payment_succeeded(payment: Payment, occurred_at: str) -> DomainEvent:
    return DomainEvent(
        name="payment.succeeded",
        occurred_at=occurred_at,
        payload={
            "paymentId": payment.id,
            "orderId": payment.order_id,
            "providerReference": payment.provider_reference,
        },
    )


def payment_failed(payment: Payment, occurred_at: str) -> DomainEvent:
    return DomainEvent(
        name="payment.failed",
        occurred_at=occurred_at,
        payload={
            "paymentId": payment.id,
            "orderId": payment.order_id,
            "reason": payment.failure_reason,
        },
    )
