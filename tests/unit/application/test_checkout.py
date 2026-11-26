from __future__ import annotations

from dataclasses import dataclass

from app.application.auth.session import Principal, RegisterCustomerInput
from app.application.cart.add_cart_item import AddCartItemInput
from app.application.checkout.checkout import CheckoutInput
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

    def checkout(self, key: str = "checkout-key-1", currency: str = "USD"):
        return self.container.checkout.execute(
            self.principal,
            CheckoutInput(
                customer_id=self.principal.customer_id,
                currency=currency,
                idempotency_key=key,
            ),
        )


async def _fixture(
    gateway: FakePaymentGateway | None = None, stock: int = 10
) -> Fixture:
    gateway = gateway or FakePaymentGateway()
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
            initial_quantity=stock,
        ),
    )
    assert isinstance(product, Ok)
    cart = await container.add_cart_item.execute(
        principal,
        principal.customer_id,
        AddCartItemInput(product_id=product.value.id, quantity=2),
    )
    assert isinstance(cart, Ok)
    return Fixture(container, principal, product.value.id, gateway)


def _stock(fixture: Fixture) -> tuple[int, int]:
    assert fixture.container.store is not None
    item = next(
        item
        for item in fixture.container.store.inventory.values()
        if item.product_id == fixture.product_id
    )
    return item.available, item.reserved


async def _order(fixture: Fixture, order_id: str):
    async with fixture.container.uow_factory() as uow:
        return await uow.orders.find_by_id(order_id)


async def _payment(fixture: Fixture, order_id: str):
    async with fixture.container.uow_factory() as uow:
        return await uow.payments.find_by_order_id(order_id)


async def test_checkout_succeeds_and_commits_reservation() -> None:
    fixture = await _fixture()

    result = await fixture.checkout()

    assert isinstance(result, Ok)
    assert result.value.order.status == "paid"
    assert result.value.payment.status == "succeeded"
    assert result.value.replayed is False
    assert result.value.requires_confirmation is False
    assert _stock(fixture) == (8, 0)
    assert len(fixture.gateway.calls) == 1

    cart = await fixture.container.get_cart.execute(
        fixture.principal, fixture.principal.customer_id
    )
    assert isinstance(cart, Ok)
    assert cart.value.items == ()


async def test_replay_returns_the_same_result_without_charging_again() -> None:
    fixture = await _fixture()
    first = await fixture.checkout()
    assert isinstance(first, Ok)

    second = await fixture.checkout()

    assert isinstance(second, Ok)
    assert second.value.replayed is True
    assert second.value.order.id == first.value.order.id
    assert second.value.payment.id == first.value.payment.id
    assert len(fixture.gateway.calls) == 1
    assert _stock(fixture) == (8, 0)


async def test_same_key_with_different_input_is_rejected() -> None:
    fixture = await _fixture()
    assert isinstance(await fixture.checkout(), Ok)

    reused = await fixture.checkout(currency="EUR")

    assert isinstance(reused, Err)
    assert reused.error.type == "idempotency_key_reused"
    assert len(fixture.gateway.calls) == 1


async def test_missing_idempotency_key_is_rejected_before_side_effects() -> None:
    fixture = await _fixture()

    result = await fixture.checkout(key="   ")

    assert isinstance(result, Err)
    assert result.error.type == "idempotency_key_required"
    assert _stock(fixture) == (10, 0)


async def test_decline_cancels_order_releases_stock_and_reports_reason() -> None:
    gateway = FakePaymentGateway(decline_all=True)
    fixture = await _fixture(gateway=gateway)

    result = await fixture.checkout()

    assert isinstance(result, Err)
    assert result.error.type == "payment_declined"
    assert result.error.details["reason"] == "card_declined"
    assert _stock(fixture) == (10, 0)

    # The claim was released, so the same key can be retried.
    retry = await fixture.checkout()
    assert isinstance(retry, Err)
    assert retry.error.type == "payment_declined"
    assert len(gateway.calls) == 2


async def test_decline_persists_terminal_states_and_events() -> None:
    gateway = FakePaymentGateway(decline_all=True)
    fixture = await _fixture(gateway=gateway)

    await fixture.checkout()

    assert fixture.container.store is not None
    order = next(iter(fixture.container.store.orders.values()))
    payment = next(iter(fixture.container.store.payments.values()))
    events = {record.name for record in fixture.container.store.outbox.values()}

    assert order.status == "cancelled"
    assert payment.status == "failed"
    assert {"order.created", "order.cancelled", "payment.failed"} <= events


async def test_unknown_outcome_requires_confirmation() -> None:
    gateway = FakePaymentGateway(failure=RuntimeError("provider timeout"))
    fixture = await _fixture(gateway=gateway)

    first = await fixture.checkout()

    assert isinstance(first, Ok)
    assert first.value.requires_confirmation is True
    assert first.value.order.status == "pending_payment"
    assert first.value.payment.status == "pending"
    assert _stock(fixture) == (8, 2)
    assert len(gateway.calls) == 1

    replay = await fixture.checkout()

    assert isinstance(replay, Ok)
    assert replay.value.replayed is True
    assert replay.value.requires_confirmation is True
    assert len(gateway.calls) == 1
    assert _stock(fixture) == (8, 2)


async def test_checkout_refuses_insufficient_stock() -> None:
    fixture = await _fixture(stock=1)
    # The cart was allowed to hold 2 units; checkout must refuse them.
    result = await fixture.checkout()

    assert isinstance(result, Err)
    assert result.error.type == "insufficient_stock"
    assert _stock(fixture) == (1, 0)


async def test_checkout_is_forbidden_for_another_customer() -> None:
    fixture = await _fixture()
    other = Principal(customer_id="cus_other", role="customer", email="x@y.z")

    result = await fixture.container.checkout.execute(
        other,
        CheckoutInput(
            customer_id=fixture.principal.customer_id,
            currency="USD",
            idempotency_key="key",
        ),
    )

    assert isinstance(result, Err)
    assert result.error.type == "forbidden"
