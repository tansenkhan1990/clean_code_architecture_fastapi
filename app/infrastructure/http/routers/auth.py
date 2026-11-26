"""Authentication routes."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.infrastructure.http.controllers import auth as controller
from app.infrastructure.http.dependencies.providers import (
    GetCustomerDep,
    LoginDep,
    PrincipalDep,
    RegisterCustomerDep,
)
from app.infrastructure.http.exception_handlers.mapping import ERROR_RESPONSES
from app.infrastructure.http.routers.common import RouteBody, respond
from app.infrastructure.http.schemas.models import (
    AuthResponse,
    CustomerResponse,
    LoginRequest,
    RegisterRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"], responses=ERROR_RESPONSES)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=201,
    summary="Register a customer",
)
async def register(
    body: RegisterRequest,
    use_case: RegisterCustomerDep,
    response: Response,
) -> RouteBody:
    return respond(await controller.register(use_case, body), response)


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=200,
    summary="Exchange credentials for an access token",
)
async def login(
    body: LoginRequest, use_case: LoginDep, response: Response
) -> RouteBody:
    return respond(await controller.login(use_case, body), response)


@router.get(
    "/me",
    response_model=CustomerResponse,
    status_code=200,
    summary="Current authenticated customer",
)
async def me(
    principal: PrincipalDep, use_case: GetCustomerDep, response: Response
) -> RouteBody:
    return respond(await controller.me(principal, use_case), response)
