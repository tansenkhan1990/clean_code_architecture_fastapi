from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class EventPublisher(Protocol):
    """Publishes an integration event; the transport picks its destination."""

    async def publish(self, event: dict[str, Any]) -> None: ...
