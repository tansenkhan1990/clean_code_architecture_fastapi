from __future__ import annotations

from app.application.outbox.dispatch_outbox import DispatchOutbox
from app.application.outbox.stage_event import stage_event
from app.domain.shared.events import DomainEvent

from tests.support.fakes import (
    CollectingPublisher,
    FailingPublisher,
    FixedClock,
)
from tests.support.harness import make_test_container


async def _stage(container, clock: FixedClock, message_id: str = "msg-1"):
    event = DomainEvent(
        name="test.event",
        occurred_at=clock.now_iso(),
        payload={"orderId": "ord_1"},
    )
    async with container.uow_factory() as uow:
        await stage_event(
            uow.outbox,
            event,
            message_id=message_id,
            now=clock.now_iso(),
        )
        await uow.commit()


async def test_dispatch_publishes_and_marks_published() -> None:
    clock = FixedClock()
    publisher = CollectingPublisher()
    container = make_test_container(clock=clock, publisher=publisher)
    await _stage(container, clock)

    result = await container.outbox_dispatcher.execute()

    assert result.published == 1
    assert result.failed == 0
    assert len(publisher.published) == 1
    message = publisher.published[0]
    assert message["name"] == "test.event"
    assert message["payload"] == {"orderId": "ord_1"}

    again = await container.outbox_dispatcher.execute()
    assert again.published == 0


async def test_failed_publish_backs_off_then_dead_letters() -> None:
    clock = FixedClock()
    publisher = FailingPublisher(failures_remaining=2)
    container = make_test_container(clock=clock, publisher=publisher)
    await _stage(container, clock)
    dispatch = DispatchOutbox(
        container.uow_factory,
        publisher,
        clock,
        max_attempts=2,
        batch_size=10,
    )

    first = await dispatch.execute()
    assert first.failed == 1
    assert first.dead_lettered == 0

    # The retry is scheduled in the future; it must not be retried early.
    early = await dispatch.execute()
    assert early.failed == 0
    assert early.published == 0

    clock.advance_ms(2_000)
    second = await dispatch.execute()
    assert second.dead_lettered == 1
    assert second.failed == 0

    assert container.store is not None
    record = container.store.outbox["msg-1"]
    assert record.dead_lettered_at is not None
    assert record.published_at is None
