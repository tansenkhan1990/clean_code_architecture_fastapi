"""Customer routes."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.infrastructure.http.controllers import customer as controller
from app.infrastructure.http.dependencies.providers import (
    GetCustomerDep,
    PrincipalDep,
)
from app.infrastructure.http.exception_handlers.mapping import ERROR_RESPONSES
from app.infrastructure.http.routers.common import RouteBody, respond
from app.infrastructure.http.schemas.models import CustomerResponse

router = APIRouter(prefix="/customers", tags=["customers"], responses=ERROR_RESPONSES)


@router.get(
    "/{customer_id}",
    response_model=CustomerResponse,
    summary="Read a customer",
)
async def get_customer(
    customer_id: str,
    principal: PrincipalDep,
    use_case: GetCustomerDep,
    response: Response,
) -> RouteBody:
    return respond(
        await controller.get_customer(principal, customer_id, use_case),
        response,
    )
