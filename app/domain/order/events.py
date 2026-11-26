"""Order domain events."""

from __future__ import annotations

from app.domain.order.order import Order
from app.domain.shared.events import DomainEvent


def order_created(order: Order, occurred_at: str) -> DomainEvent:
    return DomainEvent(
        name="order.created",
        occurred_at=occurred_at,
        payload={
            "orderId": order.id,
            "customerId": order.customer_id,
            "totalInMinorUnits": order.total.amount_in_minor_units,
            "currency": order.total.currency,
        },
    )


def order_paid(order: Order, provider_reference: str, occurred_at: str) -> DomainEvent:
    return DomainEvent(
        name="order.paid",
        occurred_at=occurred_at,
        payload={
            "orderId": order.id,
            "customerId": order.customer_id,
            "providerReference": provider_reference,
        },
    )


def order_cancelled(order: Order, occurred_at: str) -> DomainEvent:
    return DomainEvent(
        name="order.cancelled",
        occurred_at=occurred_at,
        payload={"orderId": order.id, "customerId": order.customer_id},
    )
