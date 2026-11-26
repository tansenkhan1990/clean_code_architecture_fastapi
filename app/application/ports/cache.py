from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Cache(Protocol):
    """Optimisation only: the request must still be correct on a miss."""

    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, ttl_seconds: int) -> None: ...

    async def delete(self, key: str) -> None: ...


@runtime_checkable
class ReadinessProbe(Protocol):
    async def ping(self) -> None: ...
