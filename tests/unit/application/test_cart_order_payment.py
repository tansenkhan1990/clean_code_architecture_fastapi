from __future__ import annotations

from dataclasses import dataclass

from app.application.auth.session import Principal, RegisterCustomerInput
from app.application.cart.add_cart_item import AddCartItemInput
from app.application.product.create_product import CreateProductInput
from app.domain.shared.result import Err, Ok
from app.main.container import Container

from tests.support.fakes import FakePaymentGateway
from tests.support.harness import cheap_hasher, make_test_container

PASSWORD = "correct-horse-battery"


@dataclass
class Fixture:
    container: Container
    principal: Principal
    product_id: str
    gateway: FakePaymentGateway


async def _fixture(quantity: int = 10) -> Fixture:
    gateway = FakePaymentGateway()
    container = make_test_container(password_hasher=cheap_hasher(), gateway=gateway)
    session = await container.register_customer.execute(
        RegisterCustomerInput(
            email="alice@example.com", name="Alice", password=PASSWORD
        )
    )
    assert isinstance(session, Ok)
    principal = Principal(
        customer_id=session.value.customer.id,
        role="customer",
        email=session.value.customer.email,
    )
    admin = Principal(customer_id="admin", role="admin", email="owner@example.com")
    product = await container.create_product.execute(
        admin,
        CreateProductInput(
            name="Keyboard",
            amount_in_minor_units=12_999,
            currency="USD",
            initial_quantity=quantity,
        ),
    )
    assert isinstance(product, Ok)
    return Fixture(container, principal, product.value.id, gateway)


def _stock(fixture: Fixture) -> tuple[int, int]:
    assert fixture.container.store is not None
    item = next(
        item
        for item in fixture.container.store.inventory.values()
        if item.product_id == fixture.product_id
    )
    return item.available, item.reserved


async def test_add_to_cart_merges_lines_and_enforces_ownership() -> None:
    fixture = await _fixture()
    cart = await fixture.container.add_cart_item.execute(
        fixture.principal,
        fixture.principal.customer_id,
        AddCartItemInput(product_id=fixture.product_id, quantity=2),
    )
    assert isinstance(cart, Ok)

    again = await fixture.container.add_cart_item.execute(
        fixture.principal,
        fixture.principal.customer_id,
        AddCartItemInput(product_id=fixture.product_id, quantity=1),
    )
    assert isinstance(again, Ok)
    assert again.value.items[0].quantity == 3

    other = Principal(customer_id="cus_other", role="customer", email="x@y.z")
    forbidden = await fixture.container.add_cart_item.execute(
        other,
        fixture.principal.customer_id,
        AddCartItemInput(product_id=fixture.product_id, quantity=1),
    )
    assert isinstance(forbidden, Err)
    assert forbidden.error.type == "forbidden"


async def test_create_order_reserves_stock_and_clears_cart() -> None:
    fixture = await _fixture()
    assert isinstance(
        await fixture.container.add_cart_item.execute(
            fixture.principal,
            fixture.principal.customer_id,
            AddCartItemInput(product_id=fixture.product_id, quantity=2),
        ),
        Ok,
    )

    order = await fixture.container.create_order.execute(
        fixture.principal, fixture.principal.customer_id
    )

    assert isinstance(order, Ok)
    assert order.value.total.amount_in_minor_units == 25_998
    assert order.value.status == "pending_payment"
    assert _stock(fixture) == (8, 2)

    cart = await fixture.container.get_cart.execute(
        fixture.principal, fixture.principal.customer_id
    )
    assert isinstance(cart, Ok)
    assert cart.value.items == ()


async def test_order_fails_when_stock_is_insufficient() -> None:
    fixture = await _fixture(quantity=1)
    assert isinstance(
        await fixture.container.add_cart_item.execute(
            fixture.principal,
            fixture.principal.customer_id,
            AddCartItemInput(product_id=fixture.product_id, quantity=2),
        ),
        Ok,
    )

    order = await fixture.container.create_order.execute(
        fixture.principal, fixture.principal.customer_id
    )

    assert isinstance(order, Err)
    assert order.error.type == "insufficient_stock"
    assert _stock(fixture) == (1, 0)


