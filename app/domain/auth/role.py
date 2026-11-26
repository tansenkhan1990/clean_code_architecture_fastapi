"""Roles are a closed set; unknown values never grant access."""

from __future__ import annotations

from typing import Final

Role = str
CUSTOMER: Final[str] = "customer"
ADMIN: Final[str] = "admin"
ROLES: Final[tuple[str, ...]] = (CUSTOMER, ADMIN)


def is_role(value: object) -> bool:
    return isinstance(value, str) and value in ROLES
