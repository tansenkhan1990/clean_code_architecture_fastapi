"""Application policy: authorization decisions that are not domain rules."""

from __future__ import annotations

from app.application.auth.session import Principal


def can_act_for_customer(principal: Principal, customer_id: str) -> bool:
    """Admins may act for anyone; everybody else only for themselves."""
    return principal.is_admin or principal.customer_id == customer_id


def can_manage_catalogue(principal: Principal) -> bool:
    return principal.is_admin
