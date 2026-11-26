"""HTTP's view of the object graph, so infrastructure need not import main."""

from __future__ import annotations

from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncEngine

from app.application.auth.authenticate_token import AuthenticateToken
from app.application.auth.login import Login
from app.application.auth.register_customer import RegisterCustomer
from app.application.cart.add_cart_item import AddCartItem
from app.application.cart.get_cart import GetCart
from app.application.cart.remove_cart_item import RemoveCartItem
from app.application.checkout.checkout import Checkout
from app.application.customer.get_customer import GetCustomer
from app.application.order.cancel_order import CancelOrder
from app.application.order.create_order import CreateOrder
from app.application.order.get_order import GetOrder
from app.application.payment.process_payment import ProcessPayment
from app.application.ports.rate_limiter import RateLimiter
from app.application.product.create_product import CreateProduct
from app.application.product.get_product import GetProduct
from app.application.product.list_products import ListProducts
from app.infrastructure.config.settings import Settings
from app.infrastructure.health.checks import CheckResult
from app.infrastructure.observability.metrics import Metrics


class HttpContainer(Protocol):
    settings: Settings
    metrics: Metrics
    engine: AsyncEngine | None
    rate_limiter: RateLimiter
    auth_rate_limiter: RateLimiter
    authenticate_token: AuthenticateToken
    register_customer: RegisterCustomer
    login: Login
    get_customer: GetCustomer
    create_product: CreateProduct
    get_product: GetProduct
    list_products: ListProducts
    add_cart_item: AddCartItem
    remove_cart_item: RemoveCartItem
    get_cart: GetCart
    create_order: CreateOrder
    get_order: GetOrder
    cancel_order: CancelOrder
    process_payment: ProcessPayment
    checkout: Checkout

    async def check_readiness(self) -> list[CheckResult]: ...
