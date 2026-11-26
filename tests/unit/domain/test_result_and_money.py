from __future__ import annotations

import pytest
from app.domain.product.money import (
    add_money,
    create_money,
    format_money,
    money_from_dict,
    money_to_dict,
    multiply_money,
)
from app.domain.shared.errors import Error
from app.domain.shared.result import Err, Ok, err, is_err, is_ok, ok, unwrap


def test_ok_and_err_flags() -> None:
    assert Ok(1).ok is True
    assert Err(Error("x", "y")).ok is False
    assert is_ok(ok("value")) is True
    assert is_err(err(Error("x", "y"))) is True


def test_unwrap_requires_ok() -> None:
    assert unwrap(ok(42)) == 42

    with pytest.raises(ValueError):
        unwrap(err(Error("failed", "nope")))


def test_money_accepts_valid_minor_units() -> None:
    result = create_money(1500, " usd ")

    assert isinstance(result, Ok)
    assert result.value.amount_in_minor_units == 1500
    assert result.value.currency == "USD"
    assert format_money(result.value) == "15.00 USD"


@pytest.mark.parametrize("amount", [-1, 1.5, "10", True, 2**53])
def test_money_rejects_invalid_amounts(amount: object) -> None:
    assert isinstance(create_money(amount, "USD"), Err)


@pytest.mark.parametrize("currency", ["US", "USDD", "", 1, None])
def test_money_rejects_invalid_currency(currency: object) -> None:
    assert isinstance(create_money(100, currency), Err)


def test_money_adds_only_same_currency() -> None:
    usd = create_money(100, "USD")
    eur = create_money(100, "EUR")
    assert isinstance(usd, Ok) and isinstance(eur, Ok)

    assert add_money(usd.value, eur.value).error.type == "currency_mismatch"
    assert add_money(usd.value, usd.value).value.amount_in_minor_units == 200


def test_multiply_money_validates_quantity() -> None:
    money = create_money(250, "USD")
    assert isinstance(money, Ok)

    assert multiply_money(money.value, 4).value.amount_in_minor_units == 1000
    assert isinstance(multiply_money(money.value, -1), Err)
    assert isinstance(multiply_money(money.value, 2.5), Err)


def test_money_roundtrip() -> None:
    money = create_money(999, "gbp")
    assert isinstance(money, Ok)

    restored = money_from_dict(money_to_dict(money.value))
    assert isinstance(restored, Ok)
    assert restored.value == money.value
    assert isinstance(money_from_dict({"currency": "USD"}), Err)
