"""Money: integer minor units plus an ISO-4217 code. No floating point."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")
MAX_SAFE_AMOUNT = 2**53 - 1


@dataclass(frozen=True, slots=True)
class Money:
    amount_in_minor_units: int
    currency: str


def is_integer(value: Any) -> bool:
    """Python bool is an int; quantities and money must reject it."""
    return isinstance(value, int) and not isinstance(value, bool)


def create_money(amount_in_minor_units: Any, currency: Any) -> Result[Money, Error]:
    if (
        not is_integer(amount_in_minor_units)
        or amount_in_minor_units < 0
        or amount_in_minor_units > MAX_SAFE_AMOUNT
    ):
        return err(
            Error(
                type="invalid_amount",
                message="Amount must be a non-negative integer in minor units",
            )
        )

    if not isinstance(currency, str):
        return err(Error(type="invalid_currency", message="Currency must be a string"))

    normalised = currency.strip().upper()

    if CURRENCY_PATTERN.match(normalised) is None:
        return err(
            Error(
                type="invalid_currency",
                message="Currency must be a three-letter ISO-4217 code",
            )
        )

    return ok(Money(amount_in_minor_units=amount_in_minor_units, currency=normalised))


def add_money(left: Money, right: Money) -> Result[Money, Error]:
    if left.currency != right.currency:
        return err(
            Error(
                type="currency_mismatch",
                message=f"Cannot add {right.currency} to {left.currency}",
            )
        )

    total = left.amount_in_minor_units + right.amount_in_minor_units

    if total > MAX_SAFE_AMOUNT:
        return err(Error(type="invalid_amount", message="Amount is too large"))

    return ok(Money(total, left.currency))


def multiply_money(money: Money, quantity: Any) -> Result[Money, Error]:
    if not is_integer(quantity) or quantity < 0:
        return err(
            Error(
                type="invalid_amount",
                message="Multiplier must be a non-negative integer",
            )
        )

    total = money.amount_in_minor_units * quantity

    if total > MAX_SAFE_AMOUNT:
        return err(Error(type="invalid_amount", message="Amount is too large"))

    return ok(Money(total, money.currency))


def format_money(money: Money) -> str:
    major, minor = divmod(money.amount_in_minor_units, 100)
    return f"{major}.{minor:02d} {money.currency}"


def money_to_dict(money: Money) -> dict[str, Any]:
    return {
        "amountInMinorUnits": money.amount_in_minor_units,
        "currency": money.currency,
    }


def money_from_dict(data: Any) -> Result[Money, Error]:
    if not isinstance(data, dict):
        return err(Error(type="invalid_amount", message="Money must be an object"))

    return create_money(data.get("amountInMinorUnits"), data.get("currency"))
