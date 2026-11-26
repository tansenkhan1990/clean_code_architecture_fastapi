from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.order.order import Order


@runtime_checkable
class OrderRepository(Protocol):
    """Lookups must lock rows in a locking unit of work."""

    async def find_by_id(self, order_id: str) -> Order | None: ...

    async def save(self, order: Order) -> None: ...
