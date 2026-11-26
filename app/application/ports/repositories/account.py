from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.auth.account import Account


@runtime_checkable
class AccountRepository(Protocol):
    async def find_by_customer_id(self, customer_id: str) -> Account | None: ...

    async def save(self, account: Account) -> None: ...
