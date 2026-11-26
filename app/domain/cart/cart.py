"""One open cart per customer, holding priced lines."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from app.domain.cart.cart_item import (
    MAX_ITEM_QUANTITY,
    CartItem,
    cart_item_from_dict,
    cart_item_to_dict,
    cart_item_total,
    create_cart_item,
)
from app.domain.product.money import Money
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

CartId = str


@dataclass(frozen=True, slots=True)
class Cart:
    id: CartId
    customer_id: str
    items: tuple[CartItem, ...]
    created_at: str
    updated_at: str


def create_cart(*, id: CartId, customer_id: str, created_at: str) -> Cart:
    return Cart(
        id=id,
        customer_id=customer_id,
        items=(),
        created_at=created_at,
        updated_at=created_at,
    )


def add_item(
    cart: Cart,
    *,
    product_id: str,
    quantity: Any,
    unit_price: Money,
    added_at: str,
) -> Result[Cart, Error]:
    candidate = create_cart_item(
        product_id=product_id, quantity=quantity, unit_price=unit_price
    )

    if not candidate.ok:
        return candidate

    cart_currency = cart.items[0].unit_price.currency if cart.items else None

    if cart_currency is not None and cart_currency != unit_price.currency:
        return err(
            Error(
                type="cart_currency_mismatch",
                message=f"This cart is priced in {cart_currency}",
            )
        )

    existing = next(
        (item for item in cart.items if item.product_id == product_id), None
    )

    if existing is None:
        return ok(
            replace(
                cart,
                items=(*cart.items, candidate.value),
                updated_at=added_at,
            )
        )

    merged_quantity = existing.quantity + candidate.value.quantity

    if merged_quantity > MAX_ITEM_QUANTITY:
        return err(
            Error(
                type="invalid_cart_quantity",
                message=f"A cart line cannot exceed {MAX_ITEM_QUANTITY} units",
            )
        )

    items = tuple(
        replace(item, quantity=merged_quantity, unit_price=unit_price)
        if item.product_id == product_id
        else item
        for item in cart.items
    )

    return ok(replace(cart, items=items, updated_at=added_at))


def remove_item(cart: Cart, product_id: str, removed_at: str) -> Result[Cart, Error]:
    if not any(item.product_id == product_id for item in cart.items):
        return err(
            Error(
                type="item_not_in_cart",
                message=f"Product {product_id} is not in this cart",
            )
        )

    items = tuple(item for item in cart.items if item.product_id != product_id)
    return ok(replace(cart, items=items, updated_at=removed_at))


def clear_cart(cart: Cart, cleared_at: str) -> Cart:
    return replace(cart, items=(), updated_at=cleared_at)


def cart_total(cart: Cart) -> Money | None:
    if not cart.items:
        return None

    total = sum(cart_item_total(item).amount_in_minor_units for item in cart.items)
    return Money(total, cart.items[0].unit_price.currency)


def cart_item_count(cart: Cart) -> int:
    return sum(item.quantity for item in cart.items)


def cart_to_dict(cart: Cart) -> dict[str, Any]:
    return {
        "id": cart.id,
        "customerId": cart.customer_id,
        "items": [cart_item_to_dict(item) for item in cart.items],
        "createdAt": cart.created_at,
        "updatedAt": cart.updated_at,
    }


def cart_from_dict(data: Any) -> Result[Cart, Error]:
    if not isinstance(data, dict):
        return err(
            Error(type="invalid_cart_quantity", message="Cart must be an object")
        )

    raw_items = data.get("items")

    if not isinstance(raw_items, list):
        return err(
            Error(
                type="invalid_cart_quantity",
                message="Cart items must be a list",
            )
        )

    items: list[CartItem] = []

    for raw in raw_items:
        parsed = cart_item_from_dict(raw)

        if not parsed.ok:
            return err(parsed.error)

        items.append(parsed.value)

    return ok(
        Cart(
            id=str(data.get("id", "")),
            customer_id=str(data.get("customerId", "")),
            items=tuple(items),
            created_at=str(data.get("createdAt", "")),
            updated_at=str(data.get("updatedAt", "")),
        )
    )
