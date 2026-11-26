"""Presentation mapping: no business logic here."""

from __future__ import annotations

from app.application.auth.session import AuthSession
from app.application.checkout.checkout import CheckoutResult
from app.domain.cart.cart import Cart, cart_item_count, cart_total
from app.domain.cart.cart_item import cart_item_total
from app.domain.customer.customer import Customer
from app.domain.order.order import Order
from app.domain.payment.payment import Payment
from app.domain.product.money import Money
from app.domain.product.product import Product
from app.infrastructure.http.schemas.models import (
    AuthResponse,
    CartItemResponse,
    CartResponse,
    CheckoutResponse,
    CustomerResponse,
    MoneyResponse,
    OrderItemResponse,
    OrderResponse,
    PaymentResponse,
    ProductListResponse,
    ProductResponse,
)


def money_response(money: Money) -> MoneyResponse:
    return MoneyResponse(
        amount_in_minor_units=money.amount_in_minor_units,
        currency=money.currency,
    )


def customer_response(customer: Customer) -> CustomerResponse:
    return CustomerResponse(
        id=customer.id,
        email=customer.email,
        name=customer.name,
        created_at=customer.created_at,
    )


def auth_response(session: AuthSession) -> AuthResponse:
    return AuthResponse(
        access_token=session.access_token,
        expires_in_seconds=session.expires_in_seconds,
        customer=customer_response(session.customer),
    )


def product_response(product: Product) -> ProductResponse:
    return ProductResponse(
        id=product.id,
        name=product.name,
        price=money_response(product.price),
        created_at=product.created_at,
    )


def product_list_response(
    items: tuple[Product, ...], limit: int, offset: int
) -> ProductListResponse:
    return ProductListResponse(
        items=[product_response(product) for product in items],
        limit=limit,
        offset=offset,
    )


def cart_response(cart: Cart) -> CartResponse:
    total = cart_total(cart)
    return CartResponse(
        id=cart.id,
        customer_id=cart.customer_id,
        items=[
            CartItemResponse(
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=money_response(item.unit_price),
                line_total=money_response(cart_item_total(item)),
            )
            for item in cart.items
        ],
        total=money_response(total) if total is not None else None,
        item_count=cart_item_count(cart),
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


def order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        customer_id=order.customer_id,
        items=[
            OrderItemResponse(
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=money_response(item.unit_price),
                line_total=money_response(item.line_total),
            )
            for item in order.items
        ],
        total=money_response(order.total),
        status=order.status,
        created_at=order.created_at,
        updated_at=order.updated_at,
        paid_at=order.paid_at,
        cancelled_at=order.cancelled_at,
    )


def payment_response(payment: Payment) -> PaymentResponse:
    return PaymentResponse(
        id=payment.id,
        order_id=payment.order_id,
        amount=money_response(payment.amount),
        status=payment.status,
        provider_reference=payment.provider_reference,
        failure_reason=payment.failure_reason,
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )


def checkout_response(result: CheckoutResult) -> CheckoutResponse:
    return CheckoutResponse(
        order=order_response(result.order),
        payment=payment_response(result.payment),
        replayed=result.replayed,
        requires_confirmation=result.requires_confirmation,
    )
