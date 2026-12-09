# E-commerce Backend — FastAPI Clean Architecture

A production-shaped e-commerce backend in Python 3.12 / FastAPI that keeps the
business rules free of frameworks. PostgreSQL is the source of truth, Redis is
only an optimisation, Kafka carries integration events through a transactional
outbox, and checkout is idempotent, compensated and reconcilable.

This is a learning-first senior backend project: every layer has one reason to
change, and the dependency rules are enforced by tests, not documentation.

---

## 1. What is implemented

- Customer registration, login, current-user, admin bootstrap
- Catalogue with cache-aside reads and admin-only creation
- One cart per customer, priced snapshots, quantity and currency invariants
- Orders with stock reservation, cancellation, compensation and stock release
- Checkout with an `Idempotency-Key`, payment outside the database transaction,
  compensation on decline and an explicit ambiguity state
- Standalone order payment endpoint
- PostgreSQL 16 schema managed by Alembic (two migrations)
- SERIALIZABLE unit of work with bounded retries on serialization failures
- Transactional outbox worker with exponential backoff and dead-lettering
- Durable inbox consumer with manual Kafka offset commits
- Redis cache, idempotency claims and distributed rate limiting, each optional
- Argon2id passwords, HS256 JWT with pinned algorithm/issuer/audience/expiry
- JSON logs, Prometheus metrics, optional OpenTelemetry tracing
- Strict Pydantic request models (`extra="forbid"`) and typed response models
- Unit, application, HTTP end-to-end, architecture and PostgreSQL integration tests
- Multi-stage non-root Docker image, Compose stack, Prometheus + Grafana, CI, k6

---

## 2. Quick start

### Local, zero infrastructure (in-memory adapters)

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main.asgi:app --reload --port 3000
```

Open <http://127.0.0.1:3000/docs>. With no `DATABASE_URL`, data lives in a
process-local store and resets on restart. This mode exists for demos and tests,
not production.

### Full stack

```bash
docker compose up --build -d
docker compose ps
curl -s http://127.0.0.1:3000/health
```

The `migrate` service runs `alembic upgrade head` before the API starts.
Grafana is at <http://127.0.0.1:3001> (`admin` / `admin` by default), Prometheus
at <http://127.0.0.1:9090>.

Before exposing the stack, set a real `JWT_SECRET` (>= 32 chars). The Compose
default is a marked development secret and exists only for the first local run.

### First admin and product

`BOOTSTRAP_ADMIN_EMAILS` grants the admin role at registration.

```bash
curl -s -X POST http://127.0.0.1:3000/auth/register \
  -H 'content-type: application/json' \
  -d '{"email":"owner@example.com","name":"Owner","password":"correct-horse-battery"}'

TOKEN=$(curl -s -X POST http://127.0.0.1:3000/auth/login \
  -H 'content-type: application/json' \
  -d '{"email":"owner@example.com","password":"correct-horse-battery"}' | jq -r .accessToken)

curl -s -X POST http://127.0.0.1:3000/products \
  -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"name":"Mechanical keyboard","amountInMinorUnits":12999,"currency":"USD","initialQuantity":50}'
```

### Migrations against your own PostgreSQL

```bash
export DATABASE_URL='postgresql+asyncpg://app:app@127.0.0.1:5432/ecommerce'
.venv/bin/alembic upgrade head
.venv/bin/alembic downgrade -1   # every migration has a downgrade
```

---

## 3. Architecture

```text
HTTP request
    │
    ▼
infrastructure/http          routers → controllers → presenters/Pydantic
    │                         Depends() wiring, middleware, exception handlers
    ▼
application                  use cases, ports (Protocols), policies
    │                         Result for expected failures
    ▼
domain                       entities, value objects, invariants, events
                              pure Python: no I/O, no clock, no UUID, no framework
