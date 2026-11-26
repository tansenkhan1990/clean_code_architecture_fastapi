"""Stable application error codes with safe messages."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Error:
    type: str
    message: str
    details: Mapping[str, Any] = field(default_factory=dict)


DomainError = Error
ApplicationError = Error


def forbidden() -> Error:
    return Error(
        type="forbidden",
        message="You are not allowed to access this resource",
    )
