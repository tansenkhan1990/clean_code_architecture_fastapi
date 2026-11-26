"""Unit of work over the in-memory store: exclusive, snapshot, explicit commit."""

from __future__ import annotations

import asyncio
from typing import Any

from app.infrastructure.inbox.in_memory import InMemoryInboxStore
from app.infrastructure.persistence.in_memory.outbox import (
    InMemoryOutboxRepository,
)
from app.infrastructure.persistence.in_memory.repositories import (
    InMemoryAccountRepository,
    InMemoryCartRepository,
    InMemoryCustomerRepository,
    InMemoryInventoryRepository,
    InMemoryOrderRepository,
    InMemoryPaymentRepository,
    InMemoryProductRepository,
)
from app.infrastructure.persistence.in_memory.store import InMemoryStore


class InMemoryUnitOfWork:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store
        self._snapshot: dict[str, dict[str, Any]] | None = None
        self._committed = False
        self.customers = InMemoryCustomerRepository(store)
        self.accounts = InMemoryAccountRepository(store)
        self.products = InMemoryProductRepository(store)
        self.inventory = InMemoryInventoryRepository(store)
        self.carts = InMemoryCartRepository(store)
        self.orders = InMemoryOrderRepository(store)
        self.payments = InMemoryPaymentRepository(store)
        self.outbox = InMemoryOutboxRepository(store)
        self.inbox = InMemoryInboxStore(store)

    async def __aenter__(self) -> InMemoryUnitOfWork:
        await self._store.lock.acquire()
        self._snapshot = self._store.snapshot()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: object,
    ) -> None:
        try:
            if not self._committed and self._snapshot is not None:
                self._store.restore(self._snapshot)
        finally:
            self._snapshot = None
            self._committed = False
            self._store.lock.release()

        await asyncio.sleep(0)

    async def commit(self) -> None:
        await asyncio.sleep(0)
        self._committed = True

    async def rollback(self) -> None:
        if self._snapshot is not None:
            self._store.restore(self._snapshot)

        self._committed = False
