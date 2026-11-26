"""A priced line inside a cart; prices are snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.domain.product.money import (
    Money,
    is_integer,
    money_from_dict,
    money_to_dict,
    multiply_money,
)
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok, unwrap

MAX_ITEM_QUANTITY = 99


@dataclass(frozen=True, slots=True)
class CartItem:
    product_id: str
    quantity: int
    unit_price: Money


def create_cart_item(
    *, product_id: str, quantity: Any, unit_price: Money
) -> Result[CartItem, Error]:
    if not is_integer(quantity) or quantity < 1 or quantity > MAX_ITEM_QUANTITY:
        return err(
            Error(
                type="invalid_cart_quantity",
                message=f"A cart line must be 1-{MAX_ITEM_QUANTITY} units",
            )
        )

    return ok(CartItem(product_id=product_id, quantity=quantity, unit_price=unit_price))


def cart_item_total(item: CartItem) -> Money:
    return unwrap(multiply_money(item.unit_price, item.quantity))


def cart_item_to_dict(item: CartItem) -> dict[str, Any]:
    return {
        "productId": item.product_id,
        "quantity": item.quantity,
        "unitPrice": money_to_dict(item.unit_price),
    }


def cart_item_from_dict(data: Any) -> Result[CartItem, Error]:
    if not isinstance(data, dict):
        return err(
            Error(
                type="invalid_cart_quantity",
                message="Cart item must be an object",
            )
        )

    price = money_from_dict(data.get("unitPrice"))

    if not price.ok:
        return err(price.error)

    return create_cart_item(
        product_id=str(data.get("productId", "")),
        quantity=data.get("quantity"),
        unit_price=price.value,
    )
