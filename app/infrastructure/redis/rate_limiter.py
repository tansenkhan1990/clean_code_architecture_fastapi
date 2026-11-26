"""Fixed-window limiter shared across replicas. Redis loss fails open."""

from __future__ import annotations

import logging

from redis.asyncio import Redis

from app.application.ports.rate_limiter import RateLimitDecision

PREFIX = "rl:v1:"
logger = logging.getLogger(__name__)

_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('PTTL', KEYS[1])
return {count, ttl}
"""


class RedisRateLimiter:
    def __init__(self, client: Redis, *, limit: int, window_seconds: int) -> None:
        self._client = client
        self._limit = limit
        self._window_ms = window_seconds * 1000

    async def hit(self, key: str) -> RateLimitDecision:
        try:
            count, ttl_ms = await self._client.eval(
                _SCRIPT, 1, f"{PREFIX}{key}", self._window_ms
            )
        except Exception:
            logger.warning("rate_limiter_unavailable_fail_open", exc_info=True)
            return RateLimitDecision(
                allowed=True,
                limit=self._limit,
                remaining=self._limit,
                retry_after_seconds=0,
            )

        return RateLimitDecision(
            allowed=int(count) <= self._limit,
            limit=self._limit,
            remaining=max(0, self._limit - int(count)),
            retry_after_seconds=max(1, int(ttl_ms) // 1000),
        )
