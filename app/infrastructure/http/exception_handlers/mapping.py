"""Explicit business-error table before any heuristic fallback."""

from __future__ import annotations

from typing import Any

from app.domain.shared.errors import Error
from app.infrastructure.http.schemas.models import ErrorResponse

ERROR_STATUSES: dict[str, int] = {
    "unauthorized": 401,
    "forbidden": 403,
    "customer_not_found": 404,
    "product_not_found": 404,
    "order_not_found": 404,
    "cart_not_found": 404,
    "item_not_in_cart": 404,
    "email_taken": 409,
    "cart_empty": 409,
    "cart_currency_mismatch": 409,
    "cart_price_changed": 409,
    "order_conflict": 409,
    "order_already_paid": 409,
    "order_cancelled": 409,
    "payment_already_resolved": 409,
    "payment_requires_reconciliation": 409,
    "checkout_in_progress": 409,
    "checkout_timed_out": 409,
    "checkout_conflict": 409,
    "checkout_state_corrupt": 500,
    "idempotency_key_reused": 409,
    "idempotency_key_required": 400,
    "payment_declined": 402,
    "payment_decline_compensation_failed": 500,
    "rate_limited": 429,
    "conflict": 409,
    "internal_error": 500,
}

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: {"model": ErrorResponse, "description": "Application error"}
    for status in sorted(set(ERROR_STATUSES.values()))
}


def status_for_error(error: Error) -> int:
    explicit = ERROR_STATUSES.get(error.type)

    if explicit is not None:
        return explicit

    if error.type.endswith("_not_found"):
        return 404

    if error.type.startswith("invalid_"):
        return 400

    return 500


def error_body(error: Error) -> dict[str, Any]:
    return {
        "error": {
            "type": error.type,
            "message": error.message,
            "details": dict(error.details),
        }
    }


class ApplicationException(Exception):
    """Carries an expected application Error across the HTTP adapter."""

    def __init__(self, error: Error) -> None:
        super().__init__(error.type)
        self.error = error
