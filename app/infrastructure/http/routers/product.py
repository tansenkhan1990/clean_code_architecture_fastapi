"""Catalogue routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.infrastructure.http.controllers import product as controller
from app.infrastructure.http.dependencies.providers import (
    AdminDep,
    CreateProductDep,
    GetProductDep,
    ListProductsDep,
)
from app.infrastructure.http.exception_handlers.mapping import ERROR_RESPONSES
from app.infrastructure.http.routers.common import RouteBody, respond
from app.infrastructure.http.schemas.models import (
    CreateProductRequest,
    ProductListResponse,
    ProductResponse,
)

router = APIRouter(prefix="/products", tags=["products"], responses=ERROR_RESPONSES)


@router.get(
    "",
    response_model=ProductListResponse,
    summary="List products",
)
async def list_products(
    use_case: ListProductsDep,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RouteBody:
    return respond(await controller.list_products(limit, offset, use_case), response)


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
    summary="Read a product",
)
async def get_product(
    product_id: str, use_case: GetProductDep, response: Response
) -> RouteBody:
    return respond(await controller.get_product(product_id, use_case), response)


@router.post(
    "",
    response_model=ProductResponse,
    status_code=201,
    summary="Create a product (admin)",
)
async def create_product(
    body: CreateProductRequest,
    principal: AdminDep,
    use_case: CreateProductDep,
    response: Response,
) -> RouteBody:
    return respond(await controller.create_product(principal, body, use_case), response)
