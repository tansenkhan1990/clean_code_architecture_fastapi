"""Publish staged events, outside the producing transaction."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from app.application.outbox.backoff import (
    MAX_PUBLISH_ATTEMPTS,
    OUTBOX_BATCH_SIZE,
    next_attempt_delay_ms,
)
from app.application.ports.clock import Clock
from app.application.ports.event_publisher import EventPublisher
from app.application.ports.outbox import OutboxRecord
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.shared.instant import add_milliseconds

UnitOfWorkFactory = Callable[[], UnitOfWork]
logger = logging.getLogger(__name__)


class OutboxMetrics(Protocol):
    def outbox_event_published(self) -> None: ...

    def outbox_event_failed(self) -> None: ...

    def outbox_event_dead_lettered(self) -> None: ...

    def observe_outbox_pending(self, count: int) -> None: ...


class _NoopMetrics:
    def outbox_event_published(self) -> None:
        return None

    def outbox_event_failed(self) -> None:
        return None

    def outbox_event_dead_lettered(self) -> None:
        return None

    def observe_outbox_pending(self, count: int) -> None:
        return None


@dataclass(frozen=True, slots=True)
class DispatchOutboxResult:
    published: int = 0
    failed: int = 0
    dead_lettered: int = 0


@dataclass(frozen=True, slots=True)
class DispatchOutbox:
    uow_factory: UnitOfWorkFactory
    publisher: EventPublisher
    clock: Clock
    max_attempts: int = MAX_PUBLISH_ATTEMPTS
    batch_size: int = OUTBOX_BATCH_SIZE
    metrics: OutboxMetrics = field(default_factory=_NoopMetrics)

    async def execute(self) -> DispatchOutboxResult:
        now = self.clock.now_iso()
        due = await self._load_due(now)
        published = failed = dead = 0

        for record in due:
            try:
                await self.publisher.publish(self._message(record))
            except Exception:
                logger.warning(
                    "outbox_publish_failed",
                    extra={
                        "event_id": record.id,
                        "event_name": record.name,
                        "attempts": record.attempts + 1,
                    },
                    exc_info=True,
                )
                await self._record_failure(record)
                self.metrics.outbox_event_failed()

                if record.attempts + 1 >= self.max_attempts:
                    dead += 1
                else:
                    failed += 1

                continue

            await self._mark_published(record)
            published += 1
            self.metrics.outbox_event_published()

        if dead:
            self.metrics.outbox_event_dead_lettered()

        await self._observe_pending()
        return DispatchOutboxResult(
            published=published, failed=failed, dead_lettered=dead
        )

    @staticmethod
    def _message(record: OutboxRecord) -> dict[str, object]:
        return {
            "id": record.id,
            "name": record.name,
            "occurredAt": record.occurred_at,
            "payload": dict(record.payload),
        }

    async def _load_due(self, now: str) -> list[OutboxRecord]:
        async with self.uow_factory() as uow:
            return await uow.outbox.list_due(now, self.batch_size)

    async def _mark_published(self, record: OutboxRecord) -> None:
        async with self.uow_factory() as uow:
            await uow.outbox.mark_published(record.id, self.clock.now_iso())
            await uow.commit()

    async def _record_failure(self, record: OutboxRecord) -> None:
        attempts = record.attempts + 1
        now = self.clock.now_iso()
        async with self.uow_factory() as uow:
            if attempts >= self.max_attempts:
                await uow.outbox.mark_dead_lettered(record.id, now)
            else:
                await uow.outbox.mark_failed(
                    record.id,
                    attempts,
                    add_milliseconds(now, next_attempt_delay_ms(attempts)),
                )

            await uow.commit()

    async def _observe_pending(self) -> None:
        try:
            async with self.uow_factory() as uow:
                pending = await uow.outbox.count_unpublished(self.clock.now_iso())
        except Exception:
            logger.warning("outbox_pending_count_failed", exc_info=True)
            return

        self.metrics.observe_outbox_pending(pending)
