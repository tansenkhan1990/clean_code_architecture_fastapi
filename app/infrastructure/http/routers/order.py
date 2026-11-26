"""Order routes."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.infrastructure.http.controllers import order as controller
from app.infrastructure.http.dependencies.providers import (
    CancelOrderDep,
    CreateOrderDep,
    GetOrderDep,
    MetricsDep,
    PrincipalDep,
    ProcessPaymentDep,
)
from app.infrastructure.http.exception_handlers.mapping import ERROR_RESPONSES
from app.infrastructure.http.routers.common import RouteBody, respond
from app.infrastructure.http.schemas.models import (
    CreateOrderRequest,
    OrderResponse,
    PaymentResponse,
)

router = APIRouter(prefix="/orders", tags=["orders"], responses=ERROR_RESPONSES)


@router.post(
    "",
    response_model=OrderResponse,
    status_code=201,
    summary="Create an order from the cart",
)
async def create_order(
    body: CreateOrderRequest,
    principal: PrincipalDep,
    use_case: CreateOrderDep,
    response: Response,
) -> RouteBody:
    return respond(await controller.create_order(principal, body, use_case), response)


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    summary="Read an order",
)
async def get_order(
    order_id: str,
    principal: PrincipalDep,
    use_case: GetOrderDep,
    response: Response,
) -> RouteBody:
    return respond(await controller.get_order(principal, order_id, use_case), response)


@router.post(
    "/{order_id}/cancel",
    response_model=OrderResponse,
    summary="Cancel a pending order and release stock",
)
async def cancel_order(
    order_id: str,
    principal: PrincipalDep,
    use_case: CancelOrderDep,
    response: Response,
) -> RouteBody:
    return respond(
        await controller.cancel_order(principal, order_id, use_case), response
    )


@router.post(
    "/{order_id}/pay",
    response_model=PaymentResponse,
    summary="Pay a pending order",
)
async def pay_order(
    order_id: str,
    principal: PrincipalDep,
    use_case: ProcessPaymentDep,
    metrics: MetricsDep,
    response: Response,
) -> RouteBody:
    return respond(
        await controller.pay_order(principal, order_id, use_case, metrics),
        response,
    )
