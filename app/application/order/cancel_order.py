"""Cancel a pending order and release its reserved stock."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.application.auth.policies import can_act_for_customer
from app.application.auth.session import Principal
from app.application.outbox.stage_event import stage_event
from app.application.ports.clock import Clock
from app.application.ports.id_generator import IdGenerator
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.inventory.inventory_item import release_stock
from app.domain.order.events import order_cancelled
from app.domain.order.order import Order, cancel_order
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class CancelOrder:
    uow_factory: UnitOfWorkFactory
    clock: Clock
    ids: IdGenerator

    async def execute(
        self, principal: Principal, order_id: str
    ) -> Result[Order, Error]:
        now = self.clock.now_iso()

        async with self.uow_factory() as uow:
            order = await uow.orders.find_by_id(order_id)

            if order is None:
                return err(Error(type="order_not_found", message="Order not found"))

            if not can_act_for_customer(principal, order.customer_id):
                return err(forbidden())

            cancelled = cancel_order(order, now)

            if not cancelled.ok:
                return err(cancelled.error)

            released = await self._release(uow, order, now)

            if not released.ok:
                return err(released.error)

            await uow.orders.save(cancelled.value)
            await stage_event(
                uow.outbox,
                order_cancelled(cancelled.value, now),
                message_id=self.ids.next_id(),
                now=now,
            )
            await uow.commit()

        return ok(cancelled.value)

    @staticmethod
    async def _release(uow: UnitOfWork, order: Order, now: str) -> Result[None, Error]:
        for item in order.items:
            inventory = await uow.inventory.find_by_product_id(item.product_id)

            if inventory is None:
                return err(
                    Error(
                        type="product_not_found",
                        message="Inventory record is missing",
                        details={"productId": item.product_id},
                    )
                )

            released: Result[Any, Error] = release_stock(inventory, item.quantity, now)

            if not released.ok:
                return err(released.error)

            await uow.inventory.save(released.value)

        return ok(None)
