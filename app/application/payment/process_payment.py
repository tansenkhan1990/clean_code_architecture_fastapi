"""Pay an existing pending order. The provider call never runs in a transaction."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.policies import can_act_for_customer
from app.application.auth.session import Principal
from app.application.cart.restore_cart import restore_cart_from_order
from app.application.errors import ConflictError, SerializationFailureError
from app.application.outbox.stage_event import stage_event
from app.application.payment.reservations import (
    commit_reserved_stock,
    release_reserved_stock,
)
from app.application.ports.clock import Clock
from app.application.ports.id_generator import IdGenerator
from app.application.ports.payment_gateway import (
    PaymentGateway,
    PaymentOutcome,
    PaymentRequest,
)
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.order.events import order_cancelled, order_paid
from app.domain.order.order import Order, cancel_order, pay_order
from app.domain.order.order_status import PAID
from app.domain.payment.events import payment_failed, payment_succeeded
from app.domain.payment.payment import (
    PENDING,
    Payment,
    create_payment,
    fail_payment,
    succeed_payment,
)
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]
logger = logging.getLogger(__name__)
MAX_RETRIES = 3


@dataclass(frozen=True, slots=True)
class PaymentResult:
    order: Order
    payment: Payment


@dataclass(frozen=True, slots=True)
class ProcessPayment:
    uow_factory: UnitOfWorkFactory
    gateway: PaymentGateway
    clock: Clock
    ids: IdGenerator
    max_retries: int = MAX_RETRIES

    async def execute(
        self, principal: Principal, order_id: str
    ) -> Result[PaymentResult, Error]:
        now = self.clock.now_iso()

        try:
            return await self._prepare_and_charge(principal, order_id, now)
        except (SerializationFailureError, ConflictError):
            return err(
                Error(
                    type="order_conflict",
                    message="Please retry the payment",
                )
            )

    async def _prepare_and_charge(
        self, principal: Principal, order_id: str, now: str
    ) -> Result[PaymentResult, Error]:
        async with self.uow_factory() as uow:
            order = await uow.orders.find_by_id(order_id)

            if order is None:
                return err(Error(type="order_not_found", message="Order not found"))

            if not can_act_for_customer(principal, order.customer_id):
                return err(forbidden())

            if order.status == PAID:
                existing = await uow.payments.find_by_order_id(order.id)

                if existing is not None and existing.status == "succeeded":
                    # A retried POST /pay is safe: the provider reference is
                    # the payment id, and we return the resolved payment.
                    return ok(PaymentResult(order=order, payment=existing))

                return err(
                    Error(
                        type="order_already_paid",
                        message="Order has already been paid",
                    )
                )

            transition = pay_order(order, now)

            if not transition.ok:
                return err(transition.error)

            payment = await uow.payments.find_by_order_id(order.id)

            if payment is None:
                created = create_payment(
                    id=f"pay_{self.ids.next_id()}",
                    order_id=order.id,
                    amount=order.total,
                    created_at=now,
                )

                if not created.ok:
                    return err(created.error)

                payment = created.value
                await uow.payments.save(payment)

            elif payment.status != PENDING:
                return err(
                    Error(
                        type="payment_already_resolved",
                        message="Payment has already been resolved",
                    )
                )

            await uow.commit()

        try:
            outcome = await self.gateway.charge(
                PaymentRequest(
                    amount_in_minor_units=payment.amount.amount_in_minor_units,
                    currency=payment.amount.currency,
                    reference=payment.id,
                    description=f"Order {order.id}",
                )
            )
        except Exception:
            logger.critical(
                "payment_provider_outcome_unknown",
                extra={"order_id": order.id, "payment_id": payment.id},
                exc_info=True,
            )
            return err(
                Error(
                    type="payment_requires_reconciliation",
                    message=(
                        "The payment outcome is unknown; support has been notified"
                    ),
                    details={"orderId": order.id},
                )
            )

        if outcome.declined:
            compensation = await self._compensate_decline(payment, order, outcome)

            if not compensation.ok:
                return err(compensation.error)

            return err(
                Error(
                    type="payment_declined",
                    message="Payment was declined",
                    details={"reason": outcome.decline_reason or "declined"},
                )
            )

        finalized = await self._finalize(
            order.id, payment.id, outcome.provider_reference
        )

        if not finalized.ok:
            return finalized

        return ok(PaymentResult(order=finalized.value[0], payment=finalized.value[1]))

    async def _compensate_decline(
        self, payment: Payment, order: Order, outcome: PaymentOutcome
    ) -> Result[None, Error]:
        try:
            return await self._compensate_decline_once(payment, order, outcome)
        except (SerializationFailureError, ConflictError):
            logger.critical(
                "payment_decline_compensation_failed",
                extra={"order_id": order.id, "payment_id": payment.id},
                exc_info=True,
            )
            return err(
                Error(
                    type="payment_decline_compensation_failed",
                    message=(
                        "Payment was declined but the order could not be "
                        "released; support has been notified"
                    ),
                    details={"orderId": order.id},
                )
            )

    async def _compensate_decline_once(
        self, payment: Payment, order: Order, outcome: PaymentOutcome
    ) -> Result[None, Error]:
        reason = outcome.decline_reason or "declined"
        now = self.clock.now_iso()

        async with self.uow_factory() as uow:
            current_payment = await uow.payments.find_by_id(payment.id)
            current_order = await uow.orders.find_by_id(order.id)

            if current_payment is None or current_order is None:
                return err(Error(type="order_not_found", message="Order not found"))

            failed = fail_payment(current_payment, reason, now)
            cancelled = cancel_order(current_order, now)

            if not failed.ok:
                return err(failed.error)

            if not cancelled.ok:
                return err(cancelled.error)

            released = await release_reserved_stock(uow, current_order, now)

            if not released.ok:
                return err(released.error)

            restored = await restore_cart_from_order(
                uow,
                customer_id=cancelled.value.customer_id,
                order=cancelled.value,
                now=now,
                ids=self.ids,
            )

            if not restored.ok:
                return err(restored.error)

            await uow.payments.save(failed.value)
            await uow.orders.save(cancelled.value)
            await stage_event(
                uow.outbox,
                order_cancelled(cancelled.value, now),
                message_id=self.ids.next_id(),
                now=now,
            )
            await stage_event(
                uow.outbox,
                payment_failed(failed.value, now),
                message_id=self.ids.next_id(),
                now=now,
            )
            await uow.commit()

        return ok(None)

    async def _finalize(
        self, order_id: str, payment_id: str, provider_reference: str
    ) -> Result[tuple[Order, Payment], Error]:
        for _ in range(self.max_retries):
            now = self.clock.now_iso()

            try:
                async with self.uow_factory() as uow:
                    order = await uow.orders.find_by_id(order_id)
                    payment = await uow.payments.find_by_id(payment_id)

                    if order is None or payment is None:
                        return err(
                            Error(
                                type="order_not_found",
                                message="Order not found",
                            )
                        )

                    paid = pay_order(order, now)
                    succeeded = succeed_payment(payment, provider_reference, now)

                    if not paid.ok:
                        return err(paid.error)

                    if not succeeded.ok:
                        return err(succeeded.error)

                    committed = await commit_reserved_stock(uow, paid.value, now)

                    if not committed.ok:
                        return err(committed.error)

                    await uow.orders.save(paid.value)
                    await uow.payments.save(succeeded.value)
                    await stage_event(
                        uow.outbox,
                        order_paid(paid.value, provider_reference, now),
                        message_id=self.ids.next_id(),
                        now=now,
                    )
                    await stage_event(
                        uow.outbox,
                        payment_succeeded(succeeded.value, now),
                        message_id=self.ids.next_id(),
                        now=now,
                    )
                    await uow.commit()

                    return ok((paid.value, succeeded.value))
            except SerializationFailureError:
                continue
            except Exception:
                logger.critical(
                    "payment_requires_reconciliation",
                    extra={
                        "order_id": order_id,
                        "provider_reference": provider_reference,
                    },
                    exc_info=True,
                )
                return err(
                    Error(
                        type="payment_requires_reconciliation",
                        message=(
                            "Payment was captured but the order could not be "
                            "finalised; support has been notified"
                        ),
                        details={"orderId": order_id},
                    )
                )

        return err(
            Error(
                type="payment_requires_reconciliation",
                message="Payment is being reconciled",
                details={"orderId": order_id},
            )
        )