async def test_cancel_order_releases_reservation_and_is_idempotent_error() -> None:
    fixture = await _fixture()
    assert isinstance(
        await fixture.container.add_cart_item.execute(
            fixture.principal,
            fixture.principal.customer_id,
            AddCartItemInput(product_id=fixture.product_id, quantity=2),
        ),
        Ok,
    )
    order = await fixture.container.create_order.execute(
        fixture.principal, fixture.principal.customer_id
    )
    assert isinstance(order, Ok)

    cancelled = await fixture.container.cancel_order.execute(
        fixture.principal, order.value.id
    )
    assert isinstance(cancelled, Ok)
    assert cancelled.value.status == "cancelled"
    assert _stock(fixture) == (10, 0)

    second = await fixture.container.cancel_order.execute(
        fixture.principal, order.value.id
    )
    assert isinstance(second, Err)
    assert second.error.type == "order_cancelled"


async def test_pay_order_commits_reservation() -> None:
    fixture = await _fixture()
    assert isinstance(
        await fixture.container.add_cart_item.execute(
            fixture.principal,
            fixture.principal.customer_id,
            AddCartItemInput(product_id=fixture.product_id, quantity=2),
        ),
        Ok,
    )
    order = await fixture.container.create_order.execute(
        fixture.principal, fixture.principal.customer_id
    )
    assert isinstance(order, Ok)

    paid = await fixture.container.process_payment.execute(
        fixture.principal, order.value.id
    )

    assert isinstance(paid, Ok)
    assert paid.value.order.status == "paid"
    assert paid.value.payment.status == "succeeded"
    assert _stock(fixture) == (8, 0)
    assert len(fixture.gateway.calls) == 1

    again = await fixture.container.process_payment.execute(
        fixture.principal, order.value.id
    )
    assert isinstance(again, Ok)
    assert again.value.payment.id == paid.value.payment.id
    assert len(fixture.gateway.calls) == 1


async def test_declined_payment_cancels_releases_and_restores_cart() -> None:
    fixture = await _fixture()
    fixture.gateway.decline_all = True
    assert isinstance(
        await fixture.container.add_cart_item.execute(
            fixture.principal,
            fixture.principal.customer_id,
            AddCartItemInput(product_id=fixture.product_id, quantity=2),
        ),
        Ok,
    )
    order = await fixture.container.create_order.execute(
        fixture.principal, fixture.principal.customer_id
    )
    assert isinstance(order, Ok)

    declined = await fixture.container.process_payment.execute(
        fixture.principal, order.value.id
    )

    assert isinstance(declined, Err)
    assert declined.error.type == "payment_declined"
    assert _stock(fixture) == (10, 0)

    cart = await fixture.container.get_cart.execute(
        fixture.principal, fixture.principal.customer_id
    )
    assert isinstance(cart, Ok)
    assert cart.value.items[0].quantity == 2

    assert fixture.container.store is not None
    events = {record.name for record in fixture.container.store.outbox.values()}
    assert {"order.created", "order.cancelled", "payment.failed"} <= events


async def test_reading_someone_elses_order_is_forbidden() -> None:
    fixture = await _fixture()
    assert isinstance(
        await fixture.container.add_cart_item.execute(
            fixture.principal,
            fixture.principal.customer_id,
            AddCartItemInput(product_id=fixture.product_id, quantity=1),
        ),
        Ok,
    )
    order = await fixture.container.create_order.execute(
        fixture.principal, fixture.principal.customer_id
    )
    assert isinstance(order, Ok)

    other = Principal(customer_id="cus_other", role="customer", email="x@y.z")
    result = await fixture.container.get_order.execute(other, order.value.id)

    assert isinstance(result, Err)
    assert result.error.type == "forbidden"
