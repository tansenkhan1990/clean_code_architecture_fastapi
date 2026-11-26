"""Authenticate credentials without revealing whether an email exists."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.session import (
    AuthSession,
    LoginInput,
    Principal,
)
from app.application.ports.password_hasher import PasswordHasher
from app.application.ports.token_service import TokenService
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


def _invalid_credentials() -> Error:
    return Error(
        type="invalid_credentials",
        message="Email or password is incorrect",
    )


@dataclass(frozen=True, slots=True)
class Login:
    uow_factory: UnitOfWorkFactory
    password_hasher: PasswordHasher
    token_service: TokenService

    async def execute(self, data: LoginInput) -> Result[AuthSession, Error]:
        email = data.email.strip().lower() if isinstance(data.email, str) else ""
        password = data.password if isinstance(data.password, str) else ""

        async with self.uow_factory() as uow:
            customer = await uow.customers.find_by_email(email)
            account = (
                await uow.accounts.find_by_customer_id(customer.id)
                if customer is not None
                else None
            )

        if customer is None or account is None:
            await self.password_hasher.dummy_verify()
            return err(_invalid_credentials())

        if not await self.password_hasher.verify(password, account.password_hash):
            return err(_invalid_credentials())

        principal = Principal(
            customer_id=customer.id,
            role=account.role,
            email=customer.email,
        )
        token = self.token_service.issue(principal)

        return ok(
            AuthSession(
                access_token=token.token,
                expires_in_seconds=token.expires_in_seconds,
                customer=customer,
            )
        )