```

Dependency direction:

```text
domain          -> domain only
application     -> application + domain
infrastructure  -> infrastructure + application + domain + libraries
main            -> everything (composition root only)
nothing         -> main
```

`tests/architecture/test_import_boundaries.py` parses every module with `ast`
and fails CI on violations such as `domain -> fastapi`,
`application -> sqlalchemy`, or `infrastructure -> app.main`.

### How FastAPI is used (not fought)

| Principle | Implementation |
| --- | --- |
| Composition root | `app/main/container.py` builds settings, adapters, repositories, use cases |
| Dependency inversion | Application owns `Protocol` ports; infrastructure implements them |
| `Depends()` is wiring | `app/infrastructure/http/dependencies/providers.py` only returns already-built use cases and the authenticated principal |
| No service locator | Routes never import a container or build repositories |
| Interface adapters | Controllers translate HTTP input → use-case input → `HttpOutcome`; presenters map domain → response models |
| Pydantic boundary | Request/response models live in `infrastructure/http/schemas`; domain is dataclasses |
| Lifespan | `app/main/lifespan.py` starts the outbox worker and Kafka consumer and closes every resource in reverse order |
| Middleware vs dependencies | Correlation, security headers, metrics, rate limiting are middleware; authentication and authorisation are dependencies/application policies |
| Errors | Expected failures are `Result` values; one exception-handler layer maps error codes to safe JSON |
| OpenAPI | `response_model`, `responses`, tags and status codes are declared on every route |

FastAPI's `Depends()` is a framework mechanism. It resolves objects; it does not
decide dependency direction. The arrow still points inward.

### Directory map

```text
app/
  domain/            pure business model
  application/       use cases + ports + policies
  infrastructure/
    config/          pydantic-settings, fail-fast validation
    http/            routers, dependencies, controllers, schemas, presenters
    persistence/     in-memory adapters; sqlalchemy models/mappers/repositories
    transactions/    in-memory and SQLAlchemy units of work
    redis/           cache, idempotency (Lua), rate limiting (Lua)
    kafka/           producer, consumer, message envelope
    outbox/          dispatcher worker
    inbox/           in-memory dedupe; SQL inbox in persistence
    auth/            Argon2id, JWT
    payments/        deterministic local gateway
    observability/   logs, metrics, tracing
  main/              container, lifespan, ASGI app, server, admin tool
migrations/          Alembic environment and versions
tests/               unit, application, infrastructure, e2e, architecture, integration
```

---

## 4. Domain model and invariants

- **Money** is integer minor units plus an uppercase ISO-4217 code. No floats.
  Amounts are bounded by `2**53 - 1` so they stay exact in JavaScript clients.
- **Customer** normalises email and name; credentials live in **Account**.
- **Product** name is 1–160 chars; price is strictly positive.
- **InventoryItem** tracks `available` and `reserved`. It decides whether stock
  can be reserved; it never goes negative.
- **Cart** allows 1–99 units per line, merges duplicates, rejects mixed
  currencies and prices lines when added.
- **Order** derives its total from line totals, starts `pending_payment`, and has
  exactly two transitions: `pay` (pending → paid) and `cancel`
  (pending → cancelled). Paid and cancelled are terminal.
- **Payment** is `pending` until a provider outcome resolves it exactly once.
- **Account** enforces the 12–128 character password policy and a closed role set
  (`customer`, `admin`); hashing itself is an application port.

Expected failures use `Ok`/`Err`. Database outages, programming bugs and
unexpected provider exceptions stay exceptions and become safe HTTP 5xx.

---

## 5. API

All request bodies reject unknown fields (`422`). Errors have one shape:

```json
{"error": {"type": "insufficient_stock", "message": "...", "details": {"productId": "..."}}}
```

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/register` | — | Register; returns access token |
| POST | `/auth/login` | — | Credentials → access token |
| GET | `/auth/me` | bearer | Current customer |
| GET | `/customers/{id}` | owner/admin | Customer profile |
| GET | `/products` | — | Paginated catalogue (`limit`, `offset`) |
| GET | `/products/{id}` | — | Cached product read |
| POST | `/products` | admin | Create product + initial stock |
| GET | `/customers/{id}/cart` | owner/admin | Read cart |
| POST | `/customers/{id}/cart/items` | owner/admin | Add/increase line |
| DELETE | `/customers/{id}/cart/items/{productId}` | owner/admin | Remove line |
| POST | `/orders` | owner/admin | Turn cart into an order, reserve stock |
| GET | `/orders/{id}` | owner/admin | Read order |
| POST | `/orders/{id}/cancel` | owner/admin | Cancel + release stock |
| POST | `/orders/{id}/pay` | owner/admin | Charge a pending order |
| POST | `/checkout` | owner/admin | Idempotent cart checkout |
| GET | `/health` | — | Liveness |
| GET | `/ready` | — | Dependency readiness |
| GET | `/metrics` | — | Prometheus exposition |

