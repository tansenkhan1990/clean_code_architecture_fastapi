"""Atomic in-process idempotency claims with the Redis adapter's semantics."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.application.ports.idempotency_store import (
    IdempotencyLookup,
    IdempotencyState,
)


@dataclass
class _Record:
    fingerprint: str
    claim_token: str
    response_body: str | None = None


@dataclass
class InMemoryIdempotencyStore:
    _records: dict[tuple[str, str], _Record] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def begin(
        self, scope: str, key: str, fingerprint: str, claim_token: str
    ) -> IdempotencyState:
        async with self._lock:
            record = self._records.get((scope, key))

            if record is None:
                self._records[(scope, key)] = _Record(
                    fingerprint=fingerprint, claim_token=claim_token
                )
                return IdempotencyState(
                    lookup=IdempotencyLookup.MISS, fingerprint=fingerprint
                )

            if record.response_body is None:
                return IdempotencyState(
                    lookup=IdempotencyLookup.IN_PROGRESS,
                    fingerprint=record.fingerprint,
                )

            return IdempotencyState(
                lookup=IdempotencyLookup.COMPLETED,
                response_body=record.response_body,
                fingerprint=record.fingerprint,
            )

    async def complete(
        self, scope: str, key: str, claim_token: str, response_body: str
    ) -> None:
        async with self._lock:
            record = self._records.get((scope, key))

            if record is not None and record.claim_token == claim_token:
                record.response_body = response_body

    async def release(self, scope: str, key: str, claim_token: str) -> None:
        async with self._lock:
            record = self._records.get((scope, key))

            if record is not None and record.claim_token == claim_token:
                self._records.pop((scope, key), None)
