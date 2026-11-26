"""Integration proof: SERIALIZABLE checkout, row locks, migrations, outbox.

Runs against TEST_DATABASE_URL when provided (CI), otherwise starts
PostgreSQL with Testcontainers. Skips cleanly when Docker is unavailable.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.application.auth.session import Principal, RegisterCustomerInput
from app.application.cart.add_cart_item import AddCartItemInput
from app.application.checkout.checkout import CheckoutInput
from app.application.product.create_product import CreateProductInput
from app.domain.shared.result import Ok
from app.infrastructure.config.settings import Settings
from app.main.container import build_container
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.support.fakes import TEST_JWT_SECRET, CollectingPublisher
from tests.support.harness import cheap_hasher

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="module")
def database_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL")

    if url:
        yield url
        return

    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError:
        pytest.skip("testcontainers is not installed")

    try:
        postgres = PostgresContainer("postgres:16-alpine")
        postgres.start()
    except Exception as exc:  # docker not running
        pytest.skip(f"PostgreSQL container unavailable: {exc}")

    try:
        yield postgres.get_connection_url().replace(
            "postgresql+psycopg2", "postgresql+asyncpg"
        )
    finally:
        postgres.stop()


def _run_migrations(database_url: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr


@pytest.fixture()
def migrated_database(database_url: str) -> Iterator[str]:
    _run_migrations(database_url)
    asyncio.run(_truncate(database_url))
    yield database_url


async def _truncate(url: str) -> None:
    engine = create_async_engine(url)

    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE payments, order_items, orders, cart_items, carts, "
                "inventory_items, products, accounts, customers, "
                "outbox_messages, inbox_messages CASCADE"
            )
        )

    await engine.dispose()


def _settings(url: str) -> Settings:
    return Settings(
        node_env="test",
        jwt_secret=TEST_JWT_SECRET,
        database_url=url,
        rate_limit_max=10_000,
        auth_rate_limit_max=10_000,
        bootstrap_admin_emails="owner@example.com",
    )


@pytest.mark.integration
async def test_migrations_reach_head(migrated_database: str) -> None:
    engine = create_async_engine(migrated_database)

    async with engine.connect() as connection:
        revision = await connection.scalar(
            text("SELECT version_num FROM alembic_version")
        )
        tables = await connection.scalar(
            text(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema = 'public'"
            )
        )

    await engine.dispose()

    assert revision == "0002_messaging"
    assert tables >= 10


@pytest.mark.integration
async def test_concurrent_checkout_sells_the_last_unit_once(
    migrated_database: str,
) -> None:
    publisher = CollectingPublisher()
    container = build_container(
        _settings(migrated_database),
        password_hasher=cheap_hasher(),
        publisher=publisher,
    )

    first = await container.register_customer.execute(
        RegisterCustomerInput(
            email="alice@example.com", name="Alice", password=PASSWORD
        )
    )
    second = await container.register_customer.execute(
        RegisterCustomerInput(email="bob@example.com", name="Bob", password=PASSWORD)
    )
    admin = await container.register_customer.execute(
        RegisterCustomerInput(
            email="owner@example.com", name="Owner", password=PASSWORD
        )
    )
    assert isinstance(first, Ok) and isinstance(second, Ok) and isinstance(admin, Ok)

    admin_principal = Principal(
        customer_id=admin.value.customer.id,
        role="admin",
        email="owner@example.com",
    )
    product = await container.create_product.execute(
        admin_principal,
        CreateProductInput(
            name="Last unit",
            amount_in_minor_units=4_999,
            currency="USD",
            initial_quantity=1,
        ),
    )
    assert isinstance(product, Ok)
    product_id = product.value.id

    alice = Principal(
        customer_id=first.value.customer.id,
        role="customer",
        email="alice@example.com",
    )
    bob = Principal(
        customer_id=second.value.customer.id,
        role="customer",
        email="bob@example.com",
    )

    for principal in (alice, bob):
        cart = await container.add_cart_item.execute(
            principal,
            principal.customer_id,
            AddCartItemInput(product_id=product_id, quantity=1),
        )
        assert isinstance(cart, Ok)

    results = await asyncio.gather(
        container.checkout.execute(
            alice,
            CheckoutInput(
                customer_id=alice.customer_id,
                currency="USD",
                idempotency_key="alice-key",
            ),
        ),
        container.checkout.execute(
            bob,
            CheckoutInput(
                customer_id=bob.customer_id,
                currency="USD",
                idempotency_key="bob-key",
            ),
        ),
    )

    successes = [result for result in results if isinstance(result, Ok)]
    failures = [result for result in results if not isinstance(result, Ok)]

    assert len(successes) == 1
    assert len(failures) == 1
    assert failures[0].error.type in {"insufficient_stock", "checkout_conflict"}

    engine = create_async_engine(migrated_database)

    async with engine.connect() as connection:
        available, reserved = (
            await connection.execute(
                text(
                    "SELECT available, reserved FROM inventory_items "
                    "WHERE product_id = :product_id"
                ),
                {"product_id": product_id},
            )
        ).one()
        orders = await connection.scalar(text("SELECT count(*) FROM orders"))
        paid = await connection.scalar(
            text("SELECT count(*) FROM orders WHERE status = 'paid'")
        )
        unpublished = await connection.scalar(
            text("SELECT count(*) FROM outbox_messages WHERE published_at IS NULL")
        )

    assert (available, reserved) == (0, 0)
    assert orders == 1
    assert paid == 1
    assert unpublished >= 3  # order.created, order.paid, payment.succeeded

    dispatch = await container.outbox_dispatcher.execute()
    assert dispatch.published >= 3
    assert len(publisher.published) >= 3

    async with engine.connect() as connection:
        still_pending = await connection.scalar(
            text("SELECT count(*) FROM outbox_messages WHERE published_at IS NULL")
        )

    assert still_pending == 0
    await engine.dispose()
    await container.close()
