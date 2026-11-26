from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.customer.customer import Customer


@runtime_checkable
class CustomerRepository(Protocol):
    async def find_by_id(self, customer_id: str) -> Customer | None: ...

    async def find_by_email(self, email: str) -> Customer | None: ...

    async def save(self, customer: Customer) -> None: ...
