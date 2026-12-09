# Pattern Register

This register records the design patterns that materially shape the codebase. It
exists so a pattern is not added, renamed, or assumed without evidence. Read it
with `project_blue_print.txt` (the architectural standard) and `README.md` (the
operational guide).

Legend:

- **Verified** — implemented in this repository and covered by the named tests.
- **Supported** — the architecture makes the pattern a natural next step, but it
  does not exist yet. Add it only when a real problem appears.
- **Deliberately absent** — considered and rejected for the current scope.

Change control: when a pattern materially changes, update this file in the same
change set and update `project_blue_print.txt` §60.

---

## Verified patterns

### 1. Repository

- **Problem:** use cases must not know SQL, ORM sessions, or in-memory storage.
- **Location:** `app/application/ports/repositories/*.py` (Protocols) and
  `app/infrastructure/persistence/{sqlalchemy,in_memory}/repositories.py`.
- **Participants:** one Protocol per aggregate; two adapters (PostgreSQL,
  in-memory) that must satisfy the same behavioural contract.
- **Rationale:** keeps persistence replaceable and lets the in-memory adapter run
  the whole app without infrastructure. Ports are aggregate-specific rather than
  a generic `BaseRepository`, because the queries differ per aggregate.
- **Trade-offs:** two implementations must be kept honest; drift is caught by
  running the same use-case tests against both.
- **Tests:** `tests/unit/application/*`, `tests/e2e/test_api_flow.py`, and
  `tests/integration/test_postgres_checkout.py`.

### 2. Dependency Inversion and explicit dependency injection

- **Problem:** application policy must not depend on FastAPI, SQLAlchemy, Redis,
  Kafka, or configuration.
- **Location:** `app/application/ports/` are owned by the application; the
  composition root is `app/main/container.py`.
- **Participants:** application Protocols, infrastructure adapters, and a single
  builder that constructs the object graph.
- **Rationale:** every nondeterministic capability (`Clock`, `IdGenerator`,
  `EventPublisher`, gateways, generators) is injected. FastAPI `Depends()` only
  hands already-built objects to routes; it is wiring, not inversion.
- **Trade-offs:** more constructor parameters than a DI framework would need, but
  no hidden lifetime or magic resolution.
- **Tests:** `tests/architecture/test_import_boundaries.py` fails the suite if
  domain/application import frameworks or infrastructure, and if they call an
  ambient clock or UUID generator directly.

### 3. Adapter

- **Problem:** external technologies expose their own types and errors.
- **Location:** `app/infrastructure/` — SQLAlchemy repositories, Redis cache and
  rate limiter, Kafka publisher/consumer, JWT service, Argon2 hasher, in-memory
  payment gateway.
- **Participants:** one adapter per application-owned port.
- **Rationale:** vendor errors are translated at the boundary so domain and
  application contracts stay technology-neutral.
- **Trade-offs:** translation code must be maintained per adapter; each adapter's
  failure semantics (timeouts, ambiguous outcomes) must be documented.
- **Tests:** `tests/unit/infrastructure/test_jwt_service.py`,
  `tests/integration/test_redis_adapters.py`, `tests/unit/application/test_outbox.py`.

### 4. Unit of Work

- **Problem:** a use case must make one business transaction explicit across
  several repositories plus the outbox/inbox.
- **Location:** `app/application/ports/unit_of_work.py`, implemented by
  `app/infrastructure/transactions/{sqlalchemy_uow,in_memory}.py`.
- **Participants:** the `UnitOfWork` Protocol exposes aggregate repositories and
  an explicit `commit`; leaving the context without a commit discards work.
- **Rationale:** the transaction boundary is visible in the use case. Commits are
  never implicit, and a remote provider call is never made while the transaction
  is open.
- **Trade-offs:** use cases must call `commit()`; a forgotten commit is a
  no-op write, which tests must cover per use case.
- **Tests:** `tests/integration/test_postgres_checkout.py` (real locks and
  rollback), `tests/unit/application/test_cart_order_payment.py`.

### 5. Transactional Outbox

- **Problem:** publishing an event and saving business state cannot both be
  atomic across PostgreSQL and Kafka.
- **Location:** `app/application/outbox/` (staging, dispatch, backoff) and
  `app/infrastructure/outbox/worker.py`.
- **Participants:** the business transaction inserts an outbox row; a dispatcher
  publishes due rows with bounded exponential backoff and dead-lettering.
- **Rationale:** at-least-once delivery with no dual-write window. The business
  transaction never waits on Kafka.
- **Trade-offs:** delivery is at-least-once, so consumers must be idempotent;
  dead-lettered events need an operator.
