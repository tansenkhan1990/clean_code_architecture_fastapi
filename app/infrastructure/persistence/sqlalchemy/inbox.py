"""Inbox insert and consumer work share one transaction."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.shared.instant import parse_instant
from app.infrastructure.persistence.sqlalchemy.errors import translate_db_error
from app.infrastructure.persistence.sqlalchemy.models import InboxMessageModel


class SqlAlchemyInboxStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def mark_processed(
        self, *, event_id: str, event_name: str, processed_at: str
    ) -> bool:
        statement = (
            pg_insert(InboxMessageModel)
            .values(
                event_id=event_id,
                event_name=event_name,
                processed_at=parse_instant(processed_at),
            )
            .on_conflict_do_nothing(index_elements=["event_id"])
        )

        try:
            result = cast(CursorResult[Any], await self._session.execute(statement))
        except SQLAlchemyError as exc:
            translated = translate_db_error(exc)

            if translated is not None:
                raise translated from exc

            raise

        return bool(result.rowcount)
