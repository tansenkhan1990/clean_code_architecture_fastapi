"""Compensation helper: a failed payment returns the priced cart."""

from __future__ import annotations

from app.application.ports.id_generator import IdGenerator
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.cart.cart import add_item, create_cart
from app.domain.order.order import Order
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok


async def restore_cart_from_order(
    uow: UnitOfWork,
    *,
    customer_id: str,
    order: Order,
    now: str,
    ids: IdGenerator,
) -> Result[None, Error]:
    """Only restore into an empty/missing cart; never overwrite a live one."""
    cart = await uow.carts.find_by_customer_id(customer_id)

    if cart is not None and cart.items:
        return ok(None)

    if cart is None:
        cart = create_cart(
            id=f"cart_{ids.next_id()}", customer_id=customer_id, created_at=now
        )

    for item in order.items:
        added = add_item(
            cart,
            product_id=item.product_id,
            quantity=item.quantity,
            unit_price=item.unit_price,
            added_at=now,
        )

        if not added.ok:
            return err(added.error)

        cart = added.value

    await uow.carts.save(cart)
    return ok(None)
