from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


@runtime_checkable
class RateLimiter(Protocol):
    """Fail-open: losing Redis must not take the API down."""

    async def hit(self, key: str) -> RateLimitDecision: ...
