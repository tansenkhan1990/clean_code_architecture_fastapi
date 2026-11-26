"""Register a customer, credentials and the welcome event atomically."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.application.auth.session import (
    AuthSession,
    Principal,
    RegisterCustomerInput,
)
from app.application.errors import ConflictError
from app.application.outbox.stage_event import stage_event
from app.application.ports.clock import Clock
from app.application.ports.id_generator import IdGenerator
from app.application.ports.password_hasher import PasswordHasher
from app.application.ports.token_service import TokenService
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.auth.account import create_account, validate_password
from app.domain.auth.role import ADMIN, CUSTOMER
from app.domain.customer.customer import create_customer
from app.domain.customer.events import customer_registered
from app.domain.shared.errors import Error
from app.domain.shared.result import Result, err, ok

UnitOfWorkFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class RegisterCustomer:
    uow_factory: UnitOfWorkFactory
    password_hasher: PasswordHasher
    token_service: TokenService
    clock: Clock
    ids: IdGenerator
    bootstrap_admin_emails: tuple[str, ...]

    async def execute(self, data: RegisterCustomerInput) -> Result[AuthSession, Error]:
        email = (
            data.email.strip().lower() if isinstance(data.email, str) else data.email
        )
        password = validate_password(data.password)

        if not password.ok:
            return err(password.error)

        password_hash = await self.password_hasher.hash(password.value)
        now = self.clock.now_iso()
        customer_id = f"cus_{self.ids.next_id()}"
        customer = create_customer(
            id=customer_id, email=email, name=data.name, created_at=now
        )

        if not customer.ok:
            return err(customer.error)

        role = (
            ADMIN if customer.value.email in self.bootstrap_admin_emails else CUSTOMER
        )
        account = create_account(
            customer_id=customer_id,
            password_hash=password_hash,
            role=role,
            created_at=now,
        )

        if not account.ok:
            return err(account.error)

        try:
            async with self.uow_factory() as uow:
                if await uow.customers.find_by_email(customer.value.email):
                    return err(
                        Error(
                            type="email_taken",
                            message="An account with this email already exists",
                        )
                    )

                await uow.customers.save(customer.value)
                await uow.accounts.save(account.value)
                await stage_event(
                    uow.outbox,
                    customer_registered(customer.value, now),
                    message_id=self.ids.next_id(),
                    now=now,
                )
                await uow.commit()
        except ConflictError:
            return err(
                Error(
                    type="email_taken",
                    message="An account with this email already exists",
                )
            )

        principal = Principal(
            customer_id=customer_id,
            role=role,
            email=customer.value.email,
        )
        token = self.token_service.issue(principal)

        return ok(
            AuthSession(
                access_token=token.token,
                expires_in_seconds=token.expires_in_seconds,
                customer=customer.value,
            )
        )
