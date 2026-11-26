"""Fixed-window limiter used when Redis is absent."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from app.application.ports.rate_limiter import RateLimitDecision


@dataclass
class InMemoryRateLimiter:
    limit: int
    window_seconds: int = 60
    _windows: dict[str, tuple[int, int]] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def hit(self, key: str) -> RateLimitDecision:
        async with self._lock:
            window = int(time.monotonic() // self.window_seconds)
            current_window, count = self._windows.get(key, (window, 0))

            if current_window != window:
                current_window, count = window, 0

            count += 1
            self._windows[key] = (current_window, count)
            retry_after = self.window_seconds - int(
                time.monotonic() % self.window_seconds
            )

            return RateLimitDecision(
                allowed=count <= self.limit,
                limit=self.limit,
                remaining=max(0, self.limit - count),
                retry_after_seconds=max(1, retry_after),
            )
