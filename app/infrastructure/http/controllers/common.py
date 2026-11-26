"""Controllers translate use-case results into (status, body, headers)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class HttpOutcome:
    status_code: int
    body: BaseModel | None = None
    headers: Mapping[str, str] | None = None
