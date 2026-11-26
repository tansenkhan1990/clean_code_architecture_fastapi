"""Create a catalogue entry and its inventory row in one transaction."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.policies import can_manage_catalogue
from app.application.auth.session import Principal
from app.application.ports.clock import Clock
from app.application.ports.id_generator import IdGenerator
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.inventory.inventory_item import create_inventory_item
from app.domain.product.money import create_money
from app.domain.product.product import Product, create_product
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class CreateProductInput:
    name: str
    amount_in_minor_units: int
    currency: str
    initial_quantity: int


@dataclass(frozen=True, slots=True)
class CreateProduct:
    uow_factory: UnitOfWorkFactory
    clock: Clock
    ids: IdGenerator

    async def execute(
        self, principal: Principal, data: CreateProductInput
    ) -> Result[Product, Error]:
        if not can_manage_catalogue(principal):
            return err(
                Error(
                    type="forbidden",
                    message="Only administrators can create products",
                )
            )

        money = create_money(data.amount_in_minor_units, data.currency)

        if not money.ok:
            return err(money.error)

        now = self.clock.now_iso()
        product_id = f"prd_{self.ids.next_id()}"
        product = create_product(
            id=product_id, name=data.name, price=money.value, created_at=now
        )

        if not product.ok:
            return err(product.error)

        inventory = create_inventory_item(
            id=f"inv_{self.ids.next_id()}",
            product_id=product_id,
            quantity=data.initial_quantity,
            updated_at=now,
        )

        if not inventory.ok:
            return err(inventory.error)

        async with self.uow_factory() as uow:
            await uow.products.save(product.value)
            await uow.inventory.save(inventory.value)
            await uow.commit()

        return ok(product.value)
