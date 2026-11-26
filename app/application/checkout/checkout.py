"""Checkout: reserve, persist, charge outside the transaction, then finalise."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import replace as dataclass_replace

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
from app.application.ports.idempotency_store import (
    IdempotencyLookup,
    IdempotencyStore,
)
from app.application.ports.payment_gateway import PaymentGateway, PaymentRequest
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.cart.cart import cart_total, clear_cart
from app.domain.inventory.inventory_item import reserve_stock
from app.domain.order.events import order_cancelled, order_created, order_paid
from app.domain.order.order import Order, cancel_order, create_order, pay_order
from app.domain.order.order_item import order_item_from_cart_item, order_item_to_dict
from app.domain.payment.events import (
    payment_failed,
    payment_succeeded,
)
from app.domain.payment.payment import (
    Payment,
    create_payment,
    fail_payment,
    succeed_payment,
)
from app.domain.product.money import Money
from app.domain.shared.errors import Error, forbidden
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]
logger = logging.getLogger(__name__)

MAX_DB_RETRIES = 3
CLAIM_OPERATION_TIMEOUT_SECONDS = 8.0


@dataclass(frozen=True, slots=True)
class CheckoutInput:
    customer_id: str
    currency: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class CheckoutResult:
    order: Order
    payment: Payment
    replayed: bool = False
    requires_confirmation: bool = False


@dataclass(frozen=True, slots=True)
class _Prepared:
    order: Order
    payment: Payment


@dataclass(frozen=True, slots=True)
class Checkout:
    uow_factory: UnitOfWorkFactory
    idempotency_store: IdempotencyStore
    gateway: PaymentGateway
    clock: Clock
    ids: IdGenerator
    operation_timeout_seconds: float = CLAIM_OPERATION_TIMEOUT_SECONDS
    max_db_retries: int = MAX_DB_RETRIES

    async def execute(
        self, principal: Principal, data: CheckoutInput
    ) -> Result[CheckoutResult, Error]:
        if not can_act_for_customer(principal, data.customer_id):
            return err(forbidden())

        if not data.idempotency_key.strip():
            return err(
                Error(
                    type="idempotency_key_required",
                    message="Idempotency-Key header is required",
                )
            )

        scope_key = f"{data.customer_id}:{data.idempotency_key.strip()}"
        fingerprint = (
            f"customer:{data.customer_id}|currency:{data.currency.strip().upper()}"
        )
        # The claim token is nondeterministic infrastructure input; the
        # application receives it through its IdGenerator port.
        claim = self.ids.next_id()
        state = await self.idempotency_store.begin(
            "checkout", scope_key, fingerprint, claim
        )

        if state.lookup is IdempotencyLookup.IN_PROGRESS:
            return err(
                Error(
                    type="checkout_in_progress",
                    message="This checkout is already being processed",
                )
            )

        if state.lookup is IdempotencyLookup.COMPLETED:
            if state.fingerprint is not None and state.fingerprint != fingerprint:
                return err(
                    Error(
                        type="idempotency_key_reused",
                        message="This idempotency key was used with different input",
                    )
                )

            replayed = self._parse(state.response_body)

            if replayed is None:
                return err(
                    Error(
                        type="checkout_state_corrupt",
                        message="The stored checkout result is unreadable",
                    )
                )

            return ok(dataclass_replace(replayed, replayed=True))

        task = asyncio.create_task(self._run(data))
        done, _ = await asyncio.wait({task}, timeout=self.operation_timeout_seconds)

        if not done:
            task.add_done_callback(_consume_exception)
            return err(
                Error(
                    type="checkout_timed_out",
                    message="Checkout is still processing; retry with the same key",
                )
            )

        try:
            result = task.result()
        except BaseException:
            await self.idempotency_store.release("checkout", scope_key, claim)
            raise

        if not result.ok:
            await self.idempotency_store.release("checkout", scope_key, claim)
            return result

        body = json.dumps(
            {
                "order": _order_payload(result.value.order),
                "payment": _payment_payload(result.value.payment),
                "requiresConfirmation": result.value.requires_confirmation,
            },
            separators=(",", ":"),
        )
        await self.idempotency_store.complete("checkout", scope_key, claim, body)

        return result

    async def _run(self, data: CheckoutInput) -> Result[CheckoutResult, Error]:
        prepared = await self._create_pending_order(data)

        if not prepared.ok:
            return prepared

        order, payment = prepared.value.order, prepared.value.payment

        try:
            outcome = await self.gateway.charge(
                PaymentRequest(
                    amount_in_minor_units=order.total.amount_in_minor_units,
                    currency=order.total.currency,
                    reference=payment.id,
                    description=f"Order {order.id}",
                )
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.critical(
                "payment_provider_outcome_unknown",
                extra={"order_id": order.id, "payment_id": payment.id},
                exc_info=True,
            )
            return ok(
                CheckoutResult(
                    order=order,
                    payment=payment,
                    requires_confirmation=True,
                )
            )

        if outcome.declined:
            compensation = await self._compensate_decline(
                order, payment, outcome.decline_reason or "declined"
            )

            if not compensation.ok:
                logger.critical(
                    "payment_declined_compensation_failed",
                    extra={"order_id": order.id, "payment_id": payment.id},
                )
                return err(compensation.error)

            return err(
                Error(
                    type="payment_declined",
                    message="Payment was declined",
                    details={"reason": outcome.decline_reason or "declined"},
                )
            )

        return await self._finalize(order, payment, outcome.provider_reference)

    async def _create_pending_order(
        self, data: CheckoutInput
    ) -> Result[_Prepared, Error]:
        now = self.clock.now_iso()

        for _ in range(self.max_db_retries):
            try:
                async with self.uow_factory() as uow:
                    cart = await uow.carts.find_by_customer_id(data.customer_id)

                    if cart is None or not cart.items:
                        return err(Error(type="cart_empty", message="Cart is empty"))

                    expected_currency = data.currency.strip().upper()
                    total = cart_total(cart)

                    if total is None or total.currency != expected_currency:
                        return err(
                            Error(
                                type="cart_currency_mismatch",
                                message=(
                                    f"Cart is priced in "
                                    f"{total.currency if total else 'unknown'}"
                                ),
                            )
                        )

                    items = []
                    reserved_total = Money(0, expected_currency)

                    for line in sorted(cart.items, key=lambda item: item.product_id):
                        product = await uow.products.find_by_id(line.product_id)

                        if product is None:
                            return err(
                                Error(
                                    type="product_not_found",
                                    message="Product not found",
                                    details={"productId": line.product_id},
                                )
                            )

                        if product.price != line.unit_price:
                            return err(
                                Error(
                                    type="cart_price_changed",
                                    message=(
                                        "A product price changed; refresh the cart"
                                    ),
                                    details={"productId": line.product_id},
                                )
                            )

                        inventory = await uow.inventory.find_by_product_id(
                            line.product_id
                        )

                        if inventory is None:
                            return err(
                                Error(
                                    type="product_not_found",
                                    message="Inventory record is missing",
                                    details={"productId": line.product_id},
                                )
                            )

                        reserved = reserve_stock(inventory, line.quantity, now)

                        if not reserved.ok:
                            return err(
                                Error(
                                    type=reserved.error.type,
                                    message=reserved.error.message,
                                    details={"productId": line.product_id},
                                )
                            )

                        await uow.inventory.save(reserved.value)
                        parsed = order_item_from_cart_item(line)

                        if not parsed.ok:
                            return err(parsed.error)

                        items.append(parsed.value)
                        reserved_total = Money(
                            reserved_total.amount_in_minor_units
                            + parsed.value.line_total.amount_in_minor_units,
                            expected_currency,
                        )

                    order = create_order(
                        id=f"ord_{self.ids.next_id()}",
                        customer_id=data.customer_id,
                        items=tuple(items),
                        created_at=now,
                    )

                    if not order.ok:
                        return err(order.error)

                    payment = create_payment(
                        id=f"pay_{self.ids.next_id()}",
                        order_id=order.value.id,
                        amount=order.value.total,
                        created_at=now,
                    )

                    if not payment.ok:
                        return err(payment.error)

                    if reserved_total != order.value.total:
                        return err(
                            Error(
                                type="order_total_mismatch",
                                message="Order total did not match the reserved items",
                            )
                        )

                    await uow.orders.save(order.value)
                    await uow.payments.save(payment.value)

                    if cart_total(cart) == order.value.total:
                        await uow.carts.save(clear_cart(cart, now))

                    await stage_event(
                        uow.outbox,
                        order_created(order.value, now),
                        message_id=self.ids.next_id(),
                        now=now,
                    )
                    await uow.commit()

                    return ok(_Prepared(order=order.value, payment=payment.value))
            except (SerializationFailureError, ConflictError):
                continue

        return err(
            Error(
                type="checkout_conflict",
                message="Checkout could not be serialised; retry",
            )
        )

    async def _compensate_decline(
        self, order: Order, payment: Payment, reason: str
    ) -> Result[None, Error]:
        for _ in range(self.max_db_retries):
            now = self.clock.now_iso()

            try:
                async with self.uow_factory() as uow:
                    current_order = await uow.orders.find_by_id(order.id)
                    current_payment = await uow.payments.find_by_id(payment.id)

                    if current_order is None or current_payment is None:
                        return err(
                            Error(
                                type="order_not_found",
                                message="Order not found",
                            )
                        )

                    failed = fail_payment(current_payment, reason, now)
                    cancelled = cancel_order(current_order, now)

                    if not failed.ok or not cancelled.ok:
                        return err(
                            Error(
                                type="order_already_paid",
                                message="Order changed while declining payment",
                            )
                        )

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
            except (SerializationFailureError, ConflictError):
                continue

        return err(
            Error(
                type="payment_decline_compensation_failed",
                message="Payment was declined but the order could not be released",
                details={"orderId": order.id},
            )
        )

    async def _finalize(
        self, order: Order, payment: Payment, provider_reference: str
    ) -> Result[CheckoutResult, Error]:
        for _ in range(self.max_db_retries):
            now = self.clock.now_iso()

            try:
                async with self.uow_factory() as uow:
                    current_order = await uow.orders.find_by_id(order.id)
                    current_payment = await uow.payments.find_by_id(payment.id)

                    if current_order is None or current_payment is None:
                        return err(
                            Error(
                                type="order_not_found",
                                message="Order not found",
                            )
                        )

                    paid = pay_order(current_order, now)
                    succeeded = succeed_payment(
                        current_payment, provider_reference, now
                    )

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

                    return ok(CheckoutResult(order=paid.value, payment=succeeded.value))
            except SerializationFailureError:
                continue
            except Exception:
                logger.critical(
                    "payment_requires_reconciliation",
                    extra={
                        "order_id": order.id,
                        "payment_id": payment.id,
                        "provider_reference": provider_reference,
                    },
                    exc_info=True,
                )
                return ok(
                    CheckoutResult(
                        order=order,
                        payment=payment,
                        requires_confirmation=True,
                    )
                )

        logger.critical(
            "checkout_requires_reconciliation",
            extra={"order_id": order.id, "payment_id": payment.id},
        )
        return ok(
            CheckoutResult(order=order, payment=payment, requires_confirmation=True)
        )

    @staticmethod
    def _parse(body: str | None) -> CheckoutResult | None:
        if body is None:
            return None

        try:
            data = json.loads(body)
            from app.domain.order.order import order_from_dict
            from app.domain.payment.payment import payment_from_dict

            order = order_from_dict(data["order"])
            payment = payment_from_dict(data["payment"])
        except (KeyError, TypeError, ValueError):
            return None

        if not order.ok or not payment.ok:
            return None

        return CheckoutResult(
            order=order.value,
            payment=payment.value,
            requires_confirmation=bool(data.get("requiresConfirmation", False)),
        )


def _consume_exception(task: asyncio.Task[object]) -> None:
    if not task.cancelled():
        task.exception()


def _order_payload(order: Order) -> dict[str, object]:
    return {
        "id": order.id,
        "customerId": order.customer_id,
        "items": [order_item_to_dict(item) for item in order.items],
        "total": {
            "amountInMinorUnits": order.total.amount_in_minor_units,
            "currency": order.total.currency,
        },
        "status": order.status,
        "createdAt": order.created_at,
        "updatedAt": order.updated_at,
        "paidAt": order.paid_at,
        "cancelledAt": order.cancelled_at,
    }


def _payment_payload(payment: Payment) -> dict[str, object]:
    return {
        "id": payment.id,
        "orderId": payment.order_id,
        "amount": {
            "amountInMinorUnits": payment.amount.amount_in_minor_units,
            "currency": payment.amount.currency,
        },
        "status": payment.status,
        "providerReference": payment.provider_reference,
        "failureReason": payment.failure_reason,
        "createdAt": payment.created_at,
        "updatedAt": payment.updated_at,
    }
