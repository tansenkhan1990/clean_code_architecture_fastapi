"""Product cache: 60s TTL, best-effort, never a source of truth."""

from __future__ import annotations

from redis.asyncio import Redis


class RedisCache:
    def __init__(self, client: Redis) -> None:
        self._client = client

    async def get(self, key: str) -> str | None:
        value = await self._client.get(key)

        if isinstance(value, bytes):
            return value.decode("utf-8")

        return value

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        await self._client.set(key, value, ex=ttl_seconds)

    async def delete(self, key: str) -> None:
        await self._client.delete(key)

    async def ping(self) -> None:
        await self._client.ping()
