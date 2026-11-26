"""Fakes and deterministic adapters for unit, application and HTTP tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.application.ports.payment_gateway import (
    PaymentOutcome,
    PaymentRequest,
)
from app.domain.shared.instant import add_milliseconds, parse_instant

TEST_JWT_SECRET = "test-secret-that-is-long-enough-for-hs256-01"


class FixedClock:
    def __init__(self, start: str = "2026-01-01T00:00:00.000Z") -> None:
        self._current = start

    def now_iso(self) -> str:
        return self._current

    def advance_ms(self, milliseconds: int) -> None:
        self._current = add_milliseconds(self._current, milliseconds)

    def set(self, instant: str) -> None:
        parse_instant(instant)
        self._current = instant


class SequentialIds:
    def __init__(self) -> None:
        self._next = 0

    def next_id(self) -> str:
        self._next += 1
        return f"test-{self._next:04d}"


@dataclass
class FakePaymentGateway:
    decline_all: bool = False
    failure: Exception | None = None
    calls: list[PaymentRequest] = field(default_factory=list)

    async def charge(self, request: PaymentRequest) -> PaymentOutcome:
        self.calls.append(request)

        if self.failure is not None:
            failure, self.failure = self.failure, None
            raise failure

        if self.decline_all:
            return PaymentOutcome(
                declined=True,
                provider_reference="fake_declined",
                decline_reason="card_declined",
            )

        return PaymentOutcome(
            declined=False, provider_reference=f"fake_{request.reference}"
        )


@dataclass
class CollectingPublisher:
    published: list[dict[str, Any]] = field(default_factory=list)

    async def publish(self, event: dict[str, Any]) -> None:
        self.published.append(event)


@dataclass
class FailingPublisher:
    failures_remaining: int = 1
    published: list[dict[str, Any]] = field(default_factory=list)

    async def publish(self, event: dict[str, Any]) -> None:
        if self.failures_remaining > 0:
            self.failures_remaining -= 1
            raise RuntimeError("kafka unavailable")

        self.published.append(event)
