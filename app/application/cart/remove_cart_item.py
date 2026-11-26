"""Remove a product from the caller's cart."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.policies import can_act_for_customer
from app.application.auth.session import Principal
from app.application.ports.clock import Clock
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.cart.cart import Cart, remove_item
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class RemoveCartItem:
    uow_factory: UnitOfWorkFactory
    clock: Clock

    async def execute(
        self, principal: Principal, customer_id: str, product_id: str
    ) -> Result[Cart, Error]:
        if not can_act_for_customer(principal, customer_id):
            return err(forbidden())

        async with self.uow_factory() as uow:
            cart = await uow.carts.find_by_customer_id(customer_id)

            if cart is None:
                return err(Error(type="cart_not_found", message="Cart not found"))

            updated = remove_item(cart, product_id, self.clock.now_iso())

            if not updated.ok:
                return err(updated.error)

            await uow.carts.save(updated.value)
            await uow.commit()

        return ok(updated.value)
