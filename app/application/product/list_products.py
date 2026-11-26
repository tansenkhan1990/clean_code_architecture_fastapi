"""Paginated catalogue reads."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.ports.unit_of_work import UnitOfWork
from app.domain.product.product import Product
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]
MAX_PAGE_SIZE = 100


@dataclass(frozen=True, slots=True)
class ListProductsInput:
    limit: int = 20
    offset: int = 0


@dataclass(frozen=True, slots=True)
class ProductPage:
    items: tuple[Product, ...]
    limit: int
    offset: int


@dataclass(frozen=True, slots=True)
class ListProducts:
    uow_factory: UnitOfWorkFactory

    async def execute(self, data: ListProductsInput) -> Result[ProductPage, Error]:
        if data.limit < 1 or data.limit > MAX_PAGE_SIZE:
            return err(
                Error(
                    type="invalid_pagination",
                    message=f"limit must be 1-{MAX_PAGE_SIZE}",
                )
            )

        if data.offset < 0:
            return err(
                Error(
                    type="invalid_pagination",
                    message="offset must be zero or greater",
                )
            )

        async with self.uow_factory() as uow:
            items = await uow.products.list_page(data.limit, data.offset)

        return ok(ProductPage(items=tuple(items), limit=data.limit, offset=data.offset))
