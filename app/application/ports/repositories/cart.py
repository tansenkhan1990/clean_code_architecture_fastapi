from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.cart.cart import Cart


@runtime_checkable
class CartRepository(Protocol):
    async def find_by_customer_id(self, customer_id: str) -> Cart | None: ...

    async def save(self, cart: Cart) -> None: ...
