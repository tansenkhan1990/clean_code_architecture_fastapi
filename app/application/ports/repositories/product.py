from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.product.product import Product


@runtime_checkable
class ProductRepository(Protocol):
    async def find_by_id(self, product_id: str) -> Product | None: ...

    async def list_page(self, limit: int, offset: int) -> list[Product]: ...

    async def save(self, product: Product) -> None: ...
