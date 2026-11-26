"""Grant the admin role to an existing account (operator tool)."""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.domain.auth.account import assign_role
from app.domain.auth.role import ADMIN
from app.domain.shared.result import Err
from app.infrastructure.config.settings import load_settings
from app.infrastructure.observability.logging import configure_logging
from app.main.container import build_container


async def grant_admin(email: str) -> int:
    settings = load_settings()
    configure_logging(settings.log_level, settings.log_json)

    if not settings.database_configured:
        print("DATABASE_URL is required to grant roles", file=sys.stderr)
        return 2

    container = build_container(settings)
    now = container.clock.now_iso()

    async with container.uow_factory() as uow:
        customer = await uow.customers.find_by_email(email.strip().lower())

        if customer is None:
            print(f"No customer with email {email}", file=sys.stderr)
            return 1

        account = await uow.accounts.find_by_customer_id(customer.id)

        if account is None:
            print(f"No account for customer {customer.id}", file=sys.stderr)
            return 1

        promoted = assign_role(account, ADMIN, now)

        if isinstance(promoted, Err):
            print(promoted.error.message, file=sys.stderr)
            return 1

        await uow.accounts.save(promoted.value)
        await uow.commit()

    if container.engine is not None:
        await container.engine.dispose()

    print(f"Granted admin to {email}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="Email of an existing customer")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(grant_admin(args.email)))


if __name__ == "__main__":
    main()
