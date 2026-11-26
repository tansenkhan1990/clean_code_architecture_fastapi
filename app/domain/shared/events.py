"""Facts that already happened; publishing is an application concern."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class DomainEvent:
    name: str
    occurred_at: str
    payload: Mapping[str, Any] = field(default_factory=dict)

    def to_message(self, message_id: str) -> dict[str, Any]:
        return {
            "id": message_id,
            "name": self.name,
            "occurredAt": self.occurred_at,
            "payload": dict(self.payload),
        }
