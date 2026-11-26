"""Payment aggregate: resolves exactly once."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Final

from app.domain.product.money import Money, money_from_dict, money_to_dict
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

PaymentStatus = str

PENDING: Final[str] = "pending"
SUCCEEDED: Final[str] = "succeeded"
FAILED: Final[str] = "failed"
PAYMENT_STATUSES: Final[tuple[str, ...]] = (PENDING, SUCCEEDED, FAILED)


@dataclass(frozen=True, slots=True)
class Payment:
    id: str
    order_id: str
    amount: Money
    status: PaymentStatus
    provider_reference: str | None
    failure_reason: str | None
    created_at: str
    updated_at: str


def is_pending(payment: Payment) -> bool:
    return payment.status == PENDING


def create_payment(
    *, id: str, order_id: str, amount: Money, created_at: str
) -> Result[Payment, Error]:
    if amount.amount_in_minor_units <= 0:
        return err(
            Error(
                type="invalid_payment_amount",
                message="Payment amount must be greater than zero",
            )
        )

    return ok(
        Payment(
            id=id,
            order_id=order_id,
            amount=amount,
            status=PENDING,
            provider_reference=None,
            failure_reason=None,
            created_at=created_at,
            updated_at=created_at,
        )
    )


def succeed_payment(
    payment: Payment, provider_reference: str, resolved_at: str
) -> Result[Payment, Error]:
    if not is_pending(payment):
        return err(
            Error(
                type="payment_already_resolved",
                message="This payment has already been resolved",
            )
        )

    return ok(
        replace(
            payment,
            status=SUCCEEDED,
            provider_reference=provider_reference,
            updated_at=resolved_at,
        )
    )


def fail_payment(
    payment: Payment, failure_reason: str, resolved_at: str
) -> Result[Payment, Error]:
    if not is_pending(payment):
        return err(
            Error(
                type="payment_already_resolved",
                message="This payment has already been resolved",
            )
        )

    return ok(
        replace(
            payment,
            status=FAILED,
            failure_reason=failure_reason,
            updated_at=resolved_at,
        )
    )


def payment_to_dict(payment: Payment) -> dict[str, Any]:
    return {
        "id": payment.id,
        "orderId": payment.order_id,
        "amount": money_to_dict(payment.amount),
        "status": payment.status,
        "providerReference": payment.provider_reference,
        "failureReason": payment.failure_reason,
        "createdAt": payment.created_at,
        "updatedAt": payment.updated_at,
    }


def payment_from_dict(data: Any) -> Result[Payment, Error]:
    if not isinstance(data, dict):
        return err(
            Error(
                type="invalid_payment_amount",
                message="Payment must be an object",
            )
        )

    amount = money_from_dict(data.get("amount"))

    if not amount.ok:
        return err(Error(type="invalid_payment_amount", message=amount.error.message))

    status = data.get("status")

    if status not in PAYMENT_STATUSES:
        return err(
            Error(
                type="invalid_payment_amount",
                message="Unknown payment status",
            )
        )

    provider_reference = data.get("providerReference")
    failure_reason = data.get("failureReason")
    created_at = str(data.get("createdAt", ""))

    return ok(
        Payment(
            id=str(data.get("id", "")),
            order_id=str(data.get("orderId", "")),
            amount=amount.value,
            status=status,
            provider_reference=(
                provider_reference if isinstance(provider_reference, str) else None
            ),
            failure_reason=(
                failure_reason if isinstance(failure_reason, str) else None
            ),
            created_at=created_at,
            updated_at=str(data.get("updatedAt", created_at)),
        )
    )
