"""Cart routes scoped to a customer."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.infrastructure.http.controllers import cart as controller
from app.infrastructure.http.dependencies.providers import (
    AddCartItemDep,
    GetCartDep,
    PrincipalDep,
    RemoveCartItemDep,
)
from app.infrastructure.http.exception_handlers.mapping import ERROR_RESPONSES
from app.infrastructure.http.routers.common import RouteBody, respond
from app.infrastructure.http.schemas.models import (
    AddCartItemRequest,
    CartResponse,
)

router = APIRouter(
    prefix="/customers/{customer_id}/cart",
    tags=["cart"],
    responses=ERROR_RESPONSES,
)


@router.get("", response_model=CartResponse, summary="Read a cart")
async def get_cart(
    customer_id: str,
    principal: PrincipalDep,
    use_case: GetCartDep,
    response: Response,
) -> RouteBody:
    return respond(
        await controller.get_cart(principal, customer_id, use_case), response
    )


@router.post(
    "/items",
    response_model=CartResponse,
    summary="Add or increase a cart line",
)
async def add_item(
    customer_id: str,
    body: AddCartItemRequest,
    principal: PrincipalDep,
    use_case: AddCartItemDep,
    response: Response,
) -> RouteBody:
    return respond(
        await controller.add_cart_item(principal, customer_id, body, use_case),
        response,
    )


@router.delete(
    "/items/{product_id}",
    response_model=CartResponse,
    summary="Remove a cart line",
)
async def remove_item(
    customer_id: str,
    product_id: str,
    principal: PrincipalDep,
    use_case: RemoveCartItemDep,
    response: Response,
) -> RouteBody:
    return respond(
        await controller.remove_cart_item(principal, customer_id, product_id, use_case),
        response,
    )
