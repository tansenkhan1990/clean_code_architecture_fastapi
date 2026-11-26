"""Inbox rows live in the store snapshot, so a rollback un-marks them."""

from __future__ import annotations

from app.infrastructure.persistence.in_memory.store import InMemoryStore


class InMemoryInboxStore:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    async def mark_processed(
        self, *, event_id: str, event_name: str, processed_at: str
    ) -> bool:
        if event_id in self._store.inbox:
            return False

        self._store.inbox.add(event_id)
        return True
