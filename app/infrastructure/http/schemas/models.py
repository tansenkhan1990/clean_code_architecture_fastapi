"""Wire models. camelCase on the wire, snake_case in Python."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=False)


class StrictRequest(ApiModel):
    # Passwords and other secrets must reach the domain byte-for-byte; the
    # application trims the fields that are actually identifiers.
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class MoneyResponse(ApiModel):
    amount_in_minor_units: int = Field(alias="amountInMinorUnits")
    currency: str


class CustomerResponse(ApiModel):
    id: str
    email: str
    name: str
    created_at: str = Field(alias="createdAt")


class RegisterRequest(StrictRequest):
    email: str = Field(min_length=3, max_length=320)
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(StrictRequest):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class AuthResponse(ApiModel):
    access_token: str = Field(alias="accessToken")
    token_type: str = Field(default="Bearer", alias="tokenType")
    expires_in_seconds: int = Field(alias="expiresInSeconds")
    customer: CustomerResponse


class ProductResponse(ApiModel):
    id: str
    name: str
    price: MoneyResponse
    created_at: str = Field(alias="createdAt")


class ProductListResponse(ApiModel):
    items: list[ProductResponse]
    limit: int
    offset: int


class CreateProductRequest(StrictRequest):
    name: str = Field(min_length=1, max_length=160)
    amount_in_minor_units: int = Field(alias="amountInMinorUnits", ge=1, le=2**53 - 1)
    currency: str = Field(min_length=3, max_length=3)
    initial_quantity: int = Field(alias="initialQuantity", ge=0, le=1_000_000)


class CartItemResponse(ApiModel):
    product_id: str = Field(alias="productId")
    quantity: int
    unit_price: MoneyResponse = Field(alias="unitPrice")
    line_total: MoneyResponse = Field(alias="lineTotal")


class CartResponse(ApiModel):
    id: str
    customer_id: str = Field(alias="customerId")
    items: list[CartItemResponse]
    total: MoneyResponse | None
    item_count: int = Field(alias="itemCount")
    created_at: str = Field(alias="createdAt")
    updated_at: str = Field(alias="updatedAt")


class AddCartItemRequest(StrictRequest):
    product_id: str = Field(alias="productId", min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=99)


class CreateOrderRequest(StrictRequest):
    customer_id: str = Field(alias="customerId", min_length=1, max_length=64)


class OrderItemResponse(ApiModel):
    product_id: str = Field(alias="productId")
    quantity: int
    unit_price: MoneyResponse = Field(alias="unitPrice")
    line_total: MoneyResponse = Field(alias="lineTotal")


class OrderResponse(ApiModel):
    id: str
    customer_id: str = Field(alias="customerId")
    items: list[OrderItemResponse]
    total: MoneyResponse
    status: str
    created_at: str = Field(alias="createdAt")
    updated_at: str = Field(alias="updatedAt")
    paid_at: str | None = Field(default=None, alias="paidAt")
    cancelled_at: str | None = Field(default=None, alias="cancelledAt")


class PaymentResponse(ApiModel):
    id: str
    order_id: str = Field(alias="orderId")
    amount: MoneyResponse
    status: str
    provider_reference: str | None = Field(default=None, alias="providerReference")
    failure_reason: str | None = Field(default=None, alias="failureReason")
    created_at: str = Field(alias="createdAt")
    updated_at: str = Field(alias="updatedAt")


class CheckoutRequest(StrictRequest):
    customer_id: str = Field(alias="customerId", min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=3)


class CheckoutResponse(ApiModel):
    order: OrderResponse
    payment: PaymentResponse
    replayed: bool
    requires_confirmation: bool = Field(alias="requiresConfirmation")


class ErrorBody(ApiModel):
    type: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(ApiModel):
    error: ErrorBody


class HealthResponse(ApiModel):
    status: str


class CheckResultResponse(ApiModel):
    name: str
    ready: bool
    critical: bool


class ReadyResponse(ApiModel):
    status: str
    checks: list[CheckResultResponse]
