"""Customer domain events."""

from __future__ import annotations

from app.domain.customer.customer import Customer
from app.domain.shared.events import DomainEvent


def customer_registered(customer: Customer, occurred_at: str) -> DomainEvent:
    return DomainEvent(
        name="customer.registered",
        occurred_at=occurred_at,
        payload={"customerId": customer.id, "email": customer.email},
    )
