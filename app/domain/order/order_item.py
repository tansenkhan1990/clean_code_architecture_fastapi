"""Order line: price snapshot with a derived line total."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.domain.cart.cart_item import CartItem
from app.domain.product.money import (
    Money,
    is_integer,
    money_from_dict,
    money_to_dict,
    multiply_money,
)
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok


@dataclass(frozen=True, slots=True)
class OrderItem:
    product_id: str
    quantity: int
    unit_price: Money
    line_total: Money


def create_order_item(
    *, product_id: str, quantity: Any, unit_price: Money
) -> Result[OrderItem, Error]:
    if not is_integer(quantity) or quantity < 1:
        return err(
            Error(
                type="invalid_order_item",
                message="Order item quantity must be a positive integer",
            )
        )

    total = multiply_money(unit_price, quantity)

    if not total.ok:
        return err(Error(type="invalid_order_item", message=total.error.message))

    return ok(
        OrderItem(
            product_id=product_id,
            quantity=quantity,
            unit_price=unit_price,
            line_total=total.value,
        )
    )


def order_item_from_cart_item(item: CartItem) -> Result[OrderItem, Error]:
    return create_order_item(
        product_id=item.product_id,
        quantity=item.quantity,
        unit_price=item.unit_price,
    )


def order_item_to_dict(item: OrderItem) -> dict[str, Any]:
    return {
        "productId": item.product_id,
        "quantity": item.quantity,
        "unitPrice": money_to_dict(item.unit_price),
        "lineTotal": money_to_dict(item.line_total),
    }


def order_item_from_dict(data: Any) -> Result[OrderItem, Error]:
    if not isinstance(data, dict):
        return err(
            Error(
                type="invalid_order_item",
                message="Order item must be an object",
            )
        )

    price = money_from_dict(data.get("unitPrice"))

    if not price.ok:
        return err(Error(type="invalid_order_item", message=price.error.message))

    return create_order_item(
        product_id=str(data.get("productId", "")),
        quantity=data.get("quantity"),
        unit_price=price.value,
    )