Cross-customer access returns `403`, not `404`; this deliberately reveals that a
resource exists. A privacy-first deployment would return `404` instead.

`POST /orders/{id}/pay` is safe to retry after success: it returns the resolved
payment without charging again. The payment id is the provider reference, so a
real gateway deduplicates repeated charges with the same reference. Checkout is
still the recommended path because it also has an explicit HTTP idempotency key.

Checkout contract:

| Outcome | Status |
| --- | --- |
| New successful checkout | `201` |
| Replay of a completed key | `200` (`replayed: true`) |
| Provider outcome unknown / captured but DB not finalised | `202` (`requiresConfirmation: true`) |
| Card declined | `402` |
| Same key, different customer/currency | `409 idempotency_key_reused` |
| Same key currently processing | `409 checkout_in_progress` |
| Missing key | `400 idempotency_key_required` |

---

## 6. Checkout, compensation and reconciliation

```text
1. transaction: load cart → verify prices → reserve stock
                create order + pending payment + order.created
                clear cart
                COMMIT
2. provider charge          ← outside every database transaction
3a. success: transaction: payment succeeded, order paid,
             commit reservation, stage order.paid + payment.succeeded
3b. decline: transaction: payment failed, order cancelled,
             release stock, restore the cart,
             stage order.cancelled + payment.failed
3c. DB failure after capture: return 202 and log a CRITICAL reconciliation
    record; money moved, the order stays pending for an operator
3d. provider threw/timeout: return 202 with requiresConfirmation and keep the
    pending order + reservation; replaying the key returns the same state
```

Why not one transaction? PostgreSQL cannot roll back a card charge. Holding a
transaction open across a network call exhausts connections and lengthens lock
waits. The workflow is a saga with explicit compensations and one unavoidable
ambiguous state.

HTTP idempotency is different from provider idempotency and from consumer inbox
dedupe:

- HTTP: `customer_id + Idempotency-Key`, atomic `SET NX EX` claim in Redis,
  24 h completed record, 30 s in-progress claim, input fingerprint.
- Provider: the payment id is passed as the provider reference; a real gateway
  maps it to its own idempotency key.
- Consumer: a durable `inbox_messages` row in the same transaction as the work.

Declines do not record a "failed result" as the idempotent response. The claim is
released so the customer can fix the cart and retry; the cart is restored.

---

## 7. PostgreSQL and transactions

- `AsyncEngine`, `async_sessionmaker`, SQLAlchemy 2 style `select()` only.
- ORM models are persistence models; explicit mappers convert to/from domain
  dataclasses. ORM objects never reach the domain or the API.
- Writes use real `INSERT ... ON CONFLICT DO UPDATE`; no fake upserts.
- A unit of work opens a **SERIALIZABLE** transaction, exposes repositories, and
  commits only when the use case asks. Exiting without commit rolls back.
- SQLSTATE `40001`/`40P01` become `SerializationFailureError`; checkout and
  payment retry at most three times, each with a fresh transaction. Unique
  violations become `ConflictError` (duplicate email → `409`). Lock timeouts are
  translated separately.
- Inventory and order rows are read with `SELECT ... FOR UPDATE`; every checkout
  locks inventory rows in ascending product-id order to reduce deadlocks.
- Indexes: product `created_at`, order `customer_id`, a partial outbox index on
  `next_attempt_at` for due, unpublished, non-dead-lettered rows.
- Constraints enforce the same rules as the domain (status sets, positive
  quantities, non-negative stock), so bad data cannot be written by another
  service either.

The integration test starts PostgreSQL 16 with Testcontainers (or uses
`TEST_DATABASE_URL`) and races two checkouts for the last unit. Exactly one
succeeds; the other receives `insufficient_stock`; stock ends at `(0, 0)` and
exactly one paid order exists.

---

## 7.1 Failure behavior at a glance

