"""OpenTelemetry is opt-in so local runs and tests stay dependency-light."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def configure_tracing(
    app: Any,
    *,
    service_name: str,
    endpoint: str | None,
    engine: Any | None = None,
) -> None:
    """Instrument FastAPI and SQLAlchemy; never fail startup on tracing."""
    try:
        from opentelemetry import trace
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        logger.warning("tracing_packages_missing")
        return

    try:
        provider = TracerProvider(
            resource=Resource.create({"service.name": service_name})
        )

        if endpoint:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
            )

        trace.set_tracer_provider(provider)
        FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)

        if engine is not None:
            from opentelemetry.instrumentation.sqlalchemy import (
                SQLAlchemyInstrumentor,
            )

            SQLAlchemyInstrumentor().instrument(engine=engine, tracer_provider=provider)
    except Exception:
        logger.warning("tracing_setup_failed", exc_info=True)
