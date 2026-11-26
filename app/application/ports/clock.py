from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Clock(Protocol):
    """Application-owned time source; keeps domain logic deterministic."""

    def now_iso(self) -> str: ...
