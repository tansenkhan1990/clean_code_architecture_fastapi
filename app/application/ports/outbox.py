from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class OutboxRecord:
    id: str
    name: str
    payload: Mapping[str, Any]
    occurred_at: str
    attempts: int
    next_attempt_at: str
    published_at: str | None
    dead_lettered_at: str | None


@runtime_checkable
class OutboxRepository(Protocol):
    async def add(
        self,
        *,
        id: str,
        name: str,
        payload: Mapping[str, Any],
        occurred_at: str,
        next_attempt_at: str,
    ) -> None: ...

    async def add_serialized(
        self,
        *,
        id: str,
        name: str,
        payload_json: str,
        occurred_at: str,
        next_attempt_at: str,
    ) -> None: ...

    async def list_due(self, now: str, limit: int) -> list[OutboxRecord]: ...

    async def mark_published(self, id: str, published_at: str) -> None: ...

    async def mark_failed(
        self, id: str, attempts: int, next_attempt_at: str
    ) -> None: ...

    async def mark_dead_lettered(self, id: str, dead_lettered_at: str) -> None: ...

    async def count_unpublished(self, now: str) -> int: ...
