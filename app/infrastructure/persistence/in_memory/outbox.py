"""Dict-backed outbox with the same ordering and retry semantics as SQL."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

from app.application.ports.outbox import OutboxRecord
from app.infrastructure.persistence.in_memory.store import InMemoryStore


class InMemoryOutboxRepository:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def add(
        self,
        *,
        id: str,
        name: str,
        payload: Mapping[str, Any],
        occurred_at: str,
        next_attempt_at: str,
    ) -> None:
        await asyncio.sleep(0)
        self._store.outbox[id] = _new(
            id, name, dict(payload), occurred_at, next_attempt_at
        )

    async def add_serialized(
        self,
        *,
        id: str,
        name: str,
        payload_json: str,
        occurred_at: str,
        next_attempt_at: str,
    ) -> None:
        import json

        await self.add(
            id=id,
            name=name,
            payload=json.loads(payload_json),
            occurred_at=occurred_at,
            next_attempt_at=next_attempt_at,
        )

    async def list_due(self, now: str, limit: int) -> list[OutboxRecord]:
        await asyncio.sleep(0)
        due = [
            record
            for record in self._store.outbox.values()
            if record.published_at is None
            and record.dead_lettered_at is None
            and record.next_attempt_at <= now
        ]
        return [
            OutboxRecord(
                id=record.id,
                name=record.name,
                payload=record.payload,
                occurred_at=record.occurred_at,
                attempts=record.attempts,
                next_attempt_at=record.next_attempt_at,
                published_at=record.published_at,
                dead_lettered_at=record.dead_lettered_at,
            )
            for record in due[:limit]
        ]

    async def mark_published(self, id: str, published_at: str) -> None:
        await asyncio.sleep(0)
        record = self._store.outbox.get(id)

        if record is not None:
            record.published_at = published_at

    async def mark_failed(self, id: str, attempts: int, next_attempt_at: str) -> None:
        await asyncio.sleep(0)
        record = self._store.outbox.get(id)

        if record is not None:
            record.attempts = attempts
            record.next_attempt_at = next_attempt_at

    async def mark_dead_lettered(self, id: str, dead_lettered_at: str) -> None:
        await asyncio.sleep(0)
        record = self._store.outbox.get(id)

        if record is not None:
            record.dead_lettered_at = dead_lettered_at

    async def count_unpublished(self, now: str) -> int:
        await asyncio.sleep(0)
        return sum(
            1
            for record in self._store.outbox.values()
            if record.published_at is None and record.dead_lettered_at is None
        )


def _new(
    id: str,
    name: str,
    payload: dict[str, Any],
    occurred_at: str,
    next_attempt_at: str,
) -> Any:
    from app.infrastructure.persistence.in_memory.store import StoredOutbox

    return StoredOutbox(
        id=id,
        name=name,
        payload=payload,
        occurred_at=occurred_at,
        attempts=0,
        next_attempt_at=next_attempt_at,
    )
