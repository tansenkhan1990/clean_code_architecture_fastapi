"""Composition helpers for HTTP tests: in-memory storage, cheap Argon2."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from app.infrastructure.auth.password_hasher import Argon2PasswordHasher
from app.infrastructure.config.settings import Settings
from app.infrastructure.http.app import create_http_app
from app.main.container import Container, build_container

from tests.support.fakes import TEST_JWT_SECRET


def test_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "node_env": "test",
        "jwt_secret": TEST_JWT_SECRET,
        "rate_limit_max": 10_000,
        "auth_rate_limit_max": 10_000,
        "log_json": False,
        "bootstrap_admin_emails": "owner@example.com",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def cheap_hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(time_cost=1, memory_cost=8_192, parallelism=1)


def make_test_container(
    *, settings_overrides: dict[str, Any] | None = None, **overrides: Any
) -> Container:
    overrides.setdefault("password_hasher", cheap_hasher())
    return build_container(test_settings(**(settings_overrides or {})), **overrides)


@asynccontextmanager
async def http_client(container: Container) -> AsyncIterator[httpx.AsyncClient]:
    app = create_http_app(container)
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        yield client

    await container.close()


async def register(
    client: httpx.AsyncClient,
    *,
    email: str = "alice@example.com",
    name: str = "Alice",
    password: str = "correct-horse-battery",
) -> httpx.Response:
    return await client.post(
        "/auth/register",
        json={"email": email, "name": name, "password": password},
    )


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def login(
    client: httpx.AsyncClient,
    *,
    email: str = "alice@example.com",
    password: str = "correct-horse-battery",
) -> httpx.Response:
    return await client.post("/auth/login", json={"email": email, "password": password})


async def create_product(
    client: httpx.AsyncClient,
    token: str,
    *,
    name: str = "Mechanical keyboard",
    amount: int = 12_999,
    currency: str = "USD",
    quantity: int = 10,
) -> httpx.Response:
    return await client.post(
        "/products",
        headers=bearer(token),
        json={
            "name": name,
            "amountInMinorUnits": amount,
            "currency": currency,
            "initialQuantity": quantity,
        },
    )
