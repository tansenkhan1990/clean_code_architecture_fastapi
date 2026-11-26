from __future__ import annotations

from app.domain.order.order import (
    cancel_order,
    create_order,
    order_from_dict,
    order_to_dict,
    pay_order,
)
from app.domain.order.order_item import create_order_item
from app.domain.order.order_status import CANCELLED, PAID, PENDING_PAYMENT
from app.domain.payment.payment import (
    create_payment,
    fail_payment,
    payment_from_dict,
    payment_to_dict,
    succeed_payment,
)
from app.domain.product.money import create_money
from app.domain.shared.result import Err, Ok

NOW = "2026-01-01T00:00:00.000Z"


def _money(amount: int = 1000):
    result = create_money(amount, "USD")
    assert isinstance(result, Ok)
    return result.value


def _order():
    item = create_order_item(product_id="prd_1", quantity=2, unit_price=_money())
    assert isinstance(item, Ok)
    order = create_order(
        id="ord_1", customer_id="cus_1", items=(item.value,), created_at=NOW
    )
    assert isinstance(order, Ok)
    return order.value


def test_order_total_is_derived() -> None:
    order = _order()
    assert order.total.amount_in_minor_units == 2000
    assert order.status == PENDING_PAYMENT


def test_order_rejects_empty_and_mixed_currency() -> None:
    assert isinstance(
        create_order(id="o", customer_id="c", items=(), created_at=NOW), Err
    )

    usd = create_order_item(product_id="a", quantity=1, unit_price=_money(100))
    eur = create_order_item(product_id="b", quantity=1, unit_price=_money(100))
    assert isinstance(usd, Ok) and isinstance(eur, Ok)
    eur_price = create_money(100, "EUR")
    assert isinstance(eur_price, Ok)
    eur_item = create_order_item(product_id="b", quantity=1, unit_price=eur_price.value)
    assert isinstance(eur_item, Ok)

    result = create_order(
        id="o",
        customer_id="c",
        items=(usd.value, eur_item.value),
        created_at=NOW,
    )
    assert isinstance(result, Err)
    assert result.error.type == "invalid_order_item"


def test_order_paid_and_cancelled_are_terminal() -> None:
    order = _order()

    paid = pay_order(order, NOW)
    assert isinstance(paid, Ok)
    assert paid.value.status == PAID
    assert pay_order(paid.value, NOW).error.type == "order_already_paid"
    assert cancel_order(paid.value, NOW).error.type == "order_already_paid"

    cancelled = cancel_order(order, NOW)
    assert isinstance(cancelled, Ok)
    assert cancelled.value.status == CANCELLED
    assert pay_order(cancelled.value, NOW).error.type == "order_cancelled"
    assert cancel_order(cancelled.value, NOW).error.type == "order_cancelled"


def test_order_roundtrip() -> None:
    order = _order()
    restored = order_from_dict(order_to_dict(order))
    assert isinstance(restored, Ok)
    assert restored.value == order

    assert isinstance(
        order_from_dict({"items": [], "total": {"currency": "USD"}, "status": "paid"}),
        Err,
    )


def test_payment_lifecycle() -> None:
    payment = create_payment(
        id="pay_1", order_id="ord_1", amount=_money(2000), created_at=NOW
    )
    assert isinstance(payment, Ok)

    succeeded = succeed_payment(payment.value, "provider_ref", NOW)
    assert isinstance(succeeded, Ok)
    assert succeeded.value.status == "succeeded"
    assert succeed_payment(succeeded.value, "again", NOW).error.type == (
        "payment_already_resolved"
    )

    failed = fail_payment(payment.value, "declined", NOW)
    assert isinstance(failed, Ok)
    assert failed.value.status == "failed"
    assert failed.value.failure_reason == "declined"


def test_payment_rejects_zero_amount_and_roundtrips() -> None:
    zero = create_money(0, "USD")
    assert isinstance(zero, Ok)
    assert isinstance(
        create_payment(id="pay", order_id="ord", amount=zero.value, created_at=NOW),
        Err,
    )

    payment = create_payment(
        id="pay_1", order_id="ord_1", amount=_money(500), created_at=NOW
    )
    assert isinstance(payment, Ok)
    restored = payment_from_dict(payment_to_dict(payment.value))
    assert isinstance(restored, Ok)
    assert restored.value == payment.value
