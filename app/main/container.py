"""The only place that constructs infrastructure and wires use cases."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from redis.asyncio import Redis
from sqlalchemy import text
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
from app.application.outbox.dispatch_outbox import DispatchOutbox
from app.application.payment.process_payment import ProcessPayment
from app.application.ports.cache import Cache
from app.application.ports.clock import Clock
from app.application.ports.event_publisher import EventPublisher
from app.application.ports.id_generator import IdGenerator
from app.application.ports.idempotency_store import IdempotencyStore
from app.application.ports.password_hasher import PasswordHasher
from app.application.ports.payment_gateway import PaymentGateway
from app.application.ports.rate_limiter import RateLimiter
from app.application.ports.token_service import TokenService
from app.application.ports.unit_of_work import UnitOfWork
from app.application.product.create_product import CreateProduct
from app.application.product.get_product import GetProduct
from app.application.product.list_products import ListProducts
from app.infrastructure.auth.jwt_service import JwtTokenService
from app.infrastructure.auth.password_hasher import Argon2PasswordHasher
from app.infrastructure.config.settings import Settings
from app.infrastructure.health.checks import (
    CheckResult,
    HealthCheck,
    run_checks,
)
from app.infrastructure.kafka.consumer import KafkaEventConsumer
from app.infrastructure.kafka.publishers import (
    KafkaEventPublisher,
    LoggingEventPublisher,
)
from app.infrastructure.kafka.topics import ORDER_EVENTS_TOPIC
from app.infrastructure.observability.metrics import Metrics
from app.infrastructure.outbox.worker import OutboxWorker
from app.infrastructure.payments.in_memory_gateway import InMemoryPaymentGateway
from app.infrastructure.persistence.in_memory.cache import InMemoryCache
from app.infrastructure.persistence.in_memory.idempotency import (
    InMemoryIdempotencyStore,
)
from app.infrastructure.persistence.in_memory.rate_limiter import (
    InMemoryRateLimiter,
)
from app.infrastructure.persistence.in_memory.store import InMemoryStore
from app.infrastructure.persistence.sqlalchemy.session import (
    create_engine,
    create_session_factory,
)
from app.infrastructure.redis.cache import RedisCache
from app.infrastructure.redis.client import create_redis_client
from app.infrastructure.redis.idempotency import RedisIdempotencyStore
from app.infrastructure.redis.rate_limiter import RedisRateLimiter
from app.infrastructure.system.clock import UtcClock
from app.infrastructure.system.ids import UuidIdGenerator
from app.infrastructure.transactions.in_memory import InMemoryUnitOfWork
from app.infrastructure.transactions.sqlalchemy_uow import SqlAlchemyUnitOfWork

logger = logging.getLogger(__name__)


class Container:
    """Process-wide object graph. Nothing here is request-scoped."""

    def __init__(
        self,
        settings: Settings,
        *,
        clock: Clock | None = None,
        ids: IdGenerator | None = None,
        password_hasher: PasswordHasher | None = None,
        token_service: TokenService | None = None,
        cache: Cache | None = None,
        idempotency_store: IdempotencyStore | None = None,
        gateway: PaymentGateway | None = None,
        publisher: EventPublisher | None = None,
        uow_factory: Callable[[], UnitOfWork] | None = None,
        redis_client: Redis | None = None,
        engine: AsyncEngine | None = None,
    ) -> None:
        self.settings = settings
        self.metrics = Metrics()
        self.clock: Clock = clock or UtcClock()
        self.ids: IdGenerator = ids or UuidIdGenerator()
        self.password_hasher: PasswordHasher = password_hasher or Argon2PasswordHasher()
        self.token_service: TokenService = token_service or JwtTokenService(
            secret=settings.signing_secret,
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            ttl_seconds=settings.access_token_ttl_seconds,
        )

        self.engine: AsyncEngine | None = engine
        self.store: InMemoryStore | None = None
        self.uow_factory: Callable[[], UnitOfWork]

        if uow_factory is not None:
            self.uow_factory = uow_factory
        elif settings.database_url is not None:
            self.engine = self.engine or create_engine(settings.database_url)
            session_factory = create_session_factory(self.engine)
            self.uow_factory = lambda: SqlAlchemyUnitOfWork(session_factory)
        else:
            store = InMemoryStore()
            self.store = store
            self.uow_factory = lambda: InMemoryUnitOfWork(store)

        self.redis_client: Redis | None = redis_client
        if self.redis_client is None and settings.redis_url is not None:
            self.redis_client = create_redis_client(settings.redis_url)

        if cache is not None:
            self.cache = cache
        elif self.redis_client is not None:
            self.cache = RedisCache(self.redis_client)
        else:
            self.cache = InMemoryCache()

        if idempotency_store is not None:
            self.idempotency_store = idempotency_store
        elif self.redis_client is not None:
            self.idempotency_store = RedisIdempotencyStore(self.redis_client)
        else:
            self.idempotency_store = InMemoryIdempotencyStore()

        if self.redis_client is not None:
            self.rate_limiter: RateLimiter = RedisRateLimiter(
                self.redis_client,
                limit=settings.rate_limit_max,
                window_seconds=settings.rate_limit_window_seconds,
            )
            self.auth_rate_limiter: RateLimiter = RedisRateLimiter(
                self.redis_client,
                limit=settings.auth_rate_limit_max,
                window_seconds=settings.auth_rate_limit_window_seconds,
            )
        else:
            self.rate_limiter = InMemoryRateLimiter(
                limit=settings.rate_limit_max,
                window_seconds=settings.rate_limit_window_seconds,
            )
            self.auth_rate_limiter = InMemoryRateLimiter(
                limit=settings.auth_rate_limit_max,
                window_seconds=settings.auth_rate_limit_window_seconds,
            )

        self.gateway: PaymentGateway = gateway or InMemoryPaymentGateway()
        self.kafka_producer: AIOKafkaProducer | None = None
        self.kafka_consumer: KafkaEventConsumer | None = None
        self._producer_started = False
        self._consumer_started = False
        self._kafka_ready = not settings.kafka_configured
        self._owns_kafka = publisher is None and settings.kafka_configured

        if publisher is not None:
            self.publisher: EventPublisher = publisher
        elif settings.kafka_configured:
            # Kafka clients bind to the running loop; construct them in start().
            self.publisher = KafkaEventPublisher(ORDER_EVENTS_TOPIC)
        else:
            self.publisher = LoggingEventPublisher(ORDER_EVENTS_TOPIC)

        self.outbox_dispatcher = DispatchOutbox(
            uow_factory=self.uow_factory,
            publisher=self.publisher,
            clock=self.clock,
            metrics=self.metrics,
        )
        self.outbox_worker = OutboxWorker(
            self.outbox_dispatcher,
            poll_interval_seconds=settings.outbox_poll_interval_seconds,
        )

        self.authenticate_token = AuthenticateToken(self.token_service)
        self.register_customer = RegisterCustomer(
            self.uow_factory,
            self.password_hasher,
            self.token_service,
            self.clock,
            self.ids,
            settings.admin_emails,
        )
        self.login = Login(self.uow_factory, self.password_hasher, self.token_service)
        self.get_customer = GetCustomer(self.uow_factory)
        self.create_product = CreateProduct(self.uow_factory, self.clock, self.ids)
        self.get_product = GetProduct(self.uow_factory, self.cache)
        self.list_products = ListProducts(self.uow_factory)
        self.add_cart_item = AddCartItem(self.uow_factory, self.clock, self.ids)
        self.remove_cart_item = RemoveCartItem(self.uow_factory, self.clock)
        self.get_cart = GetCart(self.uow_factory)
        self.create_order = CreateOrder(self.uow_factory, self.clock, self.ids)
        self.get_order = GetOrder(self.uow_factory)
        self.cancel_order = CancelOrder(self.uow_factory, self.clock, self.ids)
        self.process_payment = ProcessPayment(
            self.uow_factory, self.gateway, self.clock, self.ids
        )
        self.checkout = Checkout(
            uow_factory=self.uow_factory,
            idempotency_store=self.idempotency_store,
            gateway=self.gateway,
            clock=self.clock,
            ids=self.ids,
        )

        self._readiness_checks = self._build_health_checks()

    # --- lifecycle ---------------------------------------------------------

    async def start(self) -> None:
        if self.engine is not None:
            try:
                await self._database_probe()
            except Exception as exc:
                raise RuntimeError("database is unavailable at startup") from exc

        if self.redis_client is not None:
            try:
                await self.redis_client.ping()
            except Exception:
                logger.warning("redis_unavailable_at_startup", exc_info=True)

        if self._owns_kafka:
            producer = AIOKafkaProducer(
                bootstrap_servers=list(self.settings.kafka_broker_list),
                client_id=self.settings.kafka_client_id,
                acks="all",
                enable_idempotence=True,
                linger_ms=5,
            )

            try:
                await producer.start()
                self.kafka_producer = producer
                self._producer_started = True

                if isinstance(self.publisher, KafkaEventPublisher):
                    self.publisher.attach(producer)
            except Exception:
                logger.error("kafka_producer_start_failed", exc_info=True)

            consumer = AIOKafkaConsumer(
                ORDER_EVENTS_TOPIC,
                bootstrap_servers=list(self.settings.kafka_broker_list),
                group_id=self.settings.kafka_consumer_group,
                client_id=self.settings.kafka_client_id,
                enable_auto_commit=False,
                auto_offset_reset="earliest",
                max_poll_records=50,
            )
            self.kafka_consumer = KafkaEventConsumer(
                consumer, self.uow_factory, self.clock, self.metrics
            )

            try:
                await self.kafka_consumer.start()
                self._consumer_started = True
            except Exception:
                logger.error("kafka_consumer_start_failed", exc_info=True)

        if self.settings.kafka_configured:
            self._kafka_ready = self._producer_started and (
                self.kafka_consumer is None or self._consumer_started
            )

        self.outbox_worker.start()
        logger.info(
            "application_started",
            extra={
                "environment": self.settings.node_env,
                "storage": ("postgresql" if self.engine is not None else "in-memory"),
                "redis": self.redis_client is not None,
                "kafka": self.settings.kafka_configured,
            },
        )

    async def close(self) -> None:
        await self.outbox_worker.stop()

        if self.kafka_consumer is not None and self._consumer_started:
            await self.kafka_consumer.stop()
            self._consumer_started = False

        if self.kafka_producer is not None and self._producer_started:
            try:
                await self.kafka_producer.stop()
            except Exception:
                logger.warning("kafka_producer_stop_failed", exc_info=True)

            self._producer_started = False

        if self.redis_client is not None:
            try:
                await self.redis_client.aclose()
            except Exception:
                logger.warning("redis_close_failed", exc_info=True)

        if self.engine is not None:
            await self.engine.dispose()

        logger.info("application_stopped")

    async def check_readiness(self) -> list[CheckResult]:
        return await run_checks(self._readiness_checks)

    # --- probes ------------------------------------------------------------

    def _build_health_checks(self) -> list[HealthCheck]:
        checks: list[HealthCheck] = []

        if self.engine is not None:
            checks.append(HealthCheck("database", self._database_probe, critical=True))

        if self.redis_client is not None:
            checks.append(HealthCheck("redis", self._redis_probe, critical=False))

        if self.settings.kafka_configured:
            checks.append(HealthCheck("kafka", self._kafka_probe, critical=False))

        return checks

    async def _database_probe(self) -> None:
        assert self.engine is not None

        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def _redis_probe(self) -> None:
        assert self.redis_client is not None
        await self.redis_client.ping()

    async def _kafka_probe(self) -> None:
        if not self._kafka_ready:
            raise RuntimeError("Kafka is not ready")

    # --- diagnostics -------------------------------------------------------

    @property
    def uses_in_memory_storage(self) -> bool:
        return self.store is not None

    def diagnostics(self) -> dict[str, Any]:
        return {
            "environment": self.settings.node_env,
            "database": "postgresql" if self.engine else "in-memory",
            "redis": self.redis_client is not None,
            "kafka": self.settings.kafka_configured,
            "jwt_secret_is_development": self.settings.uses_development_secret,
        }


def build_container(settings: Settings, **overrides: Any) -> Container:
    return Container(settings, **overrides)
