"""Add a product to the caller's cart, creating the cart on first use."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.policies import can_act_for_customer
from app.application.auth.session import Principal
from app.application.errors import ConflictError, SerializationFailureError
from app.application.ports.clock import Clock
from app.application.ports.id_generator import IdGenerator
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.cart.cart import Cart, add_item, create_cart
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]
MAX_RETRIES = 3


@dataclass(frozen=True, slots=True)
class AddCartItemInput:
    product_id: str
    quantity: int


@dataclass(frozen=True, slots=True)
class AddCartItem:
    uow_factory: UnitOfWorkFactory
    clock: Clock
    ids: IdGenerator
    max_retries: int = MAX_RETRIES

    async def execute(
        self, principal: Principal, customer_id: str, data: AddCartItemInput
    ) -> Result[Cart, Error]:
        if not can_act_for_customer(principal, customer_id):
            return err(forbidden())

        now = self.clock.now_iso()

        for _ in range(self.max_retries):
            try:
                return await self._attempt(customer_id, data, now)
            except (SerializationFailureError, ConflictError):
                continue

        return err(
            Error(
                type="cart_conflict",
                message="The cart was updated concurrently; retry",
            )
        )

    async def _attempt(
        self, customer_id: str, data: AddCartItemInput, now: str
    ) -> Result[Cart, Error]:
        async with self.uow_factory() as uow:
            product = await uow.products.find_by_id(data.product_id)

            if product is None:
                return err(Error(type="product_not_found", message="Product not found"))

            cart = await uow.carts.find_by_customer_id(customer_id)

            if cart is None:
                cart = create_cart(
                    id=f"cart_{self.ids.next_id()}",
                    customer_id=customer_id,
                    created_at=now,
                )

            updated = add_item(
                cart,
                product_id=product.id,
                quantity=data.quantity,
                unit_price=product.price,
                added_at=now,
            )

            if not updated.ok:
                return err(updated.error)

            await uow.carts.save(updated.value)
            await uow.commit()

        return ok(updated.value)
