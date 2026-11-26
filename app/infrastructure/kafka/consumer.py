"""Manual-commit consumer: dedupe and work in one transaction, then commit."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from aiokafka import AIOKafkaConsumer, ConsumerRecord
from pydantic import ValidationError

from app.application.ports.clock import Clock
from app.application.ports.unit_of_work import UnitOfWork
from app.infrastructure.kafka.messages import IntegrationEventMessage
from app.infrastructure.kafka.topics import ORDER_EVENTS_TOPIC

UnitOfWorkFactory = Callable[[], UnitOfWork]
logger = logging.getLogger(__name__)


class KafkaEventConsumer:
    """Consumes order events; the handler is the seam for downstream effects."""

    def __init__(
        self,
        consumer: AIOKafkaConsumer,
        uow_factory: UnitOfWorkFactory,
        clock: Clock,
        metrics: object | None = None,
        topic: str = ORDER_EVENTS_TOPIC,
    ) -> None:
        self._consumer = consumer
        self._uow_factory = uow_factory
        self._clock = clock
        self._metrics = metrics
        self._topic = topic
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.running:
            return

        # The topic is passed to the constructor, which subscribes before start.
        await self._consumer.start()
        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="kafka-order-events")
        logger.info("kafka_consumer_started", extra={"topic": self._topic})

    async def stop(self) -> None:
        self._stop.set()

        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except TimeoutError:
                self._task.cancel()

                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            except asyncio.CancelledError:
                pass

            self._task = None

        try:
            await self._consumer.stop()
        except Exception:
            logger.warning("kafka_consumer_stop_failed", exc_info=True)

        logger.info("kafka_consumer_stopped")

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                batches = await self._consumer.getmany(timeout_ms=1000, max_records=50)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.error("kafka_poll_failed", exc_info=True)
                await asyncio.sleep(1)
                continue

            failed = False

            for records in batches.values():
                for record in records:
                    if not await self._process(record):
                        failed = True
                        break

                if failed:
                    break

    async def _process(self, record: ConsumerRecord) -> bool:
        try:
            message = IntegrationEventMessage.model_validate_json(record.value)
        except ValidationError:
            logger.warning(
                "kafka_poison_message",
                extra={
                    "topic": record.topic,
                    "partition": record.partition,
                    "offset": record.offset,
                },
            )
            await self._consumer.commit()
            return True

        try:
            async with self._uow_factory() as uow:
                claimed = await uow.inbox.mark_processed(
                    event_id=message.id,
                    event_name=message.name,
                    processed_at=self._clock.now_iso(),
                )

                if claimed:
                    await self._handle(uow, message)

                await uow.commit()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.error(
                "kafka_event_failed_retry",
                extra={"event_id": message.id, "event_name": message.name},
                exc_info=True,
            )
            await self._consumer.seek(_topic_partition(record), record.offset)
            await asyncio.sleep(1)
            return False

        await self._consumer.commit()
        self._count(message.name, "processed" if claimed else "duplicate")
        return True

    async def _handle(self, uow: UnitOfWork, message: IntegrationEventMessage) -> None:
        """Downstream effects belong here, using the same transaction."""
        logger.info(
            "kafka_event_handled",
            extra={"event_id": message.id, "event_name": message.name},
        )

    def _count(self, event: str, outcome: str) -> None:
        counter = getattr(self._metrics, "consume_event", None)

        if callable(counter):
            counter(event, outcome)


def _topic_partition(record: ConsumerRecord):
    from aiokafka import TopicPartition

    return TopicPartition(record.topic, record.partition)
