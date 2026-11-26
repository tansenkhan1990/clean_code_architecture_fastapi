from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable


class IdempotencyLookup(StrEnum):
    MISS = "miss"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


@dataclass(frozen=True, slots=True)
class IdempotencyState:
    lookup: IdempotencyLookup
    response_body: str | None = None
    fingerprint: str | None = None


@runtime_checkable
class IdempotencyStore(Protocol):
    async def begin(
        self, scope: str, key: str, fingerprint: str, claim_token: str
    ) -> IdempotencyState:
        """Claim atomically (SET NX EX) or report the existing state."""
        ...

    async def complete(
        self, scope: str, key: str, claim_token: str, response_body: str
    ) -> None: ...

    async def release(self, scope: str, key: str, claim_token: str) -> None: ...
