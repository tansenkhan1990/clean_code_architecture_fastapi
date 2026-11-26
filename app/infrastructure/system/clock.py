"""System clock; the only place in the app that reads wall time."""

from __future__ import annotations

from datetime import UTC, datetime


class UtcClock:
    def now_iso(self) -> str:
        now = datetime.now(UTC)
        return now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
