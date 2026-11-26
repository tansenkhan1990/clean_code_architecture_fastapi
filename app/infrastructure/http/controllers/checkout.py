"""Checkout HTTP translation and outcome metrics."""

from __future__ import annotations

from app.application.auth.session import Principal
from app.application.checkout.checkout import Checkout, CheckoutInput
from app.domain.shared.result import Err
from app.infrastructure.http.controllers.common import HttpOutcome
from app.infrastructure.http.exception_handlers.mapping import (
    ApplicationException,
)
from app.infrastructure.http.presenters.presenters import checkout_response
from app.infrastructure.http.schemas.models import CheckoutRequest
from app.infrastructure.observability.metrics import Metrics


async def checkout(
    principal: Principal,
    body: CheckoutRequest,
    idempotency_key: str | None,
    use_case: Checkout,
    metrics: Metrics,
) -> HttpOutcome:
    result = await use_case.execute(
        principal,
        CheckoutInput(
            customer_id=body.customer_id,
            currency=body.currency,
            idempotency_key=idempotency_key or "",
        ),
    )

    if isinstance(result, Err):
        if result.error.type == "payment_declined":
            metrics.payment_failure("declined")

        metrics.checkout(result.error.type)
        raise ApplicationException(result.error)

    if result.value.requires_confirmation:
        metrics.checkout("requires_confirmation")
        return HttpOutcome(202, checkout_response(result.value))

    if result.value.replayed:
        metrics.checkout("replayed")
        return HttpOutcome(200, checkout_response(result.value))

    metrics.checkout("succeeded")
    return HttpOutcome(201, checkout_response(result.value))
