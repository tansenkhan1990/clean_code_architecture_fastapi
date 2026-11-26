"""Read one order, enforcing ownership."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.policies import can_act_for_customer
from app.application.auth.session import Principal
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.order.order import Order
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class GetOrder:
    uow_factory: UnitOfWorkFactory

    async def execute(
        self, principal: Principal, order_id: str
    ) -> Result[Order, Error]:
        async with self.uow_factory() as uow:
            order = await uow.orders.find_by_id(order_id)

        if order is None:
            return err(Error(type="order_not_found", message="Order not found"))

        if not can_act_for_customer(principal, order.customer_id):
            return err(forbidden())

        return ok(order)
