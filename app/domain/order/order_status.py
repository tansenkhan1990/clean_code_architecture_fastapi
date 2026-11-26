"""Closed set of order states."""

from __future__ import annotations

from typing import Final

OrderStatus = str

PENDING_PAYMENT: Final[str] = "pending_payment"
PAID: Final[str] = "paid"
CANCELLED: Final[str] = "cancelled"

ORDER_STATUSES: Final[tuple[str, ...]] = (
    PENDING_PAYMENT,
    PAID,
    CANCELLED,
)


def is_pending_payment(status: str) -> bool:
    return status == PENDING_PAYMENT