- **Tests:** `tests/unit/application/test_outbox.py` (backoff, retry caps,
  dead-lettering), `tests/integration/test_postgres_checkout.py` (atomicity).

### 6. Durable Inbox / idempotent consumer

- **Problem:** a redelivered Kafka message must not repeat its business effect.
- **Location:** `app/application/ports/inbox_store.py`,
  `app/infrastructure/persistence/sqlalchemy/inbox.py`,
  `app/infrastructure/kafka/consumer.py`.
- **Participants:** the consumer inserts the event id in the same transaction as
  its effect, then commits the offset manually.
- **Rationale:** deduplication survives a restart because it is stored in
  PostgreSQL, not process memory.
- **Trade-offs:** the inbox table grows and needs retention; the "log-only"
  downstream seam is intentional (see README §17).
- **Tests:** integration checkout and Compose smoke evidence recorded in the
  blueprint §60.1; the consumer unit surface is covered indirectly.

### 7. Strategy via interchangeable port implementations

- **Problem:** payment capture, event transport, cache, rate limiting, and
  idempotency each need a real implementation and a testable one.
- **Location:** `PaymentGateway` (in-memory gateway; a PSP adapter would be a
  second strategy), `EventPublisher` (`KafkaEventPublisher` vs
  `LoggingEventPublisher`), `Cache`, `RateLimiter`, `IdempotencyStore`.
- **Participants:** a stable Protocol plus adapters selected once at composition.
- **Rationale:** selection is real (infrastructure present or absent) and happens
  in one place. No hierarchy exists where there is only one behaviour.
- **Trade-offs:** each new provider must implement the documented contract,
  including ambiguity and timeout semantics.
- **Tests:** `tests/unit/application/test_checkout.py` uses fakes;
  `tests/unit/application/test_outbox.py` covers publisher failure paths.

### 8. Event-driven integration (publish–subscribe)

- **Problem:** other systems need to react to order and payment facts.
- **Location:** `app/domain/*/events.py` (domain facts),
  `app/infrastructure/kafka/messages.py` (transport contract), outbox dispatcher.
- **Participants:** domain events are recorded as business facts; integration
  messages are the external contract built from them.
- **Rationale:** the two contracts evolve independently, so a transport schema
  change does not leak into the domain.
- **Trade-offs:** mapping is explicit work; ordering is per partition only.
- **Tests:** outbox publishing tests plus the Compose smoke evidence.

### 9. Cache-aside (not GoF, recorded for clarity)

- **Problem:** product reads should not always hit PostgreSQL.
- **Location:** `app/application/product/get_product.py`,
  `app/infrastructure/redis/cache.py`.
- **Participants:** the use case reads the cache, falls back to the repository,
  and repopulates with a TTL.
- **Rationale:** Redis is an optimisation only; read and write failures are
  logged and the request still succeeds from PostgreSQL.
- **Trade-offs:** stale reads up to the TTL are accepted; there is no
  write-through invalidation.
- **Tests:** `tests/integration/test_redis_adapters.py` (TTL and failure paths).

### 10. Pipeline middleware (request context, rate limiting)

- **Problem:** cross-cutting HTTP concerns must not be duplicated per route.
- **Location:** `app/infrastructure/http/middleware/`.
- **Participants:** ordered middleware around the ASGI app.
- **Rationale:** plain ASGI middleware keeps control flow visible; it is not a
  Chain-of-Responsibility framework.
- **Trade-offs:** middleware holds no business policy; ownership and
  authorisation decisions stay in `application/auth/policies.py`.
- **Tests:** `tests/e2e/test_api_flow.py` (headers, 429, error mapping).

---

## Supported by the architecture, not implemented

These are natural extensions because the ports already exist. None is required
today.

- **Decorator for metrics/retry** around a port or use case. Add only for an
  operation whose semantics are safe to retry; do not wrap arbitrary code.
- **A second payment Strategy** (for example a real PSP adapter) behind
  `PaymentGateway`, including webhook signature verification and provider
  idempotency. This is the largest known gap (README §17).
- **Chain of Responsibility** if message handling grows into independent,
  ordered steps. Sequential code is preferable until ordering really varies.

---

## Deliberately absent

- **Generic `BaseRepository`/CRUD framework.** Aggregate queries differ; a common
  base would add indirection without removing duplication.
- **A DI container/framework.** `app/main/container.py` builds the graph
  explicitly and is easy to trace.
- **In-process observer/event bus.** Domain events stay plain dataclasses; Kafka
  integration messages are the only publication mechanism.
- **Builder, Abstract Factory, Facade, Proxy.** No construction or subsystem
  complexity currently justifies them; the composition root is a wiring
  function, not a GoF factory.
