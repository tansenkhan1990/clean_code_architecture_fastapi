"""Bounded exponential backoff for outbox publishing."""

from __future__ import annotations

MAX_PUBLISH_ATTEMPTS = 5
INITIAL_BACKOFF_MS = 1_000
MAX_BACKOFF_MS = 60_000
OUTBOX_BATCH_SIZE = 50
OUTBOX_MAX_PENDING = 10_000


def next_attempt_delay_ms(attempts: int) -> int:
    """attempts is the number of failures so far (>= 1)."""
    exponent = max(0, attempts - 1)
    delay = INITIAL_BACKOFF_MS * (2**exponent)
    return min(delay, MAX_BACKOFF_MS)
