"""Turn the cart into an order, reserving stock in one transaction."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.policies import can_act_for_customer
from app.application.auth.session import Principal
from app.application.errors import ConflictError, SerializationFailureError
from app.application.outbox.stage_event import stage_event
from app.application.ports.clock import Clock
from app.application.ports.id_generator import IdGenerator
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.cart.cart import cart_total, clear_cart
from app.domain.inventory.inventory_item import reserve_stock
from app.domain.order.events import order_created
from app.domain.order.order import Order, create_order
from app.domain.order.order_item import order_item_from_cart_item
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class CreateOrder:
    uow_factory: UnitOfWorkFactory
    clock: Clock
    ids: IdGenerator

    async def execute(
        self, principal: Principal, customer_id: str
    ) -> Result[Order, Error]:
        if not can_act_for_customer(principal, customer_id):
            return err(forbidden())

        now = self.clock.now_iso()

        try:
            async with self.uow_factory() as uow:
                cart = await uow.carts.find_by_customer_id(customer_id)

                if cart is None or not cart.items:
                    return err(Error(type="cart_empty", message="Cart is empty"))

                items = []

                for line in sorted(cart.items, key=lambda item: item.product_id):
                    inventory = await uow.inventory.find_by_product_id(line.product_id)

                    if inventory is None:
                        return err(
                            Error(
                                type="product_not_found",
                                message="Product inventory not found",
                                details={"productId": line.product_id},
                            )
                        )

                    reserved = reserve_stock(inventory, line.quantity, now)

                    if not reserved.ok:
                        return err(
                            Error(
                                type=reserved.error.type,
                                message=reserved.error.message,
                                details={"productId": line.product_id},
                            )
                        )

                    parsed = order_item_from_cart_item(line)

                    if not parsed.ok:
                        return err(parsed.error)

                    await uow.inventory.save(reserved.value)
                    items.append(parsed.value)

                order = create_order(
                    id=f"ord_{self.ids.next_id()}",
                    customer_id=customer_id,
                    items=tuple(items),
                    created_at=now,
                )

                if not order.ok:
                    return err(order.error)

                await uow.orders.save(order.value)

                if cart_total(cart) == order.value.total:
                    await uow.carts.save(clear_cart(cart, now))

                await stage_event(
                    uow.outbox,
                    order_created(order.value, now),
                    message_id=self.ids.next_id(),
                    now=now,
                )
                await uow.commit()
        except (SerializationFailureError, ConflictError):
            return err(
                Error(
                    type="order_conflict",
                    message="Please retry the order",
                )
            )

        return ok(order.value)
