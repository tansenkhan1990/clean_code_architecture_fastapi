"""Order HTTP translation."""

from __future__ import annotations

from app.application.auth.session import Principal
from app.application.order.cancel_order import CancelOrder
from app.application.order.create_order import CreateOrder
from app.application.order.get_order import GetOrder
from app.application.payment.process_payment import ProcessPayment
from app.domain.shared.result import Err
from app.infrastructure.http.controllers.common import HttpOutcome
from app.infrastructure.http.exception_handlers.mapping import (
    ApplicationException,
)
from app.infrastructure.http.presenters.presenters import (
    order_response,
    payment_response,
)
from app.infrastructure.http.schemas.models import CreateOrderRequest
from app.infrastructure.observability.metrics import Metrics


async def create_order(
    principal: Principal,
    body: CreateOrderRequest,
    use_case: CreateOrder,
) -> HttpOutcome:
    result = await use_case.execute(principal, body.customer_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(201, order_response(result.value))


async def get_order(
    principal: Principal, order_id: str, use_case: GetOrder
) -> HttpOutcome:
    result = await use_case.execute(principal, order_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, order_response(result.value))


async def cancel_order(
    principal: Principal, order_id: str, use_case: CancelOrder
) -> HttpOutcome:
    result = await use_case.execute(principal, order_id)

    if isinstance(result, Err):
        raise ApplicationException(result.error)

    return HttpOutcome(200, order_response(result.value))


async def pay_order(
    principal: Principal,
    order_id: str,
    use_case: ProcessPayment,
    metrics: Metrics,
) -> HttpOutcome:
    result = await use_case.execute(principal, order_id)

    if isinstance(result, Err):
        if result.error.type == "payment_declined":
            metrics.payment_failure("declined")

        raise ApplicationException(result.error)

    return HttpOutcome(200, payment_response(result.value.payment))
