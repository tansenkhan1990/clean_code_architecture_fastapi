"""Integration publishers: stdout for local development, Kafka in production."""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger("events")
DEFAULT_SUBJECT = "order-events"


class LoggingEventPublisher:
    """Logs envelope metadata only; event payloads may contain PII."""

    def __init__(self, subject: str = DEFAULT_SUBJECT) -> None:
        self._subject = subject

    async def publish(self, event: dict[str, Any]) -> None:
        logger.info(
            "integration_event_published",
            extra={
                "subject": self._subject,
                "event_id": event.get("id"),
                "event_name": event.get("name"),
            },
        )


class KafkaEventPublisher:
    """The producer must be created inside the running event loop."""

    def __init__(
        self, subject: str = DEFAULT_SUBJECT, producer: object | None = None
    ) -> None:
        self._subject = subject
        self._producer = producer

    def attach(self, producer: object) -> None:
        self._producer = producer

    async def publish(self, event: dict[str, Any]) -> None:
        from aiokafka import AIOKafkaProducer

        if not isinstance(self._producer, AIOKafkaProducer):
            raise RuntimeError("Kafka producer has not been started")

        await self._producer.send_and_wait(
            self._subject,
            json.dumps(event).encode("utf-8"),
            key=str(event.get("payload", {}).get("orderId", "")).encode("utf-8"),
        )
