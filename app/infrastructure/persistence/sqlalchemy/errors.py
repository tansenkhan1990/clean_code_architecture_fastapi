"""PostgreSQL SQLSTATE mapping. Unknown errors stay unexpected faults."""

from __future__ import annotations

from sqlalchemy.exc import SQLAlchemyError

from app.application.errors import (
    ConflictError,
    LockTimeoutError,
    SerializationFailureError,
)

UNIQUE_VIOLATION = "23505"
SERIALIZATION_FAILURE = "40001"
DEADLOCK_DETECTED = "40P01"
LOCK_NOT_AVAILABLE = "55P03"
QUERY_CANCELED = "57014"


def translate_db_error(exc: SQLAlchemyError) -> Exception | None:
    original = getattr(exc, "orig", None)
    code = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)

    if code == UNIQUE_VIOLATION:
        return ConflictError("A unique constraint was violated")

    if code in (SERIALIZATION_FAILURE, DEADLOCK_DETECTED):
        return SerializationFailureError(str(exc))

    if code in (LOCK_NOT_AVAILABLE, QUERY_CANCELED):
        return LockTimeoutError("A database lock was not acquired")

    return None
