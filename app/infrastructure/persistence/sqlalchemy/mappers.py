"""Explicit mapping keeps SQLAlchemy out of the domain and API layers."""

from __future__ import annotations

from datetime import datetime

from app.domain.auth.account import Account
from app.domain.cart.cart import Cart
from app.domain.cart.cart_item import CartItem
from app.domain.customer.customer import Customer
from app.domain.inventory.inventory_item import InventoryItem
from app.domain.order.order import Order
from app.domain.order.order_item import OrderItem
from app.domain.payment.payment import Payment
from app.domain.product.money import Money
from app.domain.product.product import Product
from app.domain.shared.instant import format_instant, parse_instant
from app.infrastructure.persistence.sqlalchemy.models import (
    AccountModel,
    CartItemModel,
    CartModel,
    CustomerModel,
    InventoryItemModel,
    OrderItemModel,
    OrderModel,
    PaymentModel,
    ProductModel,
)


def _dt(value: str) -> datetime:
    return parse_instant(value)


def _iso(value: datetime) -> str:
    return format_instant(value)


def customer_from_row(row: CustomerModel) -> Customer:
    return Customer(
        id=row.id,
        email=row.email,
        name=row.name,
        created_at=_iso(row.created_at),
    )


def account_from_row(row: AccountModel) -> Account:
    return Account(
        customer_id=row.customer_id,
        password_hash=row.password_hash,
        role=row.role,
        created_at=_iso(row.created_at),
        updated_at=_iso(row.updated_at),
    )


def product_from_row(row: ProductModel) -> Product:
    return Product(
        id=row.id,
        name=row.name,
        price=Money(row.amount_in_minor_units, row.currency),
        created_at=_iso(row.created_at),
    )


def inventory_from_row(row: InventoryItemModel) -> InventoryItem:
    return InventoryItem(
        id=row.id,
        product_id=row.product_id,
        available=row.available,
        reserved=row.reserved,
        updated_at=_iso(row.updated_at),
    )


def cart_item_from_row(row: CartItemModel) -> CartItem:
    return CartItem(
        product_id=row.product_id,
        quantity=row.quantity,
        unit_price=Money(row.amount_in_minor_units, row.currency),
    )


def cart_from_row(row: CartModel, items: list[CartItemModel]) -> Cart:
    return Cart(
        id=row.id,
        customer_id=row.customer_id,
        items=tuple(cart_item_from_row(item) for item in items),
        created_at=_iso(row.created_at),
        updated_at=_iso(row.updated_at),
    )


def order_item_from_row(row: OrderItemModel) -> OrderItem:
    return OrderItem(
        product_id=row.product_id,
        quantity=row.quantity,
        unit_price=Money(row.unit_amount_in_minor_units, row.currency),
        line_total=Money(row.line_amount_in_minor_units, row.currency),
    )


def order_from_row(row: OrderModel, items: list[OrderItemModel]) -> Order:
    return Order(
        id=row.id,
        customer_id=row.customer_id,
        items=tuple(order_item_from_row(item) for item in items),
        total=Money(row.amount_in_minor_units, row.currency),
        status=row.status,
        created_at=_iso(row.created_at),
        updated_at=_iso(row.updated_at),
        paid_at=_iso(row.paid_at) if row.paid_at else None,
        cancelled_at=_iso(row.cancelled_at) if row.cancelled_at else None,
    )


def payment_from_row(row: PaymentModel) -> Payment:
    return Payment(
        id=row.id,
        order_id=row.order_id,
        amount=Money(row.amount_in_minor_units, row.currency),
        status=row.status,
        provider_reference=row.provider_reference,
        failure_reason=row.failure_reason,
        created_at=_iso(row.created_at),
        updated_at=_iso(row.updated_at),
    )
