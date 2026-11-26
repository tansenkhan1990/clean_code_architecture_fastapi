"""Checkout route with the Idempotency-Key contract."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Response

from app.infrastructure.http.controllers import checkout as controller
from app.infrastructure.http.dependencies.providers import (
    CheckoutDep,
    MetricsDep,
    PrincipalDep,
)
from app.infrastructure.http.exception_handlers.mapping import ERROR_RESPONSES
from app.infrastructure.http.routers.common import RouteBody, respond
from app.infrastructure.http.schemas.models import (
    CheckoutRequest,
    CheckoutResponse,
)

router = APIRouter(tags=["checkout"], responses=ERROR_RESPONSES)


@router.post(
    "/checkout",
    response_model=CheckoutResponse,
    status_code=201,
    responses={
        200: {
            "model": CheckoutResponse,
            "description": "Idempotent replay of a completed checkout",
        },
        202: {
            "model": CheckoutResponse,
            "description": "Payment outcome requires confirmation",
        },
    },
    summary="Check out the cart exactly once per Idempotency-Key",
)
async def checkout(
    body: CheckoutRequest,
    principal: PrincipalDep,
    use_case: CheckoutDep,
    metrics: MetricsDep,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> RouteBody:
    return respond(
        await controller.checkout(principal, body, idempotency_key, use_case, metrics),
        response,
    )
