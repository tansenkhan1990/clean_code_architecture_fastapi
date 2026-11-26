from __future__ import annotations

from app.application.auth.session import (
    LoginInput,
    RegisterCustomerInput,
    TokenInput,
)
from app.domain.shared.result import Err, Ok
from app.infrastructure.auth.password_hasher import Argon2PasswordHasher

from tests.support.harness import cheap_hasher, make_test_container


class SpyHasher:
    def __init__(self) -> None:
        self.inner = cheap_hasher()
        self.dummy_calls = 0

    async def hash(self, password: str) -> str:
        return await self.inner.hash(password)

    async def verify(self, password: str, password_hash: str) -> bool:
        return await self.inner.verify(password, password_hash)

    async def dummy_verify(self) -> None:
        self.dummy_calls += 1
        await self.inner.dummy_verify()


def _input(
    email: str = "alice@example.com", password: str = "correct-horse-battery"
) -> RegisterCustomerInput:
    return RegisterCustomerInput(email=email, name="Alice", password=password)


async def test_register_returns_working_token_and_normalises_email() -> None:
    container = make_test_container()

    result = await container.register_customer.execute(_input("  Alice@Example.COM "))

    assert isinstance(result, Ok)
    assert result.value.customer.email == "alice@example.com"
    principal = container.authenticate_token.execute(
        TokenInput(token=result.value.access_token)
    )
    assert isinstance(principal, Ok)
    assert principal.value.customer_id == result.value.customer.id
    assert principal.value.role == "customer"


async def test_bootstrap_email_becomes_admin() -> None:
    container = make_test_container()

    result = await container.register_customer.execute(_input("owner@example.com"))

    assert isinstance(result, Ok)
    assert result.value.customer.email == "owner@example.com"

    async with container.uow_factory() as uow:
        account = await uow.accounts.find_by_customer_id(result.value.customer.id)

    assert account is not None
    assert account.role == "admin"


async def test_duplicate_email_is_an_expected_error() -> None:
    container = make_test_container()
    assert isinstance(await container.register_customer.execute(_input()), Ok)

    duplicate = await container.register_customer.execute(_input("ALICE@example.com"))

    assert isinstance(duplicate, Err)
    assert duplicate.error.type == "email_taken"


async def test_weak_password_rejected_before_hashing() -> None:
    container = make_test_container()

    result = await container.register_customer.execute(_input(password="short"))

    assert isinstance(result, Err)
    assert result.error.type == "invalid_password"


async def test_login_success_and_failure() -> None:
    container = make_test_container()
    registered = await container.register_customer.execute(_input())
    assert isinstance(registered, Ok)

    success = await container.login.execute(
        LoginInput(email="ALICE@example.com", password="correct-horse-battery")
    )
    assert isinstance(success, Ok)
    assert success.value.customer.id == registered.value.customer.id

    failure = await container.login.execute(
        LoginInput(email="alice@example.com", password="wrong-password-123")
    )
    assert isinstance(failure, Err)
    assert failure.error.type == "invalid_credentials"


async def test_password_whitespace_is_preserved_exactly() -> None:
    password = "  correct-horse-battery  "
    container = make_test_container()

    registered = await container.register_customer.execute(_input(password=password))
    assert isinstance(registered, Ok)

    exact = await container.login.execute(
        LoginInput(email="alice@example.com", password=password)
    )
    assert isinstance(exact, Ok)

    trimmed = await container.login.execute(
        LoginInput(email="alice@example.com", password=password.strip())
    )
    assert isinstance(trimmed, Err)
    assert trimmed.error.type == "invalid_credentials"


async def test_unknown_user_still_pays_hashing_cost() -> None:
    spy = SpyHasher()
    container = make_test_container(password_hasher=spy)

    result = await container.login.execute(
        LoginInput(email="nobody@example.com", password="whatever-123456")
    )

    assert isinstance(result, Err)
    assert result.error.type == "invalid_credentials"
    assert spy.dummy_calls == 1


async def test_hasher_produces_argon2id_hashes() -> None:
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8_192, parallelism=1)

    digest = await hasher.hash("correct-horse-battery")

    assert digest.startswith("$argon2id$")
    assert await hasher.verify("correct-horse-battery", digest) is True
    assert await hasher.verify("wrong-password-123", digest) is False
