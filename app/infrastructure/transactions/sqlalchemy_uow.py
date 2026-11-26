"""SERIALIZABLE transactions with explicit commit and sentinel rollback."""

from __future__ import annotations

import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.persistence.sqlalchemy.errors import translate_db_error
from app.infrastructure.persistence.sqlalchemy.inbox import (
    SqlAlchemyInboxStore,
)
from app.infrastructure.persistence.sqlalchemy.repositories import (
    SqlAlchemyAccountRepository,
    SqlAlchemyCartRepository,
    SqlAlchemyCustomerRepository,
    SqlAlchemyInventoryRepository,
    SqlAlchemyOrderRepository,
    SqlAlchemyOutboxRepository,
    SqlAlchemyPaymentRepository,
    SqlAlchemyProductRepository,
)

logger = logging.getLogger(__name__)


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None
        self._committed = False

    async def __aenter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        self._committed = False

        try:
            await self._session.connection(
                execution_options={"isolation_level": "SERIALIZABLE"}
            )
        except Exception:
            await self._session.close()
            self._session = None
            raise

        assert self._session is not None
        self.customers = SqlAlchemyCustomerRepository(self._session)
        self.accounts = SqlAlchemyAccountRepository(self._session)
        self.products = SqlAlchemyProductRepository(self._session)
        self.inventory = SqlAlchemyInventoryRepository(self._session)
        self.carts = SqlAlchemyCartRepository(self._session)
        self.orders = SqlAlchemyOrderRepository(self._session)
        self.payments = SqlAlchemyPaymentRepository(self._session)
        self.outbox = SqlAlchemyOutboxRepository(self._session)
        self.inbox = SqlAlchemyInboxStore(self._session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: object,
    ) -> None:
        session = self._session

        if session is None:
            return

        try:
            if not self._committed:
                await session.rollback()
        except Exception:
            logger.warning("uow_rollback_failed", exc_info=True)
        finally:
            await session.close()
            self._session = None
            self._committed = False

    async def commit(self) -> None:
        assert self._session is not None

        try:
            await self._session.commit()
        except SQLAlchemyError as exc:
            translated = translate_db_error(exc)

            try:
                await self._session.rollback()
            except Exception:
                logger.warning("uow_rollback_after_commit_failure", exc_info=True)

            if translated is not None:
                raise translated from exc

            raise

        self._committed = True

    async def rollback(self) -> None:
        if self._session is not None:
            await self._session.rollback()
