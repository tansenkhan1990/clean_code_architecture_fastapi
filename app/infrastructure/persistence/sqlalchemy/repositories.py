"""Repository adapters. All SQL stays in this module."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.outbox import OutboxRecord
from app.domain.auth.account import Account
from app.domain.cart.cart import Cart
from app.domain.customer.customer import Customer
from app.domain.inventory.inventory_item import InventoryItem
from app.domain.order.order import Order
from app.domain.payment.payment import Payment
from app.domain.product.product import Product
from app.domain.shared.instant import format_instant, parse_instant
from app.infrastructure.persistence.sqlalchemy.errors import translate_db_error
from app.infrastructure.persistence.sqlalchemy.mappers import (
    account_from_row,
    cart_from_row,
    customer_from_row,
    inventory_from_row,
    order_from_row,
    payment_from_row,
    product_from_row,
)
from app.infrastructure.persistence.sqlalchemy.models import (
    AccountModel,
    CartItemModel,
    CartModel,
    CustomerModel,
    InventoryItemModel,
    OrderItemModel,
    OrderModel,
    OutboxMessageModel,
    PaymentModel,
    ProductModel,
)


class _BaseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _execute(self, statement: Any, rows: Any = None) -> Any:
        try:
            if rows is None:
                return await self._session.execute(statement)

            return await self._session.execute(statement, rows)
        except SQLAlchemyError as exc:
            translated = translate_db_error(exc)

            if translated is not None:
                raise translated from exc

            raise


class SqlAlchemyCustomerRepository(_BaseRepository):
    async def find_by_id(self, customer_id: str) -> Customer | None:
        row = await self._session.get(CustomerModel, customer_id)
        return customer_from_row(row) if row is not None else None

    async def find_by_email(self, email: str) -> Customer | None:
        result = await self._execute(
            select(CustomerModel).where(CustomerModel.email == email)
        )
        row = result.scalar_one_or_none()
        return customer_from_row(row) if row is not None else None

    async def save(self, customer: Customer) -> None:
        statement = pg_insert(CustomerModel).values(
            id=customer.id,
            email=customer.email,
            name=customer.name,
            created_at=parse_instant(customer.created_at),
        )
        await self._execute(
            statement.on_conflict_do_update(
                index_elements=[CustomerModel.id],
                set_={"email": customer.email, "name": customer.name},
            )
        )


class SqlAlchemyAccountRepository(_BaseRepository):
    async def find_by_customer_id(self, customer_id: str) -> Account | None:
        row = await self._session.get(AccountModel, customer_id)
        return account_from_row(row) if row is not None else None

    async def save(self, account: Account) -> None:
        statement = pg_insert(AccountModel).values(
            customer_id=account.customer_id,
            password_hash=account.password_hash,
            role=account.role,
            created_at=parse_instant(account.created_at),
            updated_at=parse_instant(account.updated_at),
        )
        await self._execute(
            statement.on_conflict_do_update(
                index_elements=[AccountModel.customer_id],
                set_={
                    "password_hash": account.password_hash,
                    "role": account.role,
                    "updated_at": parse_instant(account.updated_at),
                },
            )
        )


class SqlAlchemyProductRepository(_BaseRepository):
    async def find_by_id(self, product_id: str) -> Product | None:
        row = await self._session.get(ProductModel, product_id)
        return product_from_row(row) if row is not None else None

    async def list_page(self, limit: int, offset: int) -> list[Product]:
        result = await self._execute(
            select(ProductModel)
            .order_by(ProductModel.created_at, ProductModel.id)
            .limit(limit)
            .offset(offset)
        )
        return [product_from_row(row) for row in result.scalars().all()]

    async def save(self, product: Product) -> None:
        statement = pg_insert(ProductModel).values(
            id=product.id,
            name=product.name,
            amount_in_minor_units=product.price.amount_in_minor_units,
            currency=product.price.currency,
            created_at=parse_instant(product.created_at),
        )
        await self._execute(
            statement.on_conflict_do_update(
                index_elements=[ProductModel.id],
                set_={
                    "name": product.name,
                    "amount_in_minor_units": product.price.amount_in_minor_units,
                    "currency": product.price.currency,
                },
            )
        )


class SqlAlchemyInventoryRepository(_BaseRepository):
    async def find_by_product_id(self, product_id: str) -> InventoryItem | None:
        result = await self._execute(
            select(InventoryItemModel)
            .where(InventoryItemModel.product_id == product_id)
            .with_for_update()
        )
        row = result.scalar_one_or_none()
        return inventory_from_row(row) if row is not None else None

    async def find_by_product_ids(self, product_ids: list[str]) -> list[InventoryItem]:
        result = await self._execute(
            select(InventoryItemModel)
            .where(InventoryItemModel.product_id.in_(product_ids))
            .order_by(InventoryItemModel.product_id)
            .with_for_update()
        )
        return [inventory_from_row(row) for row in result.scalars().all()]

    async def save(self, item: InventoryItem) -> None:
        statement = pg_insert(InventoryItemModel).values(
            id=item.id,
            product_id=item.product_id,
            available=item.available,
            reserved=item.reserved,
            updated_at=parse_instant(item.updated_at),
        )
        await self._execute(
            statement.on_conflict_do_update(
                index_elements=[InventoryItemModel.id],
                set_={
                    "available": item.available,
                    "reserved": item.reserved,
                    "updated_at": parse_instant(item.updated_at),
                },
            )
        )


class SqlAlchemyCartRepository(_BaseRepository):
    async def find_by_customer_id(self, customer_id: str) -> Cart | None:
        result = await self._execute(
            select(CartModel)
            .where(CartModel.customer_id == customer_id)
            .with_for_update()
        )
        row = result.scalar_one_or_none()

        if row is None:
            return None

        items = await self._execute(
            select(CartItemModel)
            .where(CartItemModel.cart_id == row.id)
            .order_by(CartItemModel.product_id)
        )
        return cart_from_row(row, list(items.scalars().all()))

    async def save(self, cart: Cart) -> None:
        statement = pg_insert(CartModel).values(
            id=cart.id,
            customer_id=cart.customer_id,
            created_at=parse_instant(cart.created_at),
            updated_at=parse_instant(cart.updated_at),
        )
        await self._execute(
            statement.on_conflict_do_update(
                index_elements=[CartModel.id],
                set_={"updated_at": parse_instant(cart.updated_at)},
            )
        )
        await self._execute(
            delete(CartItemModel).where(CartItemModel.cart_id == cart.id)
        )

        if cart.items:
            await self._execute(
                insert(CartItemModel),
                [
                    {
                        "cart_id": cart.id,
                        "product_id": item.product_id,
                        "quantity": item.quantity,
                        "amount_in_minor_units": item.unit_price.amount_in_minor_units,
                        "currency": item.unit_price.currency,
                    }
                    for item in cart.items
                ],
            )


class SqlAlchemyOrderRepository(_BaseRepository):
    async def find_by_id(self, order_id: str) -> Order | None:
        result = await self._execute(
            select(OrderModel).where(OrderModel.id == order_id).with_for_update()
        )
        row = result.scalar_one_or_none()

        if row is None:
            return None

        items = await self._execute(
            select(OrderItemModel)
            .where(OrderItemModel.order_id == row.id)
            .order_by(OrderItemModel.product_id)
        )
        return order_from_row(row, list(items.scalars().all()))

    async def save(self, order: Order) -> None:
        statement = pg_insert(OrderModel).values(
            id=order.id,
            customer_id=order.customer_id,
            amount_in_minor_units=order.total.amount_in_minor_units,
            currency=order.total.currency,
            status=order.status,
            created_at=parse_instant(order.created_at),
            updated_at=parse_instant(order.updated_at),
            paid_at=parse_instant(order.paid_at) if order.paid_at else None,
            cancelled_at=(
                parse_instant(order.cancelled_at) if order.cancelled_at else None
            ),
        )
        await self._execute(
            statement.on_conflict_do_update(
                index_elements=[OrderModel.id],
                set_={
                    "status": order.status,
                    "updated_at": parse_instant(order.updated_at),
                    "paid_at": (
                        parse_instant(order.paid_at) if order.paid_at else None
                    ),
                    "cancelled_at": (
                        parse_instant(order.cancelled_at)
                        if order.cancelled_at
                        else None
                    ),
                },
            )
        )
        await self._execute(
            delete(OrderItemModel).where(OrderItemModel.order_id == order.id)
        )

        if order.items:
            await self._execute(
                insert(OrderItemModel),
                [
                    {
                        "order_id": order.id,
                        "product_id": item.product_id,
                        "quantity": item.quantity,
                        "unit_amount_in_minor_units": (
                            item.unit_price.amount_in_minor_units
                        ),
                        "line_amount_in_minor_units": (
                            item.line_total.amount_in_minor_units
                        ),
                        "currency": item.unit_price.currency,
                    }
                    for item in order.items
                ],
            )


class SqlAlchemyPaymentRepository(_BaseRepository):
    async def find_by_id(self, payment_id: str) -> Payment | None:
        result = await self._execute(
            select(PaymentModel).where(PaymentModel.id == payment_id).with_for_update()
        )
        row = result.scalar_one_or_none()
        return payment_from_row(row) if row is not None else None

    async def find_by_order_id(self, order_id: str) -> Payment | None:
        result = await self._execute(
            select(PaymentModel)
            .where(PaymentModel.order_id == order_id)
            .with_for_update()
        )
        row = result.scalar_one_or_none()
        return payment_from_row(row) if row is not None else None

    async def save(self, payment: Payment) -> None:
        statement = pg_insert(PaymentModel).values(
            id=payment.id,
            order_id=payment.order_id,
            amount_in_minor_units=payment.amount.amount_in_minor_units,
            currency=payment.amount.currency,
            status=payment.status,
            provider_reference=payment.provider_reference,
            failure_reason=payment.failure_reason,
            created_at=parse_instant(payment.created_at),
            updated_at=parse_instant(payment.updated_at),
        )
        await self._execute(
            statement.on_conflict_do_update(
                index_elements=[PaymentModel.id],
                set_={
                    "status": payment.status,
                    "provider_reference": payment.provider_reference,
                    "failure_reason": payment.failure_reason,
                    "updated_at": parse_instant(payment.updated_at),
                },
            )
        )


class SqlAlchemyOutboxRepository(_BaseRepository):
    async def add(
        self,
        *,
        id: str,
        name: str,
        payload: Mapping[str, Any],
        occurred_at: str,
        next_attempt_at: str,
    ) -> None:
        await self._execute(
            pg_insert(OutboxMessageModel)
            .values(
                id=id,
                name=name,
                payload=dict(payload),
                occurred_at=parse_instant(occurred_at),
                next_attempt_at=parse_instant(next_attempt_at),
            )
            .on_conflict_do_nothing(index_elements=[OutboxMessageModel.id])
        )

    async def add_serialized(
        self,
        *,
        id: str,
        name: str,
        payload_json: str,
        occurred_at: str,
        next_attempt_at: str,
    ) -> None:
        await self.add(
            id=id,
            name=name,
            payload=json.loads(payload_json),
            occurred_at=occurred_at,
            next_attempt_at=next_attempt_at,
        )

    async def list_due(self, now: str, limit: int) -> list[OutboxRecord]:
        result = await self._execute(
            select(OutboxMessageModel)
            .where(
                OutboxMessageModel.published_at.is_(None),
                OutboxMessageModel.dead_lettered_at.is_(None),
                OutboxMessageModel.next_attempt_at <= parse_instant(now),
            )
            .order_by(OutboxMessageModel.occurred_at, OutboxMessageModel.id)
            .limit(limit)
        )
        return [
            OutboxRecord(
                id=row.id,
                name=row.name,
                payload=row.payload,
                occurred_at=format_instant(row.occurred_at),
                attempts=row.attempts,
                next_attempt_at=format_instant(row.next_attempt_at),
                published_at=(
                    format_instant(row.published_at) if row.published_at else None
                ),
                dead_lettered_at=(
                    format_instant(row.dead_lettered_at)
                    if row.dead_lettered_at
                    else None
                ),
            )
            for row in result.scalars().all()
        ]

    async def mark_published(self, id: str, published_at: str) -> None:
        await self._execute(
            update(OutboxMessageModel)
            .where(OutboxMessageModel.id == id)
            .values(published_at=parse_instant(published_at))
        )

    async def mark_failed(self, id: str, attempts: int, next_attempt_at: str) -> None:
        await self._execute(
            update(OutboxMessageModel)
            .where(OutboxMessageModel.id == id)
            .values(
                attempts=attempts,
                next_attempt_at=parse_instant(next_attempt_at),
            )
        )

    async def mark_dead_lettered(self, id: str, dead_lettered_at: str) -> None:
        await self._execute(
            update(OutboxMessageModel)
            .where(OutboxMessageModel.id == id)
            .values(dead_lettered_at=parse_instant(dead_lettered_at))
        )

    async def count_unpublished(self, now: str) -> int:
        result = await self._execute(
            select(func.count())
            .select_from(OutboxMessageModel)
            .where(
                OutboxMessageModel.published_at.is_(None),
                OutboxMessageModel.dead_lettered_at.is_(None),
            )
        )
        return int(result.scalar_one())