| Failure | Behavior |
| --- | --- |
| PostgreSQL unavailable at startup | process exits; `/ready` can never be green |
| PostgreSQL unavailable mid-flight | transactions fail, safe `500`, no partial business state |
| Redis unavailable | reads fall back to PostgreSQL; checkout idempotency fails closed; rate limiting fails open |
| Kafka unavailable | API keeps serving; outbox rows accumulate and retry; `/ready` reports Kafka not ready (non-critical); consumer retries with seek-back |
| Kafka unavailable at producer startup | the producer start is logged; outbox rows remain durable; restart the task to reconnect (Kafka is marked non-critical for readiness) |
| Payment provider timeout | `202` with `requiresConfirmation`; pending order and reservation are kept; replaying the key returns the same state without a second charge |
| Payment captured, DB finalisation failed | `202`; CRITICAL log with order/payment ids; payment stays pending in the database for reconciliation |
| Duplicate checkout request | one charge; the stored result is replayed |
| Duplicate Kafka message | one inbox row; the duplicate handler returns without re-applying effects; offset committed |

## 8. Redis, outbox, Kafka and inbox

**Redis is never the source of truth.** Every use answers: what if it is down?

| Use | Key / TTL | Redis down |
| --- | --- | --- |
| Product cache | `product:v1:{id}`, 60 s | read falls back to PostgreSQL |
| Idempotency | `idem:v1:checkout:{customer}:{key}`, 24 h / 30 s claim | checkout fails closed |
| Rate limit | `rl:v1:{scope}:{ip}`, fixed window | fails open, logged |

**Outbox:** business state and the event row commit atomically. The worker polls
every second, publishes a batch of 50, marks rows published, and applies
backoff 1s → 2s → 4s → 8s (cap 60s) for five attempts before dead-lettering.
The publisher is called outside the producing transaction. Events remain
replayable from the table.

**Kafka:** `order-events`, keyed by order id, idempotent producer, manual offset
commits. The consumer inserts `inbox_messages(event_id)` and performs its work in
one transaction, commits the offset only afterwards, and seeks back on failure.
Poison messages are logged and skipped (a real deployment would route them to a
DLQ).

**Domain events vs integration messages:** `DomainEvent` is a business fact;
`IntegrationEventMessage` is a transport envelope with `id`, `name`,
`occurredAt`, `payload`.

---

## 9. Security

- Argon2id (time cost 3, 64 MiB, parallelism 4) runs in a thread pool; unknown
  emails execute a dummy verification so login timing does not enumerate users.
- JWT is HS256 only, with issuer, audience, `exp`, `iat`, `sub` and a required
  claim list. Production refuses to start without a ≥32-character secret.
- Password policy: 12–128 characters. Hashes are never serialised.
- Ownership and admin policies live in `application/auth/policies.py`; routes
  only extract the principal.
- Rate limiting: 120/min general, 10/min on `/auth`, keyed by client IP
  (documented proxy caveat). `429` includes `Retry-After`.
- Security headers, `Cache-Control: no-store`, strict Pydantic models, parameterised
  SQL, CORS disabled unless an explicit allowlist is configured.
- Logs redact `password`, `authorization`, `token`, `jwt_secret` and card fields.
  Request bodies are never logged.

---

## 10. Observability

- JSON logs with timestamp, level, request id, method, matched route, status,
  duration and error type. One `X-Request-ID` is accepted or generated and echoed.
- Prometheus: HTTP count/latency by method/route/status, checkout outcomes,
  payment failures, auth failures, rate-limit rejections, outbox published/
  failed/dead-lettered/pending, Kafka consumer outcomes.
- `GET /metrics` is excluded from OpenAPI and cache headers.
- OpenTelemetry is opt-in (`OTEL_ENABLED=true`) and instruments FastAPI and
  SQLAlchemy without making startup depend on a collector.

---

## 11. Testing

```bash
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/mypy app
.venv/bin/python -m pytest -q
```

- **Unit/domain** — money, currency, carts, inventory transitions, order and
  payment state machines, Result semantics.
- **Application** — registration/login (including timing equalisation), ownership,
  reservation, cancellation, payment, checkout replay, decline compensation,
  unknown provider outcome, outbox backoff/dead-lettering.
