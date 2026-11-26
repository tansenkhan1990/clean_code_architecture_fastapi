"""Integration proof for the Redis cache, idempotency Lua and rate limiter."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from app.application.ports.idempotency_store import IdempotencyLookup
from app.infrastructure.redis.cache import RedisCache
from app.infrastructure.redis.client import create_redis_client
from app.infrastructure.redis.idempotency import RedisIdempotencyStore
from app.infrastructure.redis.rate_limiter import RedisRateLimiter
from redis.asyncio import Redis


@pytest.fixture(scope="module")
def redis_url() -> Iterator[str]:
    try:
        from testcontainers.redis import RedisContainer
    except ImportError:
        pytest.skip("testcontainers is not installed")

    try:
        container = RedisContainer("redis:7-alpine")
        container.start()
    except Exception as exc:  # docker not running
        pytest.skip(f"Redis container unavailable: {exc}")

    try:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(6379)
        yield f"redis://{host}:{port}/0"
    finally:
        container.stop()


@pytest.fixture()
async def client(redis_url: str):
    redis = create_redis_client(redis_url)
    await redis.flushdb()
    yield redis
    await redis.aclose()


@pytest.mark.integration
async def test_cache_round_trip_with_ttl(client: Redis) -> None:
    cache = RedisCache(client)

    await cache.set("product:v1:prd_1", '{"id":"prd_1"}', ttl_seconds=60)

    assert await cache.get("product:v1:prd_1") == '{"id":"prd_1"}'
    assert 0 < await client.ttl("product:v1:prd_1") <= 60

    await cache.delete("product:v1:prd_1")
    assert await cache.get("product:v1:prd_1") is None


@pytest.mark.integration
async def test_idempotency_claim_complete_and_replay(client: Redis) -> None:
    store = RedisIdempotencyStore(client)

    first = await store.begin("checkout", "key-1", "fingerprint-1", "claim-1")
    assert first.lookup is IdempotencyLookup.MISS
    assert first.fingerprint == "fingerprint-1"

    concurrent = await store.begin("checkout", "key-1", "fingerprint-1", "claim-2")
    assert concurrent.lookup is IdempotencyLookup.IN_PROGRESS

    await store.complete("checkout", "key-1", "wrong-claim", '{"id":"x"}')
    assert (
        await store.begin("checkout", "key-1", "fingerprint-1", "claim-3")
    ).lookup is IdempotencyLookup.IN_PROGRESS

    await store.complete("checkout", "key-1", "claim-1", '{"id":"x"}')

    replay = await store.begin("checkout", "key-1", "fingerprint-1", "claim-4")
    assert replay.lookup is IdempotencyLookup.COMPLETED
    assert replay.response_body == '{"id":"x"}'


@pytest.mark.integration
async def test_rate_limiter_rejects_after_limit(client: Redis) -> None:
    limiter = RedisRateLimiter(client, limit=2, window_seconds=60)

    first = await limiter.hit("general:127.0.0.1")
    second = await limiter.hit("general:127.0.0.1")
    third = await limiter.hit("general:127.0.0.1")

    assert (first.allowed, first.remaining) == (True, 1)
    assert (second.allowed, second.remaining) == (True, 0)
    assert third.allowed is False
    assert third.retry_after_seconds >= 1


@pytest.mark.integration
async def test_rate_limiter_fails_open_when_redis_is_unreachable() -> None:
    unavailable = Redis.from_url(
        "redis://127.0.0.1:1/0",
        socket_connect_timeout=0.2,
        socket_timeout=0.2,
    )
    limiter = RedisRateLimiter(unavailable, limit=10, window_seconds=60)

    try:
        decision = await limiter.hit("general:127.0.0.1")
    finally:
        await unavailable.aclose()

    assert decision.allowed is True
    assert decision.remaining == 10
