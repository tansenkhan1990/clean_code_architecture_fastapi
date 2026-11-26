"""Thin HTTP translation for authentication use cases."""

from __future__ import annotations

from app.application.auth.login import Login
from app.application.auth.register_customer import RegisterCustomer
from app.application.auth.session import (
    LoginInput,
    Principal,
    RegisterCustomerInput,
)
from app.application.customer.get_customer import GetCustomer
from app.domain.shared.result import Err
from app.infrastructure.http.controllers.common import HttpOutcome
from app.infrastructure.http.exception_handlers.mapping import (
    ApplicationException,
)
from app.infrastructure.http.presenters.presenters import (
    auth_response,
    customer_response,
)
from app.infrastructure.http.schemas.models import (
    LoginRequest,
    RegisterRequest,
)


async def register(use_case: RegisterCustomer, body: RegisterRequest) -> HttpOutcome:
    result = await use_case.execute(
        RegisterCustomerInput(email=body.email, name=body.name, password=body.password)
    )

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(201, auth_response(result.value))


async def login(use_case: Login, body: LoginRequest) -> HttpOutcome:
    result = await use_case.execute(
        LoginInput(email=body.email, password=body.password)
    )

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, auth_response(result.value))


async def me(principal: Principal, use_case: GetCustomer) -> HttpOutcome:
    result = await use_case.execute(principal, principal.customer_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, customer_response(result.value))
