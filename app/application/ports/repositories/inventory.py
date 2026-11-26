from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.inventory.inventory_item import InventoryItem


@runtime_checkable
class InventoryRepository(Protocol):
    """Lookups must lock rows in a locking unit of work."""

    async def find_by_product_id(self, product_id: str) -> InventoryItem | None: ...

    async def find_by_product_ids(
        self, product_ids: list[str]
    ) -> list[InventoryItem]: ...

    async def save(self, item: InventoryItem) -> None: ...
