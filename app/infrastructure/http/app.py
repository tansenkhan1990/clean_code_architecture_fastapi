"""Application assembly: middleware, routers, handlers, lifespan."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.infrastructure.http.context import HttpContainer
from app.infrastructure.http.exception_handlers.handlers import (
    register_exception_handlers,
)
from app.infrastructure.http.middleware.rate_limit import RateLimitMiddleware
from app.infrastructure.http.middleware.request_context import (
    RequestContextMiddleware,
)
from app.infrastructure.http.routers import (
    auth,
    cart,
    checkout,
    customer,
    health,
    order,
    product,
)
from app.infrastructure.observability.tracing import configure_tracing

API_DESCRIPTION = """
Production-grade e-commerce backend demonstrating Clean Architecture:
the domain and application layers know nothing about HTTP, SQLAlchemy,
Redis or Kafka. `Depends()` is used only as wiring at the edge.
"""


def create_http_app(
    container: HttpContainer,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    settings = container.settings
    app = FastAPI(
        title="E-commerce Backend",
        version="1.0.0",
        description=API_DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.container = container
    app.state.metrics = container.metrics

    register_exception_handlers(app)

    app.add_middleware(
        RateLimitMiddleware,
        general_limiter=container.rate_limiter,
        auth_limiter=container.auth_rate_limiter,
        metrics=container.metrics,
    )
    app.add_middleware(RequestContextMiddleware, metrics=container.metrics)

    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.allowed_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "Idempotency-Key",
                "X-Request-ID",
            ],
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(customer.router)
    app.include_router(product.router)
    app.include_router(cart.router)
    app.include_router(order.router)
    app.include_router(checkout.router)

    if settings.otel_enabled:
        configure_tracing(
            app,
            service_name=settings.otel_service_name,
            endpoint=settings.otel_exporter_otlp_endpoint,
            engine=container.engine,
        )

    return app
