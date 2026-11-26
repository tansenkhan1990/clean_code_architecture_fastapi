from __future__ import annotations

from dataclasses import replace

from app.domain.cart.cart import (
    add_item,
    cart_from_dict,
    cart_to_dict,
    cart_total,
    create_cart,
    remove_item,
)
from app.domain.cart.cart_item import MAX_ITEM_QUANTITY
from app.domain.inventory.inventory_item import (
    check_availability,
    commit_reservation,
    create_inventory_item,
    release_stock,
    reserve_stock,
)
from app.domain.product.money import create_money
from app.domain.shared.result import Err, Ok

NOW = "2026-01-01T00:00:00.000Z"


def _money(amount: int = 1000, currency: str = "USD"):
    result = create_money(amount, currency)
    assert isinstance(result, Ok)
    return result.value


def _inventory(quantity: int = 5):
    result = create_inventory_item(
        id="inv_1", product_id="prd_1", quantity=quantity, updated_at=NOW
    )
    assert isinstance(result, Ok)
    return result.value


def test_reserve_release_commit_flow() -> None:
    item = _inventory(5)

    assert check_availability(item, 5).value is True
    assert check_availability(item, 6).error.type == "insufficient_stock"

    reserved = reserve_stock(item, 3, NOW)
    assert isinstance(reserved, Ok)
    assert (reserved.value.available, reserved.value.reserved) == (2, 3)

    released = release_stock(reserved.value, 1, NOW)
    assert released.value.available == 3
    assert released.value.reserved == 2

    committed = commit_reservation(reserved.value, 2, NOW)
    assert committed.value.available == 2
    assert committed.value.reserved == 1


def test_inventory_rejects_invalid_transitions() -> None:
    item = _inventory(1)
    assert isinstance(item, object)

    assert reserve_stock(item, 0, NOW).error.type == "invalid_quantity"
    assert reserve_stock(item, 2, NOW).error.type == "insufficient_stock"
    assert release_stock(item, 1, NOW).error.type == "invalid_quantity"
    assert commit_reservation(item, 1, NOW).error.type == "invalid_quantity"
    assert isinstance(
        create_inventory_item(id="inv", product_id="p", quantity=-1, updated_at=NOW),
        Err,
    )


def _cart():
    return create_cart(id="cart_1", customer_id="cus_1", created_at=NOW)


def test_add_merge_and_remove_cart_items() -> None:
    cart = _cart()

    added = add_item(
        cart, product_id="prd_1", quantity=2, unit_price=_money(), added_at=NOW
    )
    assert isinstance(added, Ok)
    assert added.value.items[0].quantity == 2
    assert cart_total(added.value).amount_in_minor_units == 2000

    merged = add_item(
        added.value,
        product_id="prd_1",
        quantity=1,
        unit_price=_money(),
        added_at=NOW,
    )
    assert merged.value.items[0].quantity == 3

    overflow = add_item(
        merged.value,
        product_id="prd_1",
        quantity=MAX_ITEM_QUANTITY,
        unit_price=_money(),
        added_at=NOW,
    )
    assert isinstance(overflow, Err)
    assert overflow.error.type == "invalid_cart_quantity"

    removed = remove_item(merged.value, "prd_1", NOW)
    assert isinstance(removed, Ok)
    assert removed.value.items == ()
    assert isinstance(remove_item(merged.value, "other", NOW), Err)


def test_cart_rejects_currency_mismatch_and_bad_quantity() -> None:
    cart = _cart()
    added = add_item(
        cart, product_id="prd_1", quantity=1, unit_price=_money(), added_at=NOW
    )
    assert isinstance(added, Ok)

    mismatch = add_item(
        added.value,
        product_id="prd_2",
        quantity=1,
        unit_price=_money(currency="EUR"),
        added_at=NOW,
    )
    assert mismatch.error.type == "cart_currency_mismatch"

    assert isinstance(
        add_item(
            cart,
            product_id="prd_1",
            quantity=0,
            unit_price=_money(),
            added_at=NOW,
        ),
        Err,
    )


def test_cart_roundtrip() -> None:
    cart = add_item(
        _cart(), product_id="prd_1", quantity=2, unit_price=_money(), added_at=NOW
    )
    assert isinstance(cart, Ok)

    restored = cart_from_dict(cart_to_dict(cart.value))
    assert isinstance(restored, Ok)
    assert restored.value == cart.value

    broken = replace(cart.value, items=())
    assert cart_total(broken) is None
