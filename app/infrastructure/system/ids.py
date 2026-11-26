"""UUIDv4 identifiers; the only place in the app that generates IDs."""

from __future__ import annotations

from uuid import uuid4


class UuidIdGenerator:
    def next_id(self) -> str:
        return uuid4().hex
