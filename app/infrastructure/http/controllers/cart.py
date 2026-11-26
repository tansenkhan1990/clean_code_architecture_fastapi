"""Cart HTTP translation."""

from __future__ import annotations

from app.application.auth.session import Principal
from app.application.cart.add_cart_item import AddCartItem, AddCartItemInput
from app.application.cart.get_cart import GetCart
from app.application.cart.remove_cart_item import RemoveCartItem
from app.domain.shared.result import Err
from app.infrastructure.http.controllers.common import HttpOutcome
from app.infrastructure.http.exception_handlers.mapping import (
    ApplicationException,
)
from app.infrastructure.http.presenters.presenters import cart_response
from app.infrastructure.http.schemas.models import AddCartItemRequest


async def get_cart(
    principal: Principal, customer_id: str, use_case: GetCart
) -> HttpOutcome:
    result = await use_case.execute(principal, customer_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, cart_response(result.value))


async def add_cart_item(
    principal: Principal,
    customer_id: str,
    body: AddCartItemRequest,
    use_case: AddCartItem,
) -> HttpOutcome:
    result = await use_case.execute(
        principal,
        customer_id,
        AddCartItemInput(product_id=body.product_id, quantity=body.quantity),
    )

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, cart_response(result.value))


async def remove_cart_item(
    principal: Principal,
    customer_id: str,
    product_id: str,
    use_case: RemoveCartItem,
) -> HttpOutcome:
    result = await use_case.execute(principal, customer_id, product_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, cart_response(result.value))
