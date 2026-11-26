"""Background dispatcher started by the FastAPI lifespan."""

from __future__ import annotations

import asyncio
import logging

from app.application.outbox.dispatch_outbox import DispatchOutbox

logger = logging.getLogger(__name__)


class OutboxWorker:
    def __init__(
        self,
        dispatch: DispatchOutbox,
        poll_interval_seconds: float = 1.0,
    ) -> None:
        self._dispatch = dispatch
        self._poll_interval = poll_interval_seconds
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if self.running:
            return

        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="outbox-dispatcher")
        logger.info("outbox_worker_started")

    async def stop(self) -> None:
        if self._task is None:
            return

        self._stop.set()

        try:
            await asyncio.wait_for(self._task, timeout=5.0)
        except TimeoutError:
            self._task.cancel()

            try:
                await self._task
            except asyncio.CancelledError:
                pass

        self._task = None
        logger.info("outbox_worker_stopped")

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                result = await self._dispatch.execute()

                if result.published or result.failed or result.dead_lettered:
                    logger.info(
                        "outbox_batch_completed",
                        extra={
                            "published": result.published,
                            "failed": result.failed,
                            "dead_lettered": result.dead_lettered,
                        },
                    )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.error("outbox_batch_failed", exc_info=True)

            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._poll_interval)
            except TimeoutError:
                continue
