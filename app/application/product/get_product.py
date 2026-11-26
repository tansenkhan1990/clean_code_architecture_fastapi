"""Read a product through a cache that may never be authoritative."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

from app.application.ports.cache import Cache
from app.application.ports.unit_of_work import UnitOfWork
from app.application.product.cache import (
    PRODUCT_CACHE_TTL_SECONDS,
    product_cache_key,
    serialize_product,
)
from app.domain.product.product import Product, product_from_dict
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GetProduct:
    uow_factory: UnitOfWorkFactory
    cache: Cache

    async def execute(self, product_id: str) -> Result[Product, Error]:
        key = product_cache_key(product_id)

        try:
            cached = await self.cache.get(key)
        except Exception:
            logger.warning("cache_read_failed", exc_info=True)
            cached = None

        if cached is not None:
            try:
                parsed = product_from_dict(json.loads(cached))
            except (TypeError, ValueError):
                parsed = None

            if parsed is not None and parsed.ok:
                return parsed

        async with self.uow_factory() as uow:
            product = await uow.products.find_by_id(product_id)

        if product is None:
            return err(Error(type="product_not_found", message="Product not found"))

        try:
            await self.cache.set(
                key, serialize_product(product), PRODUCT_CACHE_TTL_SECONDS
            )
        except Exception:
            logger.warning("cache_write_failed", exc_info=True)

        return ok(product)
