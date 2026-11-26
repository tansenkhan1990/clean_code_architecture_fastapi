from __future__ import annotations

from app.domain.auth.account import create_account, validate_password
from app.domain.auth.role import ADMIN, CUSTOMER
from app.domain.customer.customer import create_customer, rename_customer
from app.domain.product.money import create_money
from app.domain.product.product import (
    create_product,
    product_from_dict,
    product_to_dict,
)
from app.domain.shared.result import Err, Ok

NOW = "2026-01-01T00:00:00.000Z"


def test_customer_normalises_email_and_name() -> None:
    result = create_customer(
        id="cus_1",
        email="  Alice@Example.COM ",
        name="  Alice  ",
        created_at="2026-01-01T00:00:00.000Z",
    )

    assert isinstance(result, Ok)
    assert result.value.email == "alice@example.com"
    assert result.value.name == "Alice"


def test_customer_rejects_bad_email_and_name() -> None:
    assert isinstance(
        create_customer(id="cus_1", email="nope", name="Alice", created_at=NOW),
        Err,
    )
    assert isinstance(
        create_customer(id="cus_1", email="a@example.com", name="  ", created_at=NOW),
        Err,
    )


def test_customer_rename() -> None:
    customer = create_customer(
        id="cus_1",
        email="a@example.com",
        name="Alice",
        created_at="2026-01-01T00:00:00.000Z",
    )
    assert isinstance(customer, Ok)

    renamed = rename_customer(customer.value, "Alicia", "2026-01-02T00:00:00.000Z")
    assert isinstance(renamed, Ok)
    assert renamed.value.name == "Alicia"
    assert isinstance(rename_customer(customer.value, "   ", "x"), Err)


def test_product_validates_name_and_price() -> None:
    price = create_money(1000, "USD")
    assert isinstance(price, Ok)

    assert isinstance(
        create_product(
            id="prd_1",
            name="Keyboard",
            price=price.value,
            created_at="2026-01-01T00:00:00.000Z",
        ),
        Ok,
    )
    assert isinstance(
        create_product(
            id="prd_1",
            name="",
            price=price.value,
            created_at="2026-01-01T00:00:00.000Z",
        ),
        Err,
    )

    zero_price = create_money(0, "USD")
    assert isinstance(zero_price, Ok)
    assert isinstance(
        create_product(
            id="prd_1",
            name="Free",
            price=zero_price.value,
            created_at="2026-01-01T00:00:00.000Z",
        ),
        Err,
    )


def test_product_roundtrip() -> None:
    price = create_money(1234, "USD")
    assert isinstance(price, Ok)
    product = create_product(
        id="prd_1",
        name="Keyboard",
        price=price.value,
        created_at="2026-01-01T00:00:00.000Z",
    )
    assert isinstance(product, Ok)

    restored = product_from_dict(product_to_dict(product.value))
    assert isinstance(restored, Ok)
    assert restored.value == product.value


def test_password_policy() -> None:
    assert isinstance(validate_password("short"), Err)
    assert isinstance(validate_password("x" * 129), Err)
    assert isinstance(validate_password("correct-horse-battery"), Ok)


def test_account_requires_hash_and_known_role() -> None:
    assert isinstance(
        create_account(
            customer_id="cus_1",
            password_hash="hash",
            role=CUSTOMER,
            created_at="2026-01-01T00:00:00.000Z",
        ),
        Ok,
    )
    assert isinstance(
        create_account(
            customer_id="cus_1",
            password_hash="",
            role=CUSTOMER,
            created_at="2026-01-01T00:00:00.000Z",
        ),
        Err,
    )
    assert isinstance(
        create_account(
            customer_id="cus_1",
            password_hash="hash",
            role="superuser",
            created_at="2026-01-01T00:00:00.000Z",
        ),
        Err,
    )
    assert ADMIN == "admin"
