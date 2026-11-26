"""Application-owned exceptions for non-business infrastructure conflicts.

These are unavoidable outcomes of concurrency (unique constraints, lock
timeouts) rather than business rules. Adapters raise them, use cases translate
them into Result errors, and the HTTP layer maps them to safe status codes.
"""

from __future__ import annotations


class ConflictError(Exception):
    """A concurrent writer won a unique constraint or lost an update."""


class LockTimeoutError(TimeoutError):
    """A row lock was not acquired in time."""


class SerializationFailureError(Exception):
    """The database aborted the transaction (SQLSTATE 40001/40P01)."""


class MigrationStateError(RuntimeError):
    """Persistent storage is not on the expected schema revision."""


__all__ = [
    "ConflictError",
    "LockTimeoutError",
    "MigrationStateError",
    "SerializationFailureError",
]
