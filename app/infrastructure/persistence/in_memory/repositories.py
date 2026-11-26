"""Dict-backed repositories; the unit of work owns the lock."""

from __future__ import annotations

import asyncio

from app.domain.auth.account import Account
from app.domain.cart.cart import Cart
from app.domain.customer.customer import Customer
from app.domain.inventory.inventory_item import InventoryItem
from app.domain.order.order import Order
from app.domain.payment.payment import Payment
from app.domain.product.product import Product
from app.infrastructure.persistence.in_memory.store import InMemoryStore


class InMemoryCustomerRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def find_by_id(self, customer_id: str) -> Customer | None:
        await asyncio.sleep(0)
        return self._store.customers.get(customer_id)

    async def find_by_email(self, email: str) -> Customer | None:
        await asyncio.sleep(0)
        return next(
            (
                customer
                for customer in self._store.customers.values()
                if customer.email == email
            ),
            None,
        )

    async def save(self, customer: Customer) -> None:
        await asyncio.sleep(0)
        self._store.customers[customer.id] = customer


class InMemoryAccountRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def find_by_customer_id(self, customer_id: str) -> Account | None:
        await asyncio.sleep(0)
        return self._store.accounts.get(customer_id)

    async def save(self, account: Account) -> None:
        await asyncio.sleep(0)
        self._store.accounts[account.customer_id] = account


class InMemoryProductRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def find_by_id(self, product_id: str) -> Product | None:
        await asyncio.sleep(0)
        return self._store.products.get(product_id)

    async def list_page(self, limit: int, offset: int) -> list[Product]:
        await asyncio.sleep(0)
        products = sorted(
            self._store.products.values(), key=lambda product: product.created_at
        )
        return products[offset : offset + limit]

    async def save(self, product: Product) -> None:
        await asyncio.sleep(0)
        self._store.products[product.id] = product


class InMemoryInventoryRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def find_by_product_id(self, product_id: str) -> InventoryItem | None:
        await asyncio.sleep(0)
        return next(
            (
                item
                for item in self._store.inventory.values()
                if item.product_id == product_id
            ),
            None,
        )

    async def find_by_product_ids(self, product_ids: list[str]) -> list[InventoryItem]:
        await asyncio.sleep(0)
        wanted = set(product_ids)
        return [
            item for item in self._store.inventory.values() if item.product_id in wanted
        ]

    async def save(self, item: InventoryItem) -> None:
        await asyncio.sleep(0)
        self._store.inventory[item.id] = item


class InMemoryCartRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def find_by_customer_id(self, customer_id: str) -> Cart | None:
        await asyncio.sleep(0)
        return self._store.carts.get(customer_id)

    async def save(self, cart: Cart) -> None:
        await asyncio.sleep(0)
        self._store.carts[cart.customer_id] = cart


class InMemoryOrderRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def find_by_id(self, order_id: str) -> Order | None:
        await asyncio.sleep(0)
        return self._store.orders.get(order_id)

    async def save(self, order: Order) -> None:
        await asyncio.sleep(0)
        self._store.orders[order.id] = order


class InMemoryPaymentRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def find_by_id(self, payment_id: str) -> Payment | None:
        await asyncio.sleep(0)
        return self._store.payments.get(payment_id)

    async def find_by_order_id(self, order_id: str) -> Payment | None:
        await asyncio.sleep(0)
        return next(
            (
                payment
                for payment in self._store.payments.values()
                if payment.order_id == order_id
            ),
            None,
        )

    async def save(self, payment: Payment) -> None:
        await asyncio.sleep(0)
        self._store.payments[payment.id] = payment
