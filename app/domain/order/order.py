"""Order aggregate: derived total and the two allowed transitions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from app.domain.order.order_item import (
    OrderItem,
    order_item_from_dict,
    order_item_to_dict,
)
from app.domain.order.order_status import CANCELLED, PAID, PENDING_PAYMENT
from app.domain.product.money import (
    Money,
    add_money,
    money_from_dict,
    money_to_dict,
)
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

OrderId = str


@dataclass(frozen=True, slots=True)
class Order:
    id: OrderId
    customer_id: str
    items: tuple[OrderItem, ...]
    total: Money
    status: str
    created_at: str
    updated_at: str
    paid_at: str | None = None
    cancelled_at: str | None = None


def _sum_items(items: tuple[OrderItem, ...]) -> Result[Money, Error]:
    if not items:
        return err(
            Error(
                type="empty_order",
                message="An order must contain at least one item",
            )
        )

    total = Money(0, items[0].unit_price.currency)

    for item in items:
        summed = add_money(total, item.line_total)

        if not summed.ok:
            return err(Error(type="invalid_order_item", message=summed.error.message))

        total = summed.value

    return ok(total)


def create_order(
    *,
    id: OrderId,
    customer_id: str,
    items: tuple[OrderItem, ...],
    created_at: str,
) -> Result[Order, Error]:
    total = _sum_items(items)

    if not total.ok:
        return total

    return ok(
        Order(
            id=id,
            customer_id=customer_id,
            items=items,
            total=total.value,
            status=PENDING_PAYMENT,
            created_at=created_at,
            updated_at=created_at,
        )
    )


def pay_order(order: Order, paid_at: str) -> Result[Order, Error]:
    if order.status == PAID:
        return err(
            Error(
                type="order_already_paid",
                message="Order has already been paid",
            )
        )

    if order.status == CANCELLED:
        return err(
            Error(
                type="order_cancelled",
                message="A cancelled order cannot be paid",
            )
        )

    return ok(replace(order, status=PAID, paid_at=paid_at, updated_at=paid_at))


def cancel_order(order: Order, cancelled_at: str) -> Result[Order, Error]:
    if order.status == PAID:
        return err(
            Error(
                type="order_already_paid",
                message="A paid order cannot be cancelled",
            )
        )

    if order.status == CANCELLED:
        return err(
            Error(
                type="order_cancelled",
                message="Order has already been cancelled",
            )
        )

    return ok(
        replace(
            order,
            status=CANCELLED,
            cancelled_at=cancelled_at,
            updated_at=cancelled_at,
        )
    )


def order_to_dict(order: Order) -> dict[str, Any]:
    return {
        "id": order.id,
        "customerId": order.customer_id,
        "items": [order_item_to_dict(item) for item in order.items],
        "total": money_to_dict(order.total),
        "status": order.status,
        "createdAt": order.created_at,
        "updatedAt": order.updated_at,
        "paidAt": order.paid_at,
        "cancelledAt": order.cancelled_at,
    }


def order_from_dict(data: Any) -> Result[Order, Error]:
    if not isinstance(data, dict):
        return err(Error(type="invalid_order", message="Order must be an object"))

    raw_items = data.get("items")

    if not isinstance(raw_items, list):
        return err(Error(type="invalid_order", message="Order items must be a list"))

    items: list[OrderItem] = []

    for raw in raw_items:
        parsed = order_item_from_dict(raw)

        if not parsed.ok:
            return err(Error(type="invalid_order", message=parsed.error.message))

        items.append(parsed.value)

    total = money_from_dict(data.get("total"))

    if not total.ok:
        return err(Error(type="invalid_order", message=total.error.message))

    status = data.get("status")

    if status not in (PENDING_PAYMENT, PAID, CANCELLED):
        return err(Error(type="invalid_order", message="Unknown order status"))

    created_at = str(data.get("createdAt", ""))
    paid_at = data.get("paidAt")
    cancelled_at = data.get("cancelledAt")

    return ok(
        Order(
            id=str(data.get("id", "")),
            customer_id=str(data.get("customerId", "")),
            items=tuple(items),
            total=total.value,
            status=status,
            created_at=created_at,
            updated_at=str(data.get("updatedAt", created_at)),
            paid_at=paid_at if isinstance(paid_at, str) else None,
            cancelled_at=(cancelled_at if isinstance(cancelled_at, str) else None),
        )
    )
