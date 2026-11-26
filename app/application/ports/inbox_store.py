from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class InboxStore(Protocol):
    """Dedupe inside the same transaction as the consumer's business work."""

    async def mark_processed(
        self, *, event_id: str, event_name: str, processed_at: str
    ) -> bool:
        """Return True when claimed; False when already processed."""
        ...
