from __future__ import annotations

import httpx

from tests.support.harness import (
    bearer,
    create_product,
    http_client,
    make_test_container,
    register,
)


async def _registered(
    client: httpx.AsyncClient, email: str = "alice@example.com", name: str = "Alice"
) -> tuple[str, str]:
    response = await register(client, email=email, name=name)
    assert response.status_code == 201, response.text
    body = response.json()
    return body["accessToken"], body["customer"]["id"]


async def test_full_customer_journey() -> None:
    container = make_test_container()

    async with http_client(container) as client:
        token, customer_id = await _registered(client)
        admin_token, _ = await _registered(
            client, email="owner@example.com", name="Owner"
        )

        product = await create_product(
            client, admin_token, name="Mechanical keyboard", amount=12_999
        )
        assert product.status_code == 201, product.text
        product_id = product.json()["id"]
        assert product.json()["price"] == {
            "amountInMinorUnits": 12_999,
            "currency": "USD",
        }

        added = await client.post(
            f"/customers/{customer_id}/cart/items",
            headers=bearer(token),
            json={"productId": product_id, "quantity": 2},
        )
        assert added.status_code == 200, added.text
        assert added.json()["itemCount"] == 2
        assert added.json()["total"]["amountInMinorUnits"] == 25_998

        order = await client.post(
            "/orders",
            headers=bearer(token),
            json={"customerId": customer_id},
        )
        assert order.status_code == 201, order.text
        order_body = order.json()
        assert order_body["status"] == "pending_payment"
        assert order_body["total"]["amountInMinorUnits"] == 25_998

        paid = await client.post(
            f"/orders/{order_body['id']}/pay", headers=bearer(token)
        )
        assert paid.status_code == 200, paid.text
        assert paid.json()["status"] == "succeeded"
        assert paid.json()["providerReference"].startswith("inmem_")

        fetched = await client.get(f"/orders/{order_body['id']}", headers=bearer(token))
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "paid"

        me = await client.get("/auth/me", headers=bearer(token))
        assert me.status_code == 200
        assert me.json()["id"] == customer_id

        refreshed = await client.get(f"/products/{product_id}")
        assert refreshed.status_code == 200


async def test_checkout_replays_with_the_same_idempotency_key() -> None:
    container = make_test_container()

    async with http_client(container) as client:
        token, customer_id = await _registered(client)
        admin_token, _ = await _registered(
            client, email="owner@example.com", name="Owner"
        )
        product = await create_product(client, admin_token)
        product_id = product.json()["id"]

        await client.post(
            f"/customers/{customer_id}/cart/items",
            headers=bearer(token),
            json={"productId": product_id, "quantity": 1},
        )

        headers = {**bearer(token), "Idempotency-Key": "checkout-abc"}
        first = await client.post(
            "/checkout",
            headers=headers,
            json={"customerId": customer_id, "currency": "USD"},
        )
        assert first.status_code == 201, first.text
        first_body = first.json()
        assert first_body["replayed"] is False
        assert first_body["order"]["status"] == "paid"

        replay = await client.post(
            "/checkout",
            headers=headers,
            json={"customerId": customer_id, "currency": "USD"},
        )
        assert replay.status_code == 200, replay.text
        assert replay.json()["replayed"] is True
        assert replay.json()["order"]["id"] == first_body["order"]["id"]
        assert replay.json()["payment"]["id"] == first_body["payment"]["id"]

        missing = await client.post(
            "/checkout",
            headers=bearer(token),
            json={"customerId": customer_id, "currency": "USD"},
        )
        assert missing.status_code == 400
        assert missing.json()["error"]["type"] == "idempotency_key_required"


async def test_admin_route_rejects_customers_and_anonymous_requests() -> None:
    container = make_test_container()

    async with http_client(container) as client:
        token, _ = await _registered(client)

        forbidden = await create_product(client, token)
        assert forbidden.status_code == 403
        assert forbidden.json()["error"]["type"] == "forbidden"

        anonymous = await client.get("/auth/me")
        assert anonymous.status_code == 401
        assert anonymous.json()["error"]["type"] == "unauthorized"


async def test_cross_customer_access_is_forbidden() -> None:
    container = make_test_container()

    async with http_client(container) as client:
        alice_token, alice_id = await _registered(client)
        bob_token, _ = await _registered(client, email="bob@example.com", name="Bob")
        admin_token, _ = await _registered(
            client, email="owner@example.com", name="Owner"
        )
        product = await create_product(client, admin_token)
        cart = await client.post(
            f"/customers/{alice_id}/cart/items",
            headers=bearer(alice_token),
            json={"productId": product.json()["id"], "quantity": 1},
        )
        assert cart.status_code == 200

        order = await client.post(
            "/orders",
            headers=bearer(alice_token),
            json={"customerId": alice_id},
        )
        order_id = order.json()["id"]

        stolen = await client.get(f"/orders/{order_id}", headers=bearer(bob_token))
        assert stolen.status_code == 403

        stolen_cart = await client.get(
            f"/customers/{alice_id}/cart", headers=bearer(bob_token)
        )
        assert stolen_cart.status_code == 403


async def test_validation_is_strict() -> None:
    container = make_test_container()

    async with http_client(container) as client:
        bad = await client.post(
            "/auth/register",
            json={
                "email": "a@example.com",
                "name": "Alice",
                "password": "correct-horse-battery",
                "role": "admin",
            },
        )
        assert bad.status_code == 422
        assert bad.json()["error"]["type"] == "validation_error"

        unknown = await client.get("/products/does-not-exist")
        assert unknown.status_code == 404
        assert unknown.json()["error"]["type"] == "product_not_found"


async def test_rate_limit_returns_429_after_the_window_budget() -> None:
    container = make_test_container(
        settings_overrides={
            "rate_limit_max": 2,
            "rate_limit_window_seconds": 60,
        }
    )

    async with http_client(container) as client:
        first = await client.get("/products")
        second = await client.get("/products")
        third = await client.get("/products")

        assert first.status_code == 200
        assert second.status_code == 200
        assert third.status_code == 429
        assert third.headers["Retry-After"]
        assert third.json()["error"]["type"] == "rate_limited"


async def test_operational_endpoints_and_metrics() -> None:
    container = make_test_container()

    async with http_client(container) as client:
        assert (await client.get("/health")).json() == {"status": "ok"}

        ready = await client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"

        await client.get("/products")
        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text
        assert "outbox_pending_events" in metrics.text

        response = await client.get("/health")
        assert response.headers["X-Request-ID"]
        assert response.headers["X-Content-Type-Options"] == "nosniff"
