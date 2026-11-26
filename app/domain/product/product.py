"""Product aggregate: catalogue entry with an immutable price."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.domain.product.money import Money, money_from_dict, money_to_dict
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

ProductId = str
MAX_NAME_LENGTH = 160


@dataclass(frozen=True, slots=True)
class Product:
    id: ProductId
    name: str
    price: Money
    created_at: str


def create_product(
    *, id: ProductId, name: Any, price: Money, created_at: str
) -> Result[Product, Error]:
    if not isinstance(name, str):
        return err(
            Error(type="invalid_product_name", message="Product name is required")
        )

    trimmed = name.strip()

    if len(trimmed) < 1 or len(trimmed) > MAX_NAME_LENGTH:
        return err(
            Error(
                type="invalid_product_name",
                message=f"Product name must be 1-{MAX_NAME_LENGTH} characters",
            )
        )

    if price.amount_in_minor_units <= 0:
        return err(
            Error(
                type="invalid_amount",
                message="Product price must be greater than zero",
            )
        )

    return ok(Product(id=id, name=trimmed, price=price, created_at=created_at))


def product_to_dict(product: Product) -> dict[str, Any]:
    return {
        "id": product.id,
        "name": product.name,
        "price": money_to_dict(product.price),
        "createdAt": product.created_at,
    }


def product_from_dict(data: Any) -> Result[Product, Error]:
    if not isinstance(data, dict):
        return err(
            Error(
                type="invalid_product_name",
                message="Product must be an object",
            )
        )

    price = money_from_dict(data.get("price"))

    if not price.ok:
        return err(price.error)

    return create_product(
        id=str(data.get("id", "")),
        name=data.get("name"),
        price=price.value,
        created_at=str(data.get("createdAt", "")),
    )
