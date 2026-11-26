"""Account: credential record, one per customer. The domain never sees plaintext."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from app.domain.auth.role import is_role
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128


@dataclass(frozen=True, slots=True)
class Account:
    customer_id: str
    password_hash: str
    role: str
    created_at: str
    updated_at: str


def validate_password(password: Any) -> Result[str, Error]:
    if not isinstance(password, str):
        return err(Error(type="invalid_password", message="Password is required"))

    if len(password) < MIN_PASSWORD_LENGTH:
        return err(
            Error(
                type="invalid_password",
                message=(f"Password must be at least {MIN_PASSWORD_LENGTH} characters"),
            )
        )

    if len(password) > MAX_PASSWORD_LENGTH:
        return err(
            Error(
                type="invalid_password",
                message=(f"Password must be at most {MAX_PASSWORD_LENGTH} characters"),
            )
        )

    return ok(password)


def create_account(
    *,
    customer_id: str,
    password_hash: Any,
    role: Any,
    created_at: str,
    updated_at: str | None = None,
) -> Result[Account, Error]:
    if (
        not isinstance(password_hash, str)
        or len(password_hash) == 0
        or len(password_hash) > 512
    ):
        return err(
            Error(
                type="invalid_password",
                message="A password hash is required",
            )
        )

    if not is_role(role):
        return err(Error(type="invalid_role", message="Unknown role"))

    return ok(
        Account(
            customer_id=customer_id,
            password_hash=password_hash,
            role=role,
            created_at=created_at,
            updated_at=created_at if updated_at is None else updated_at,
        )
    )


def assign_role(account: Account, role: Any, changed_at: str) -> Result[Account, Error]:
    if not is_role(role):
        return err(Error(type="invalid_role", message="Unknown role"))

    return ok(replace(account, role=role, updated_at=changed_at))
