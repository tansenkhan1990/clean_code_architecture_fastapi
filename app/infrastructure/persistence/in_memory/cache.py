"""TTL cache used when Redis is not configured."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class InMemoryCache:
    _values: dict[str, tuple[str, float]] = field(default_factory=dict)

    async def get(self, key: str) -> str | None:
        entry = self._values.get(key)

        if entry is None:
            return None

        value, expires_at = entry

        if expires_at <= time.monotonic():
            self._values.pop(key, None)
            return None

        return value

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self._values[key] = (value, time.monotonic() + ttl_seconds)

    async def delete(self, key: str) -> None:
        self._values.pop(key, None)

    async def ping(self) -> None:
        return None
