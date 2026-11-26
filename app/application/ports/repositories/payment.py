from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.payment.payment import Payment


@runtime_checkable
class PaymentRepository(Protocol):
    async def find_by_id(self, payment_id: str) -> Payment | None: ...

    async def find_by_order_id(self, order_id: str) -> Payment | None: ...

    async def save(self, payment: Payment) -> None: ...
