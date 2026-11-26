"""Stage a domain event in the caller's transaction."""

from __future__ import annotations

from app.application.ports.outbox import OutboxRepository
from app.domain.shared.events import DomainEvent


async def stage_event(
    outbox: OutboxRepository,
    event: DomainEvent,
    *,
    message_id: str,
    now: str,
) -> None:
    """The caller commits business state and this record atomically."""
    await outbox.add(
        id=message_id,
        name=event.name,
        payload=event.payload,
        occurred_at=event.occurred_at,
        next_attempt_at=now,
    )
