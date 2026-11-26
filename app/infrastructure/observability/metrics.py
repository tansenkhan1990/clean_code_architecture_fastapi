"""Per-application Prometheus registry (no global duplicate collectors)."""

from __future__ import annotations

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry(auto_describe=True)
        self._requests = Counter(
            "http_requests_total",
            "HTTP requests by method, route and status",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self._latency = Histogram(
            "http_request_duration_seconds",
            "HTTP request latency",
            ["method", "route", "status"],
            registry=self.registry,
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
        )
        self._checkout = Counter(
            "checkout_total",
            "Checkout outcomes",
            ["outcome"],
            registry=self.registry,
        )
        self._auth_failures = Counter(
            "auth_failures_total",
            "Failed authentication attempts",
            ["reason"],
            registry=self.registry,
        )
        self._rate_limited = Counter(
            "rate_limit_rejections_total",
            "Requests rejected by rate limiting",
            registry=self.registry,
        )
        self._payment_failures = Counter(
            "payment_failures_total",
            "Payment failures",
            ["reason"],
            registry=self.registry,
        )
        self._outbox_published = Counter(
            "outbox_events_published_total",
            "Outbox events published",
            registry=self.registry,
        )
        self._outbox_failed = Counter(
            "outbox_events_failed_total",
            "Outbox publish attempts failed",
            registry=self.registry,
        )
        self._outbox_dead = Counter(
            "outbox_events_dead_lettered_total",
            "Outbox events dead-lettered",
            registry=self.registry,
        )
        self._outbox_pending = Gauge(
            "outbox_pending_events",
            "Unpublished, non-dead-lettered outbox events",
            registry=self.registry,
        )
        self._consumer_events = Counter(
            "kafka_consumer_events_total",
            "Kafka events consumed",
            ["event", "outcome"],
            registry=self.registry,
        )

    def observe_http(
        self, method: str, route: str, status: int, duration_seconds: float
    ) -> None:
        self._requests.labels(method, route, str(status)).inc()
        self._latency.labels(method, route, str(status)).observe(duration_seconds)

    def checkout(self, outcome: str) -> None:
        self._checkout.labels(outcome).inc()

    def auth_failure(self, reason: str) -> None:
        self._auth_failures.labels(reason).inc()

    def rate_limited(self) -> None:
        self._rate_limited.inc()

    def payment_failure(self, reason: str) -> None:
        self._payment_failures.labels(reason).inc()

    def outbox_event_published(self) -> None:
        self._outbox_published.inc()

    def outbox_event_failed(self) -> None:
        self._outbox_failed.inc()

    def outbox_event_dead_lettered(self) -> None:
        self._outbox_dead.inc()

    def observe_outbox_pending(self, count: int) -> None:
        self._outbox_pending.set(count)

    def consume_event(self, event: str, outcome: str) -> None:
        self._consumer_events.labels(event, outcome).inc()

    def render(self) -> bytes:
        return generate_latest(self.registry)
