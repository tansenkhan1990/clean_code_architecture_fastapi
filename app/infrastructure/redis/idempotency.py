"""Atomic HTTP idempotency claims; Lua keeps check-and-set indivisible."""

from __future__ import annotations

from redis.asyncio import Redis

from app.application.ports.idempotency_store import (
    IdempotencyLookup,
    IdempotencyState,
)

RECORD_TTL_SECONDS = 24 * 60 * 60
CLAIM_TTL_SECONDS = 30
PREFIX = "idem:v1:"

_BEGIN_SCRIPT = """
local state = redis.call('HMGET', KEYS[1], 'state', 'fingerprint', 'body')
if state[1] == 'completed' then
  return {'completed', state[2], state[3]}
end
if state[1] == 'in_progress' then
  return {'in_progress', state[2], false}
end
redis.call('HSET', KEYS[1], 'state', 'in_progress', 'fingerprint', ARGV[1],
  'claim', ARGV[2], 'body', '')
redis.call('EXPIRE', KEYS[1], ARGV[3])
return {'miss', ARGV[1], false}
"""

_COMPLETE_SCRIPT = """
local claim = redis.call('HGET', KEYS[1], 'claim')
if claim == ARGV[1] then
  redis.call('HSET', KEYS[1], 'state', 'completed', 'body', ARGV[2])
  redis.call('EXPIRE', KEYS[1], ARGV[3])
  return 1
end
return 0
"""

_RELEASE_SCRIPT = """
local claim = redis.call('HGET', KEYS[1], 'claim')
if claim == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""


class RedisIdempotencyStore:
    def __init__(
        self,
        client: Redis,
        *,
        record_ttl_seconds: int = RECORD_TTL_SECONDS,
        claim_ttl_seconds: int = CLAIM_TTL_SECONDS,
    ) -> None:
        self._client = client
        self._record_ttl = record_ttl_seconds
        self._claim_ttl = claim_ttl_seconds

    async def begin(
        self, scope: str, key: str, fingerprint: str, claim_token: str
    ) -> IdempotencyState:
        result = await self._client.eval(
            _BEGIN_SCRIPT,
            1,
            f"{PREFIX}{scope}:{key}",
            fingerprint,
            claim_token,
            self._claim_ttl,
        )
        lookup = IdempotencyLookup(result[0])
        body = result[2] if result[2] else None

        return IdempotencyState(
            lookup=lookup,
            response_body=body,
            fingerprint=result[1] or None,
        )

    async def complete(
        self, scope: str, key: str, claim_token: str, response_body: str
    ) -> None:
        await self._client.eval(
            _COMPLETE_SCRIPT,
            1,
            f"{PREFIX}{scope}:{key}",
            claim_token,
            response_body,
            self._record_ttl,
        )

    async def release(self, scope: str, key: str, claim_token: str) -> None:
        await self._client.eval(
            _RELEASE_SCRIPT, 1, f"{PREFIX}{scope}:{key}", claim_token
        )