- **HTTP e2e** — real routing, DI, middleware, validation, error mapping, status
  codes, cursor-free pagination, metrics endpoints.
- **Architecture** — AST import-boundary checks, plus call-level checks that
  domain/application never read an ambient clock or generate UUIDs directly;
  a violation fails the suite. The design-pattern inventory lives in
  [`PATTERNS.md`](PATTERNS.md).
- **PostgreSQL integration** — real migrations, real locks, concurrent checkout,
  outbox publication. Uses `TEST_DATABASE_URL` if set, else Testcontainers;
  skips with a clear message when Docker is unavailable.
- **Redis integration** — cache TTL, atomic idempotency claim/complete/replay,
  rate-limit rejection and fail-open behavior against a real Redis container.
- **Type checking** — `mypy` over every application module, including the
  Pydantic plugin; `Literal` results enable precise `Ok`/`Err` narrowing.

No mocks stand in for PostgreSQL behaviour where PostgreSQL semantics matter.

---

## 12. Load testing

```bash
k6 run -e BASE_URL=http://localhost:3000 \
       -e PRODUCT_ID=<id> loadtest/reads.js

k6 run -e BASE_URL=http://localhost:3000 \
       -e EMAIL=alice@example.com -e PASSWORD=correct-horse-battery \
       -e PRODUCT_ID=<id> loadtest/checkout.js
```

Raise `RATE_LIMIT_MAX` for the run, otherwise `429`s are the correct result and
mask database behaviour. Measure p50/p95/p99, error rate, connection saturation,
Redis latency and outbox lag before changing anything.

---

## 13. Docker and CI

- Multi-stage build, `python:3.12-slim`, non-root UID 10001, health check,
  no secrets in the image, migrations shipped in the image.
- Compose runs app + migrate + PostgreSQL + Redis + Kafka (KRaft) + Prometheus +
  Grafana. The app container is read-only with a `/tmp` tmpfs.
- CI: format, lint, type check, compile, all tests against PostgreSQL and Redis
  containers, Docker build, non-root assertion and a private-key/access-key scan.

---

## 14. AWS deployment outline

`infra/terraform/` contains a baseline for ECS/Fargate behind an ALB, RDS
PostgreSQL, ElastiCache Redis, ECR, Secrets Manager, CloudWatch Logs and a VPC.
Kafka is optional because MSK is the most expensive dependency; the local
Compose stack is the Kafka reference. The configuration is intentionally a
starting point: it has not been applied to an AWS account and must be reviewed
for your organisation's networking, backup and least-privilege policies.

Production notes:

- One ECS service per deployment; migrations as a one-off task, never on every
  task start.
- RDS Multi-AZ, automated backups, deletion protection; ElastiCache in private
  subnets; MSK only when Kafka is genuinely needed.
- Secrets Manager for `DATABASE_URL` and `JWT_SECRET`; task role with no wildcard
  permissions.
- ALB health check `/health`; readiness `/ready` for deployment gating.
- Run more API replicas than outbox workers if you later split workers; one
  publisher per environment is enough today.
- Add WAF/rate limiting at the edge; the application limiter is per replica when
  Redis is absent.

---

## 15. Configuration

| Variable | Default | Notes |
| --- | --- | --- |
| `PORT` | `3000` | HTTP port |
| `NODE_ENV` | `development` | `production` enforces JWT secret |
| `DATABASE_URL` | unset | asyncpg URL; unset → in-memory |
| `REDIS_URL` | unset | unset → in-process adapters |
| `KAFKA_BROKERS` | empty | comma separated; unset → log publisher |
| `JWT_SECRET` | dev fallback | required in production, ≥32 chars |
| `JWT_ISSUER` / `JWT_AUDIENCE` | `ecommerce-backend` / `ecommerce-api` | pinned on verify |
| `ACCESS_TOKEN_TTL_SECONDS` | `900` | 60–86400 |
| `BOOTSTRAP_ADMIN_EMAILS` | empty | comma separated |
| `RATE_LIMIT_MAX` / window | `120` / `60` | general |
| `AUTH_RATE_LIMIT_MAX` / window | `10` / `60` | `/auth/*` |
| `OUTBOX_POLL_INTERVAL_MS` | `1000` | ≥100 |
| `LOG_LEVEL` / `LOG_JSON` | `INFO` / `true` | structured logs |
| `OTEL_ENABLED` / endpoint | `false` | optional tracing |
| `CORS_ORIGINS` | empty | comma-separated allowlist |

