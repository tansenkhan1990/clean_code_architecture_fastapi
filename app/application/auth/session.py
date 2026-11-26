"""Authenticated identity crossing the application boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.domain.auth.role import ADMIN
from app.domain.auth.role import is_role as is_valid_role
from app.domain.customer.customer import Customer
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok


@dataclass(frozen=True, slots=True)
class Principal:
    customer_id: str
    role: str
    email: str

    @property
    def is_admin(self) -> bool:
        return self.role == ADMIN

    def to_claims(self) -> dict[str, Any]:
        return {"sub": self.customer_id, "role": self.role, "email": self.email}


def create_principal(
    *, customer_id: Any, role: Any, email: Any
) -> Result[Principal, Error]:
    if (
        not isinstance(customer_id, str)
        or len(customer_id) < 1
        or len(customer_id) > 128
    ):
        return err(Error(type="unauthorized", message="Invalid token payload"))

    if not is_valid_role(role):
        return err(Error(type="unauthorized", message="Invalid token payload"))

    if not isinstance(email, str):
        return err(Error(type="unauthorized", message="Invalid token payload"))

    return ok(Principal(customer_id=customer_id, role=role, email=email.lower()))


@dataclass(frozen=True, slots=True)
class AuthSession:
    access_token: str
    expires_in_seconds: int
    customer: Customer


@dataclass(frozen=True, slots=True)
class RegisterCustomerInput:
    email: str
    name: str
    password: str


@dataclass(frozen=True, slots=True)
class LoginInput:
    email: str
    password: str


@dataclass(frozen=True, slots=True)
class TokenInput:
    token: str
