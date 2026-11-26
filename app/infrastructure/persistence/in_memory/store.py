"""Process-local store used when DATABASE_URL is absent (tests, demos).

It reproduces the transactional contract: a unit of work takes an exclusive
lock and snapshots the state, so a rollback really does undo writes.
"""

from __future__ import annotations

import asyncio
import copy
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class StoredOutbox:
    id: str
    name: str
    payload: dict[str, Any]
    occurred_at: str
    attempts: int
    next_attempt_at: str
    published_at: str | None = None
    dead_lettered_at: str | None = None


@dataclass
class InMemoryStore:
    customers: dict[str, Any] = field(default_factory=dict)
    accounts: dict[str, Any] = field(default_factory=dict)
    products: dict[str, Any] = field(default_factory=dict)
    inventory: dict[str, Any] = field(default_factory=dict)
    carts: dict[str, Any] = field(default_factory=dict)
    orders: dict[str, Any] = field(default_factory=dict)
    payments: dict[str, Any] = field(default_factory=dict)
    outbox: dict[str, StoredOutbox] = field(default_factory=dict)
    inbox: set[str] = field(default_factory=set)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def snapshot(self) -> dict[str, Any]:
        return {
            "customers": dict(self.customers),
            "accounts": dict(self.accounts),
            "products": dict(self.products),
            "inventory": dict(self.inventory),
            "carts": dict(self.carts),
            "orders": dict(self.orders),
            "payments": dict(self.payments),
            "outbox": copy.deepcopy(self.outbox),
            "inbox": set(self.inbox),
        }

    def restore(self, snapshot: dict[str, Any]) -> None:
        self.customers = snapshot["customers"]
        self.accounts = snapshot["accounts"]
        self.products = snapshot["products"]
        self.inventory = snapshot["inventory"]
        self.carts = snapshot["carts"]
        self.orders = snapshot["orders"]
        self.payments = snapshot["payments"]
        self.outbox = snapshot["outbox"]
        self.inbox = snapshot["inbox"]
