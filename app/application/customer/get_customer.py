"""Read one customer, enforcing ownership."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.policies import can_act_for_customer
from app.application.auth.session import Principal
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.customer.customer import Customer
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class GetCustomer:
    uow_factory: UnitOfWorkFactory

    async def execute(
        self, principal: Principal, customer_id: str
    ) -> Result[Customer, Error]:
        if not can_act_for_customer(principal, customer_id):
            return err(forbidden())

        async with self.uow_factory() as uow:
            customer = await uow.customers.find_by_id(customer_id)

        if customer is None:
            return err(
                Error(
                    type="customer_not_found",
                    message="Customer not found",
                )
            )

        return ok(customer)
