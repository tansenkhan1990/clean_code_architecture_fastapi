"""Inventory: free units versus units held for open orders."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from app.domain.product.money import is_integer
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

InventoryId = str


@dataclass(frozen=True, slots=True)
class InventoryItem:
    id: InventoryId
    product_id: str
    available: int
    reserved: int
    updated_at: str


def _valid_quantity(quantity: Any, minimum: int) -> bool:
    return is_integer(quantity) and quantity >= minimum


def create_inventory_item(
    *, id: InventoryId, product_id: str, quantity: Any, updated_at: str
) -> Result[InventoryItem, Error]:
    if not _valid_quantity(quantity, 0):
        return err(
            Error(
                type="invalid_quantity",
                message="Initial quantity must be a non-negative integer",
            )
        )

    return ok(
        InventoryItem(
            id=id,
            product_id=product_id,
            available=quantity,
            reserved=0,
            updated_at=updated_at,
        )
    )


def check_availability(item: InventoryItem, quantity: Any) -> Result[bool, Error]:
    """Pure read: could these units be promised?"""
    if not _valid_quantity(quantity, 1):
        return err(
            Error(
                type="invalid_quantity",
                message="Requested quantity must be a positive integer",
            )
        )

    if item.available < quantity:
        return err(
            Error(
                type="insufficient_stock",
                message=(
                    f"Only {item.available} unit(s) of product "
                    f"{item.product_id} are available"
                ),
            )
        )

    return ok(True)


def reserve_stock(
    item: InventoryItem, quantity: Any, reserved_at: str
) -> Result[InventoryItem, Error]:
    availability = check_availability(item, quantity)

    if not availability.ok:
        return err(
            Error(
                type=availability.error.type,
                message=availability.error.message.replace(
                    "Requested quantity", "Reserved quantity"
                ),
            )
        )

    return ok(
        replace(
            item,
            available=item.available - quantity,
            reserved=item.reserved + quantity,
            updated_at=reserved_at,
        )
    )


def release_stock(
    item: InventoryItem, quantity: Any, released_at: str
) -> Result[InventoryItem, Error]:
    if not _valid_quantity(quantity, 1):
        return err(
            Error(
                type="invalid_quantity",
                message="Released quantity must be a positive integer",
            )
        )

    if item.reserved < quantity:
        return err(
            Error(
                type="invalid_quantity",
                message="Cannot release more units than are reserved",
            )
        )

    return ok(
        replace(
            item,
            available=item.available + quantity,
            reserved=item.reserved - quantity,
            updated_at=released_at,
        )
    )


def commit_reservation(
    item: InventoryItem, quantity: Any, committed_at: str
) -> Result[InventoryItem, Error]:
    if not _valid_quantity(quantity, 1):
        return err(
            Error(
                type="invalid_quantity",
                message="Committed quantity must be a positive integer",
            )
        )

    if item.reserved < quantity:
        return err(
            Error(
                type="invalid_quantity",
                message="Cannot commit more units than are reserved",
            )
        )

    return ok(
        replace(
            item,
            reserved=item.reserved - quantity,
            updated_at=committed_at,
        )
    )


def restock(
    item: InventoryItem, quantity: Any, restocked_at: str
) -> Result[InventoryItem, Error]:
    if not _valid_quantity(quantity, 1):
        return err(
            Error(
                type="invalid_quantity",
                message="Restocked quantity must be a positive integer",
            )
        )

    return ok(
        replace(
            item,
            available=item.available + quantity,
            updated_at=restocked_at,
        )
    )
