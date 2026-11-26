"""Catalogue HTTP translation."""

from __future__ import annotations

from app.application.auth.session import Principal
from app.application.product.create_product import (
    CreateProduct,
    CreateProductInput,
)
from app.application.product.get_product import GetProduct
from app.application.product.list_products import (
    ListProducts,
    ListProductsInput,
)
from app.domain.shared.result import Err
from app.infrastructure.http.controllers.common import HttpOutcome
from app.infrastructure.http.exception_handlers.mapping import (
    ApplicationException,
)
from app.infrastructure.http.presenters.presenters import (
    product_list_response,
    product_response,
)
from app.infrastructure.http.schemas.models import CreateProductRequest


async def create_product(
    principal: Principal,
    body: CreateProductRequest,
    use_case: CreateProduct,
) -> HttpOutcome:
    result = await use_case.execute(
        principal,
        CreateProductInput(
            name=body.name,
            amount_in_minor_units=body.amount_in_minor_units,
            currency=body.currency,
            initial_quantity=body.initial_quantity,
        ),
    )

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(201, product_response(result.value))


async def get_product(product_id: str, use_case: GetProduct) -> HttpOutcome:
    result = await use_case.execute(product_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, product_response(result.value))


async def list_products(limit: int, offset: int, use_case: ListProducts) -> HttpOutcome:
    result = await use_case.execute(ListProductsInput(limit=limit, offset=offset))

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(
        200,
        product_list_response(
            result.value.items, result.value.limit, result.value.offset
        ),
    )
