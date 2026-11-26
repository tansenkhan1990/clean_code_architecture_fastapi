"""Customer aggregate: profile only, never credentials."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

CustomerId = str
MAX_NAME_LENGTH = 120
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@dataclass(frozen=True, slots=True)
class Customer:
    id: CustomerId
    email: str
    name: str
    created_at: str


def create_customer(
    *, id: CustomerId, email: Any, name: Any, created_at: str
) -> Result[Customer, Error]:
    if not isinstance(email, str):
        return err(Error(type="invalid_email", message="A valid email is required"))

    normalised_email = email.strip().lower()

    if len(normalised_email) < 3 or len(normalised_email) > 320:
        return err(Error(type="invalid_email", message="A valid email is required"))

    if EMAIL_PATTERN.match(normalised_email) is None:
        return err(Error(type="invalid_email", message="A valid email is required"))

    if not isinstance(name, str):
        return err(
            Error(
                type="invalid_customer_name",
                message="Customer name is required",
            )
        )

    trimmed_name = name.strip()

    if len(trimmed_name) < 1 or len(trimmed_name) > MAX_NAME_LENGTH:
        return err(
            Error(
                type="invalid_customer_name",
                message=f"Customer name must be 1-{MAX_NAME_LENGTH} characters",
            )
        )

    return ok(
        Customer(
            id=id,
            email=normalised_email,
            name=trimmed_name,
            created_at=created_at,
        )
    )


def rename_customer(
    customer: Customer, name: Any, renamed_at: str
) -> Result[Customer, Error]:
    if not isinstance(name, str):
        return err(
            Error(
                type="invalid_customer_name",
                message="Customer name is required",
            )
        )

    trimmed = name.strip()

    if len(trimmed) < 1 or len(trimmed) > MAX_NAME_LENGTH:
        return err(
            Error(
                type="invalid_customer_name",
                message=f"Customer name must be 1-{MAX_NAME_LENGTH} characters",
            )
        )

    return ok(replace(customer, name=trimmed))