Unknown configuration is ignored; invalid configuration stops startup. Domain
and application code never read the environment.

---

## 16. Design decisions and trade-offs

See [`PATTERNS.md`](PATTERNS.md) for the pattern register: which patterns are
implemented and verified, which the architecture merely supports, and which were
deliberately rejected.

- **Modular monolith first.** Microservices would multiply the failure surface
  before the business rules are stable. Bounded contexts are already separated
  by packages and ports; extraction would be justified by independent scaling or
  team ownership, not fashion.
- **Functional core.** Frozen dataclasses and pure functions make the domain
  deterministic and cheap to test. Classes exist where identity or lifecycle
  matters (use cases, adapters).
- **Result for expected failures.** It makes error handling explicit and keeps
  business outcomes out of exception control flow; unexpected faults still
  raise.
- **SERIALIZABLE + retry.** Correctness first. It costs throughput under
  contention; the alternative (weaker isolation plus ad-hoc locks) is harder to
  reason about. Retries are bounded and only for retryable SQLSTATEs.
- **Two commits before charging.** The pending order and payment must be durable
  before the provider call. A crash after commit leaves a reconcilable order, not
  an untracked charge.
- **HTTP 403 for cross-customer access.** Documented existence leak; `404` is a
  one-line change if privacy wins.
- **In-memory adapters are first-class.** They make the project runnable and
  testable without infrastructure and preserve the transaction contract with a
  snapshot. They are not a production database.
- **No heavyweight DI framework.** Explicit composition is easier to follow and
  debug in a learning project.

---

## 17. Known limitations

- Reconciliation after an ambiguous capture is an operator workflow: the API
  returns `202` with the order id and emits a CRITICAL log, but there is no admin
  reconciliation endpoint yet. Kafka producer startup failure similarly needs a
  task restart; the outbox keeps the events safe until then.
- The Kafka consumer's downstream effect is a logged seam; fulfilment, email and
  analytics are intentionally out of scope.
- No refresh tokens, token revocation, MFA or password reset.
- Rate limiting is per-IP and per-replica without Redis; proxy trust must be
  configured at the load balancer.
- The in-memory gateway is deterministic by design; a real PSP adapter must
  implement provider idempotency and signature verification.
- Terraform is a reviewed baseline, not a validated production deployment.
- The Grafana dashboard is intentionally small; extend it with outbox lag and
  database pool metrics for production.

---

## 18. Senior interview prompts this project prepares you for

1. Why does the domain not import FastAPI, and why isn't `Depends()` dependency
   inversion?
2. Why separate SQLAlchemy models from domain entities? What breaks if you don't?
3. Why does checkout need an idempotency key, and why is the payment call outside
   the transaction?
4. How does the outbox close the dual-write gap? What happens if Kafka is down?
5. Why is Kafka at-least-once, and how does the inbox make consumers idempotent?
6. What happens on a PostgreSQL serialization failure? Which retries are safe?
7. Payment succeeded but the database commit failed — walk through recovery.
8. Redis is down: which requests still succeed, which fail, and why?
9. Where is `SELECT FOR UPDATE` required, and what deadlock does product-id
   ordering avoid?
10. How would you trace one checkout across HTTP, PostgreSQL, outbox and Kafka?
11. How would you scale this horizontally, and what breaks first?
12. When would extracting a service be justified here?

---

## 19. Learning roadmap

The implementation follows the phase order in `project_blue_print.txt`:
domain and Python foundations; application use cases; FastAPI HTTP; Pydantic and
errors; PostgreSQL; SQLAlchemy; Alembic; transactions/UoW; auth; Redis; Kafka;
outbox; inbox; checkout/payments; workers; observability; Testcontainers;
k6; Docker; CI/CD. AWS/Terraform remain a baseline to review and apply.

If you change the architecture, change the architecture test in the same commit.
