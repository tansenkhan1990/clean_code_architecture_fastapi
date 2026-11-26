"""Wiring only: dependencies resolve constructed services, never build logic."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.application.auth.authenticate_token import AuthenticateToken
from app.application.auth.login import Login
from app.application.auth.policies import can_manage_catalogue
from app.application.auth.register_customer import RegisterCustomer
from app.application.auth.session import Principal, TokenInput
from app.application.cart.add_cart_item import AddCartItem
from app.application.cart.get_cart import GetCart
from app.application.cart.remove_cart_item import RemoveCartItem
from app.application.checkout.checkout import Checkout
from app.application.customer.get_customer import GetCustomer
from app.application.order.cancel_order import CancelOrder
from app.application.order.create_order import CreateOrder
from app.application.order.get_order import GetOrder
from app.application.payment.process_payment import ProcessPayment
from app.application.product.create_product import CreateProduct
from app.application.product.get_product import GetProduct
from app.application.product.list_products import ListProducts
from app.domain.shared.errors import Error
from app.domain.shared.result import Err
from app.infrastructure.http.context import HttpContainer
from app.infrastructure.http.exception_handlers.mapping import ApplicationException
from app.infrastructure.observability.metrics import Metrics

bearer_scheme = HTTPBearer(auto_error=False)


def get_container(request: Request) -> HttpContainer:
    return request.app.state.container


ContainerDep = Annotated[HttpContainer, Depends(get_container)]


def get_metrics(container: ContainerDep) -> Metrics:
    return container.metrics


MetricsDep = Annotated[Metrics, Depends(get_metrics)]


def get_authenticate_token(container: ContainerDep) -> AuthenticateToken:
    return container.authenticate_token


AuthenticateTokenDep = Annotated[AuthenticateToken, Depends(get_authenticate_token)]


async def get_principal(
    container: ContainerDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        container.metrics.auth_failure("missing_bearer")
        raise ApplicationException(
            Error(
                type="unauthorized",
                message="A bearer token is required",
            )
        )

    result = container.authenticate_token.execute(
        TokenInput(token=credentials.credentials)
    )

    if isinstance(result, Err):
        container.metrics.auth_failure(result.error.type)
        raise ApplicationException(result.error)

    return result.value


PrincipalDep = Annotated[Principal, Depends(get_principal)]


async def require_admin(principal: PrincipalDep) -> Principal:
    if not can_manage_catalogue(principal):
        raise ApplicationException(
            Error(
                type="forbidden",
                message="Administrator role required",
            )
        )

    return principal


AdminDep = Annotated[Principal, Depends(require_admin)]

# --- per-use-case providers -------------------------------------------------


def _register(container: ContainerDep) -> RegisterCustomer:
    return container.register_customer


def _login(container: ContainerDep) -> Login:
    return container.login


def _get_customer(container: ContainerDep) -> GetCustomer:
    return container.get_customer


def _create_product(container: ContainerDep) -> CreateProduct:
    return container.create_product


def _get_product(container: ContainerDep) -> GetProduct:
    return container.get_product


def _list_products(container: ContainerDep) -> ListProducts:
    return container.list_products


def _add_cart_item(container: ContainerDep) -> AddCartItem:
    return container.add_cart_item


def _remove_cart_item(container: ContainerDep) -> RemoveCartItem:
    return container.remove_cart_item


def _get_cart(container: ContainerDep) -> GetCart:
    return container.get_cart


def _create_order(container: ContainerDep) -> CreateOrder:
    return container.create_order


def _get_order(container: ContainerDep) -> GetOrder:
    return container.get_order


def _cancel_order(container: ContainerDep) -> CancelOrder:
    return container.cancel_order


def _process_payment(container: ContainerDep) -> ProcessPayment:
    return container.process_payment


def _checkout(container: ContainerDep) -> Checkout:
    return container.checkout


RegisterCustomerDep = Annotated[RegisterCustomer, Depends(_register)]
LoginDep = Annotated[Login, Depends(_login)]
GetCustomerDep = Annotated[GetCustomer, Depends(_get_customer)]
CreateProductDep = Annotated[CreateProduct, Depends(_create_product)]
GetProductDep = Annotated[GetProduct, Depends(_get_product)]
ListProductsDep = Annotated[ListProducts, Depends(_list_products)]
AddCartItemDep = Annotated[AddCartItem, Depends(_add_cart_item)]
RemoveCartItemDep = Annotated[RemoveCartItem, Depends(_remove_cart_item)]
GetCartDep = Annotated[GetCart, Depends(_get_cart)]
CreateOrderDep = Annotated[CreateOrder, Depends(_create_order)]
GetOrderDep = Annotated[GetOrder, Depends(_get_order)]
CancelOrderDep = Annotated[CancelOrder, Depends(_cancel_order)]
ProcessPaymentDep = Annotated[ProcessPayment, Depends(_process_payment)]
CheckoutDep = Annotated[Checkout, Depends(_checkout)]
