"""Inventory transitions shared by the payment workflows."""

from __future__ import annotations

from app.application.ports.unit_of_work import UnitOfWork
from app.domain.inventory.inventory_item import (
    commit_reservation,
    release_stock,
)
from app.domain.order.order import Order
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok


async def commit_reserved_stock(
    uow: UnitOfWork, order: Order, now: str
) -> Result[None, Error]:
    for item in order.items:
        inventory = await uow.inventory.find_by_product_id(item.product_id)

        if inventory is None:
            return err(_missing(item.product_id))

        committed = commit_reservation(inventory, item.quantity, now)

        if not committed.ok:
            return err(committed.error)

        await uow.inventory.save(committed.value)

    return ok(None)


async def release_reserved_stock(
    uow: UnitOfWork, order: Order, now: str
) -> Result[None, Error]:
    for item in order.items:
        inventory = await uow.inventory.find_by_product_id(item.product_id)

        if inventory is None:
            return err(_missing(item.product_id))

        released = release_stock(inventory, item.quantity, now)

        if not released.ok:
            return err(released.error)

        await uow.inventory.save(released.value)

    return ok(None)


def _missing(product_id: str) -> Error:
    return Error(
        type="product_not_found",
        message="Inventory record is missing",
        details={"productId": product_id},
    )
