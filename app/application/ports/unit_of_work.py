from __future__ import annotations

from typing import Protocol, Self, runtime_checkable

from app.application.ports.inbox_store import InboxStore
from app.application.ports.outbox import OutboxRepository
from app.application.ports.repositories.account import AccountRepository
from app.application.ports.repositories.cart import CartRepository
from app.application.ports.repositories.customer import CustomerRepository
from app.application.ports.repositories.inventory import InventoryRepository
from app.application.ports.repositories.order import OrderRepository
from app.application.ports.repositories.payment import PaymentRepository
from app.application.ports.repositories.product import ProductRepository


@runtime_checkable
class UnitOfWork(Protocol):
    """One business transaction; repository attributes are the aggregate boundary.

    Writes are committed explicitly. Leaving the context without a commit
    discards uncommitted work, so a use case cannot commit by accident.
    """

    @property
    def customers(self) -> CustomerRepository: ...

    @property
    def accounts(self) -> AccountRepository: ...

    @property
    def products(self) -> ProductRepository: ...

    @property
    def inventory(self) -> InventoryRepository: ...

    @property
    def carts(self) -> CartRepository: ...

    @property
    def orders(self) -> OrderRepository: ...

    @property
    def payments(self) -> PaymentRepository: ...

    @property
    def outbox(self) -> OutboxRepository: ...

    @property
    def inbox(self) -> InboxStore: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: object,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
