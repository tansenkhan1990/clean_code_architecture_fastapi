"""ISO-8601 UTC instant parsing and arithmetic (pure)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def parse_instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)

    return parsed.astimezone(UTC)


def format_instant(value: datetime) -> str:
    return value.astimezone(UTC).strftime(_FORMAT)[:-4] + "Z"


def add_milliseconds(instant: str, milliseconds: int) -> str:
    return format_instant(parse_instant(instant) + timedelta(milliseconds=milliseconds))
