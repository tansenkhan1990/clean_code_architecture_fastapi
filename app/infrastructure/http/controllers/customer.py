"""Customer read endpoint."""

from __future__ import annotations

from app.application.auth.session import Principal
from app.application.customer.get_customer import GetCustomer
from app.domain.shared.result import Err
from app.infrastructure.http.controllers.common import HttpOutcome
from app.infrastructure.http.exception_handlers.mapping import (
    ApplicationException,
)
from app.infrastructure.http.presenters.presenters import customer_response


async def get_customer(
    principal: Principal, customer_id: str, use_case: GetCustomer
) -> HttpOutcome:
    result = await use_case.execute(principal, customer_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, customer_response(result.value))
