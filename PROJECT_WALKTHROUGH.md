# E-commerce Backend — Complete Project Walkthrough

> Learning guide for this repository: **FastAPI + Clean Architecture + PostgreSQL + Redis + Kafka**.
> Everything here is derived from the actual source in `app/`, not from the aspiration
> document. Where behaviour is subtle, the exact code is quoted.

**How to read this file**

| If you have… | Read |
| --- | --- |
| 10 minutes | §1 mental model, §2 repo map, §11 one full request trace |
| 1 hour | §1 → §6 (layer by layer, with code) |
| Half a day | Everything, then re-read §3 (dependency rule) and §13 (concurrency) |
| An interview tomorrow | §1, §12, §13, §17, §19 |

Table of contents

1. [The 60-second mental model](#1-the-60-second-mental-model)
2. [Repository map](#2-repository-map)
3. [The dependency rule and how it is enforced](#3-the-dependency-rule-and-how-it-is-enforced)
4. [Layer 1 — Domain (pure business rules)](#4-layer-1--domain-pure-business-rules)
5. [Layer 2 — Application (use cases and ports)](#5-layer-2--application-use-cases-and-ports)
6. [Layer 3 — Infrastructure: HTTP adapter](#6-layer-3--infrastructure-http-adapter)
7. [Layer 3b — Infrastructure: persistence, Redis, Kafka](#7-layer-3b--infrastructure-persistence-redis-kafka)
8. [Layer 4 — Bootstrap and composition root](#8-layer-4--bootstrap-and-composition-root)
9. [Workflow A — Request lifecycle (generic)](#9-workflow-a--request-lifecycle-generic)
10. [Workflow B — Registration, login, authorization](#10-workflow-b--registration-login-authorization)
11. [Workflow C — One full request trace: `POST /checkout`](#11-workflow-c--one-full-request-trace-post-checkout)
12. [Workflow D — Checkout saga: success, decline, ambiguity](#12-workflow-d--checkout-saga-success-decline-ambiguity)
13. [Workflow E — Outbox → Kafka → Inbox](#13-workflow-e--outbox--kafka--inbox)
14. [Workflow F — Cart → order → payment → cancel](#14-workflow-f--cart--order--payment--cancel)
15. [Workflow G — Startup and shutdown](#15-workflow-g--startup-and-shutdown)
16. [Concurrency, locking and retries](#16-concurrency-locking-and-retries)
17. [Database schema and invariants](#17-database-schema-and-invariants)
18. [Failure matrix](#18-failure-matrix)
19. [Error codes → HTTP status](#19-error-codes--http-status)
20. [Testing strategy](#20-testing-strategy)
21. [Running it locally, Docker, CI](#21-running-it-locally-docker-ci)
22. [Design decisions and trade-offs](#22-design-decisions-and-trade-offs)
23. [Known gaps](#23-known-gaps)
24. [Interview questions and model answers](#24-interview-questions-and-model-answers)
25. [Glossary](#25-glossary)
26. [Recipe: add a new endpoint](#26-recipe-add-a-new-endpoint)
27. [Gotchas worth knowing](#27-gotchas-worth-knowing)

---

## 1. The 60-second mental model

This is a **modular monolith** — one deployable process — with four strictly ordered layers:

```text
main/            composition root: build everything, start workers
   |
infrastructure/  FastAPI, SQLAlchemy, Redis, Kafka, JWT, Argon2, Prometheus
   |
application/     use cases, ports (Protocols), policies
   |
domain/          entities, value objects, invariants, domain events
```

Arrows point **inward only**. The domain is plain Python: no framework, no clock,
no UUID, no database. The application layer orchestrates domain rules through
**ports** (Protocols) it owns. Infrastructure implements those ports. `main`
constructs the graph.

Three ideas make the whole thing click:

1. **Expected failures are values; unexpected failures are exceptions.**
   `Result[T, E]` = `Ok(value)` or `Err(error)`. `insufficient_stock` is an `Err`.
   A dead database connection is an exception that becomes a safe `500`.
2. **Nondeterminism is injected.** `Clock` is the only source of "now";
   `IdGenerator` is the only source of IDs (including idempotency claim tokens).
   That is why the domain and use cases are deterministic and testable.
3. **Crossing a process boundary requires a message, not a transaction.**
   Business state + outbox row commit together; a worker publishes afterwards.
   Checkout calls the payment provider *outside* every transaction and
   compensates explicitly when the provider says no.

Stack: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async + asyncpg,
Alembic, Redis (`redis.asyncio`), aiokafka, PyJWT (HS256), Argon2id,
Prometheus client, optional OpenTelemetry.

---

## 2. Repository map

```text
app/
  domain/
    shared/       result.py  errors.py  events.py  instant.py
    customer/     customer.py  events.py
    product/      product.py  money.py
    inventory/    inventory_item.py
    cart/         cart.py  cart_item.py
    order/        order.py  order_item.py  order_status.py  events.py
    payment/      payment.py  events.py
    auth/         account.py  role.py
  application/
    ports/        clock  id_generator  unit_of_work  payment_gateway  cache
                  idempotency_store  rate_limiter  event_publisher  outbox
                  inbox_store  password_hasher  token_service
      repositories/  customer account product inventory cart order payment
    auth/         session  register_customer  login  authenticate_token  policies
    customer/     get_customer
    product/      create_product  get_product  list_products  cache
    cart/         add_cart_item  remove_cart_item  get_cart  restore_cart
    order/        create_order  get_order  cancel_order
    payment/      process_payment  reservations
    checkout/     checkout.py          ← the saga
    outbox/       stage_event  dispatch_outbox  backoff
    errors.py                          ← ConflictError, SerializationFailureError
  infrastructure/
    config/       settings.py          ← pydantic-settings, fail fast
    http/
      app.py  context.py               ← FastAPI assembly + HttpContainer Protocol
      routers/      auth customer product cart order checkout health common
      controllers/  one module per router, returns HttpOutcome
      dependencies/ providers.py       ← Depends() wiring only
      schemas/      models.py          ← Pydantic wire models (camelCase)
      presenters/   presenters.py      ← domain → response models
      exception_handlers/ mapping.py handlers.py
      middleware/   request_context.py rate_limit.py
    persistence/
      in_memory/    store repositories outbox cache idempotency rate_limiter
      sqlalchemy/   models mappers repositories session inbox errors
    transactions/   in_memory.py  sqlalchemy_uow.py
    redis/          client cache idempotency rate_limiter
    kafka/          messages topics publishers consumer
    outbox/         worker.py
    inbox/          in_memory.py
    auth/           password_hasher.py jwt_service.py
    payments/       in_memory_gateway.py
    observability/  logging metrics tracing
    health/         checks.py
    system/         clock.py ids.py
  main/             container.py lifespan.py asgi.py server.py grant_admin.py
migrations/versions/ 0001_initial_schema.py 0002_transactional_messaging.py
tests/
  unit/domain        pure rules
  unit/application   use cases with fakes
  unit/infrastructure JWT
  integration        real PostgreSQL + real Redis (Testcontainers)
  e2e                real FastAPI routing via httpx ASGITransport
  architecture       AST import-boundary test
  support            harness.py fakes.py
docker/             prometheus, grafana provisioning
infra/terraform/    AWS baseline (reviewed, not applied)
loadtest/           k6 scripts
```

**ID conventions**: `cus_`, `cart_`, `ord_`, `pay_` + `IdGenerator.next_id()`.
Timestamps are ISO-8601 UTC strings everywhere outside the database
(`app/domain/shared/instant.py`), so the domain never touches `datetime.now()`.

---

## 3. The dependency rule and how it is enforced

```text
domain          -> domain only
application     -> application + domain
infrastructure  -> infrastructure + application + domain + libraries
main            -> everything (composition root only)
nothing         -> main
```

Forbidden imports, checked by `tests/architecture/test_import_boundaries.py`:

```python
THIRD_PARTY_FORBIDDEN = {
    "domain": {"fastapi", "pydantic", "pydantic_settings", "sqlalchemy",
               "asyncpg", "redis", "aiokafka", "jwt", "argon2",
               "prometheus_client", "opentelemetry", "os", "uuid", "dotenv"},
    "application": {  # same list
        ... },
    "infrastructure": set(),
    "main": set(),
}

APP_FORBIDDEN = {
    "domain": {"app.application", "app.infrastructure", "app.main"},
    "application": {"app.infrastructure", "app.main"},
    "infrastructure": {"app.main"},
    "main": set(),
}
```

The test walks every module with `ast`, resolves relative imports, and fails CI
on a violation. So the architecture is not a convention you can forget — it is a
test.

Why `infrastructure -> app.main` is banned: the HTTP layer must not import the
container. It depends on the `HttpContainer` **Protocol** in
`app/infrastructure/http/context.py` instead:

```python
class HttpContainer(Protocol):
    settings: Settings
    metrics: Metrics
    engine: AsyncEngine | None
    rate_limiter: RateLimiter
    ...
    checkout: Checkout

    async def check_readiness(self) -> list[CheckResult]: ...
```

`app/main/container.py` happens to satisfy it structurally. Dependency
inversion at the last inch, without a circular import.

**FastAPI `Depends()` is not the architecture's inversion mechanism.** It is a
wiring adapter at the edge. Providers return already-constructed use cases:

```python
def _checkout(container: ContainerDep) -> Checkout:
    return container.checkout

CheckoutDep = Annotated[Checkout, Depends(_checkout)]
```

No route ever constructs a repository, reads an env var, or makes a business
decision.

---

## 4. Layer 1 — Domain (pure business rules)

### 4.1 `Result`: expected failures as data

`app/domain/shared/result.py`:

```python
@dataclass(frozen=True, slots=True)
class Ok(Generic[T]):
    value: T

    @property
    def ok(self) -> Literal[True]:
        return True


@dataclass(frozen=True, slots=True)
class Err(Generic[E]):
    error: E

    @property
    def ok(self) -> Literal[False]:
        return False


Result = Union[Ok[T], Err[E]]
```

The `Literal[True]` / `Literal[False]` annotations are deliberate: after
`if not result.ok:` mypy narrows to `Err`, so `result.error` type-checks without
casts. `unwrap()` exists for invariants a prior check already guaranteed
(e.g. multiplying a cart line whose quantity was validated at creation).

`Error` is a frozen dataclass with `type`, `message`, `details` — the exact
shape the HTTP layer serialises.

### 4.2 Money: integers, never floats

`app/domain/product/money.py`:

```python
CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")
MAX_SAFE_AMOUNT = 2**53 - 1

@dataclass(frozen=True, slots=True)
class Money:
    amount_in_minor_units: int
    currency: str


def is_integer(value: Any) -> bool:
    """Python bool is an int; quantities and money must reject it."""
    return isinstance(value, int) and not isinstance(value, bool)
```

`add_money` returns `Err(currency_mismatch)` when currencies differ.
`multiply_money` rejects non-integers and overflow. The `2**53 - 1` bound keeps
amounts exact in JavaScript clients (IEEE-754 safe integer), so `12999` means
`$129.99` and never `129.99000000000001`.

### 4.3 Inventory decides whether stock can be promised

`app/domain/inventory/inventory_item.py`:

```python
@dataclass(frozen=True, slots=True)
class InventoryItem:
    id: InventoryId
    product_id: str
    available: int
    reserved: int
    updated_at: str


def reserve_stock(item, quantity, reserved_at) -> Result[InventoryItem, Error]:
    availability = check_availability(item, quantity)
    if not availability.ok:
        return err(...)          # type="insufficient_stock"
    return ok(replace(
        item,
        available=item.available - quantity,
        reserved=item.reserved + quantity,
        updated_at=reserved_at,
    ))
```

Four pure transitions, each a `Result`:

| Function | Effect on `available` / `reserved` | Used by |
| --- | --- | --- |
| `reserve_stock` | `-q` / `+q` | create order, checkout |
| `release_stock` | `+q` / `-q` | cancel, decline compensation |
| `commit_reservation` | `0` / `-q` | payment success (stock leaves) |
| `restock` | `+q` / `0` | admin/catalogue restock |

`release_stock` and `commit_reservation` refuse to remove more than is
`reserved` — the aggregate can never invent stock.

### 4.4 Cart: priced snapshot, currency invariant, quantity cap

```python
MAX_ITEM_QUANTITY = 99

def add_item(cart, *, product_id, quantity, unit_price, added_at):
    candidate = create_cart_item(product_id=product_id, quantity=quantity,
                                 unit_price=unit_price)
    if not candidate.ok:
        return candidate              # 1..99 enforced

    cart_currency = cart.items[0].unit_price.currency if cart.items else None
    if cart_currency is not None and cart_currency != unit_price.currency:
        return err(Error(type="cart_currency_mismatch", ...))

    existing = next((i for i in cart.items if i.product_id == product_id), None)
    if existing is None:
        return ok(replace(cart, items=(*cart.items, candidate.value), ...))

    merged_quantity = existing.quantity + candidate.value.quantity
    if merged_quantity > MAX_ITEM_QUANTITY:
        return err(Error(type="invalid_cart_quantity", ...))
    ...
```

Details that matter: duplicate lines **merge**, the merged line **re-prices** to
the current unit price, and a cart has a single currency derived from its first
line. `clear_cart` is a pure replacement, so restoring a cart is just another
`replace`.

### 4.5 Order: derived total, exactly two transitions

```python
PENDING_PAYMENT = "pending_payment"
PAID = "paid"
CANCELLED = "cancelled"

def pay_order(order, paid_at) -> Result[Order, Error]:
    if order.status == PAID:
        return err(Error(type="order_already_paid", ...))
    if order.status == CANCELLED:
        return err(Error(type="order_cancelled", ...))
    return ok(replace(order, status=PAID, paid_at=paid_at, updated_at=paid_at))

def cancel_order(order, cancelled_at) -> Result[Order, Error]:
    if order.status == PAID:
        return err(Error(type="order_already_paid", ...))
    if order.status == CANCELLED:
        return err(Error(type="order_cancelled", ...))
    return ok(replace(order, status=CANCELLED, ...))
```

`create_order` sums `line_total`s with `add_money` and refuses an empty order, so
the total can never be client-supplied. `paid` and `cancelled` are terminal —
each illegal transition is a named error, not an exception.

### 4.6 Payment resolves once

```python
PENDING, SUCCEEDED, FAILED = "pending", "succeeded", "failed"

def succeed_payment(payment, provider_reference, resolved_at):
    if not is_pending(payment):
        return err(Error(type="payment_already_resolved", ...))
    return ok(replace(payment, status=SUCCEEDED,
                      provider_reference=provider_reference, ...))
```

`fail_payment` is symmetric. This is what stops a retried charge from
double-resolving a payment row.

### 4.7 Customer and Account are separate aggregates

- `Customer`: profile only. Email lower-cased and trimmed, 1–120 char name.
- `Account`: credential record, one per customer. `validate_password` enforces
  12–128 chars — a policy the domain owns; **hashing** is an application port.

Splitting them means a profile read never loads a password hash, and Pydantic
response models structurally cannot leak it (there is no field for it).

### 4.8 Domain events are business facts

```python
@dataclass(frozen=True, slots=True)
class DomainEvent:
    name: str
    occurred_at: str
    payload: Mapping[str, Any] = field(default_factory=dict)

    def to_message(self, message_id: str) -> dict[str, Any]:
        return {"id": message_id, "name": self.name,
                "occurredAt": self.occurred_at, "payload": dict(self.payload)}
```

`app/domain/order/events.py` builds `order.created`, `order.paid`,
`order.cancelled`; payment events live beside the payment aggregate. Note the
distinct Kafka envelope (`IntegrationEventMessage`) in §13 — transport shape is
deliberately not the same class.

**What the domain does not do**: no I/O, no `datetime.now()`, no `uuid4()`, no
framework exceptions. Every function takes `now` as a parameter.

---

## 5. Layer 2 — Application (use cases and ports)

### 5.1 Ports: capabilities, not technologies

```python
@runtime_checkable
class UnitOfWork(Protocol):
    @property
    def carts(self) -> CartRepository: ...
    @property
    def orders(self) -> OrderRepository: ...
    ...
    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, exc_type, exc, traceback) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...
```

`UnitOfWork` is the transaction boundary *and* the repository registry. The
docstring states the contract: **leaving the context without `commit()` discards
work**, so a use case cannot commit by accident.

Other ports: `Clock.now_iso()`, `IdGenerator.next_id()`, `Cache`,
`IdempotencyStore`, `RateLimiter`, `EventPublisher`, `OutboxRepository`,
`InboxStore`, `PasswordHasher`, `TokenService`, `PaymentGateway`.

Port docstrings carry semantics the type system cannot:

```python
class OrderRepository(Protocol):
    """Lookups must lock rows in a locking unit of work."""
    async def find_by_id(self, order_id: str) -> Order | None: ...
    async def save(self, order: Order) -> None: ...
```

### 5.2 Policies: authorization is an application decision

`app/application/auth/policies.py`:

```python
def can_act_for_customer(principal: Principal, customer_id: str) -> bool:
    """Admins may act for anyone; everybody else only for themselves."""
    return principal.is_admin or principal.customer_id == customer_id

def can_manage_catalogue(principal: Principal) -> bool:
    return principal.is_admin
```

Routes only *extract* the principal. Whether it may act is decided here, inside
the use case, so the rule is identical for HTTP, a future gRPC adapter, or a
worker.

### 5.3 The shape of every use case

A frozen dataclass with injected collaborators, an `execute()` returning
`Result`, and no framework imports:

```python
@dataclass(frozen=True, slots=True)
class AddCartItem:
    uow_factory: UnitOfWorkFactory
    clock: Clock
    ids: IdGenerator
    max_retries: int = MAX_RETRIES

    async def execute(self, principal, customer_id, data) -> Result[Cart, Error]:
        if not can_act_for_customer(principal, customer_id):
            return err(forbidden())

        now = self.clock.now_iso()

        for _ in range(self.max_retries):
            try:
                return await self._attempt(customer_id, data, now)
            except (SerializationFailureError, ConflictError):
                continue

        return err(Error(type="cart_conflict",
                         message="The cart was updated concurrently; retry"))

    async def _attempt(self, customer_id, data, now) -> Result[Cart, Error]:
        async with self.uow_factory() as uow:
            product = await uow.products.find_by_id(data.product_id)
            if product is None:
                return err(Error(type="product_not_found", ...))

            cart = await uow.carts.find_by_customer_id(customer_id)
            if cart is None:
                cart = create_cart(id=f"cart_{self.ids.next_id()}", ...)

            updated = add_item(cart, product_id=product.id,
                               quantity=data.quantity,
                               unit_price=product.price, added_at=now)
            if not updated.ok:
                return err(updated.error)

            await uow.carts.save(updated.value)
            await uow.commit()

        return ok(updated.value)
```

Read that twice — it is the template for the entire codebase:

1. Policy check → `Err(forbidden())`
2. Nondeterministic inputs from ports (`now`, ids)
3. Transaction opened with `async with self.uow_factory()`
4. Load → domain function → save → `commit()`
5. Concurrency exceptions (`SerializationFailureError`, `ConflictError`) are
   **retried at the use-case level** with a fresh transaction
6. Everything returns `Result`; nothing raises a business exception

`CreateOrder` follows the same pattern but adds reservation:

```python
for line in sorted(cart.items, key=lambda item: item.product_id):
    inventory = await uow.inventory.find_by_product_id(line.product_id)
    reserved = reserve_stock(inventory, line.quantity, now)
    if not reserved.ok:
        return err(Error(type=reserved.error.type, ..., details={"productId": ...}))
    ...
    await uow.inventory.save(reserved.value)
```

`sorted(...)` by `product_id` is not cosmetic: it makes every multi-row writer
take locks in the same order, which is how you avoid most deadlocks.

### 5.4 Shared application helpers

- `stage_event(outbox, event, message_id=..., now=...)` — inserts the outbox row
  **in the caller's transaction**. No commit of its own.
- `commit_reserved_stock` / `release_reserved_stock` — the two inventory
  transitions shared by checkout and standalone payment.
- `restore_cart_from_order` — compensation helper. It only fills an
  empty/missing cart and never overwrites a live one.

### 5.5 `application/errors.py`: concurrency faults are exceptions

```python
class ConflictError(Exception): ...
class LockTimeoutError(TimeoutError): ...
class SerializationFailureError(Exception): ...
class MigrationStateError(RuntimeError): ...
```

Why exceptions instead of `Result` here? These represent *infrastructure
realities* — a unique constraint, a `40001` abort — that adapters detect and use
cases translate. The translation is always explicit (`except
SerializationFailureError: continue`), never a blanket `except Exception`.

---

## 6. Layer 3 — Infrastructure: HTTP adapter

The HTTP path has five distinct jobs, and each lives in its own module:

```text
router      declares path, response_model, status codes, OpenAPI
controller  HTTP input → use-case input; Result → HttpOutcome
presenter   domain entity → Pydantic response model
schemas     request/response models (camelCase aliases, extra="forbid")
handlers    map errors to one JSON envelope
```

### 6.1 Router: declaration only

`app/infrastructure/http/routers/checkout.py`:

```python
router = APIRouter(tags=["checkout"], responses=ERROR_RESPONSES)


@router.post(
    "/checkout",
    response_model=CheckoutResponse,
    status_code=201,
    responses={
        200: {"model": CheckoutResponse,
              "description": "Idempotent replay of a completed checkout"},
        202: {"model": CheckoutResponse,
              "description": "Payment outcome requires confirmation"},
    },
    summary="Check out the cart exactly once per Idempotency-Key",
)
async def checkout(
    body: CheckoutRequest,
    principal: PrincipalDep,
    use_case: CheckoutDep,
    metrics: MetricsDep,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> RouteBody:
    return respond(
        await controller.checkout(principal, body, idempotency_key, use_case, metrics),
        response,
    )
```

The route has no `if`, no database, no construction. It validates, authenticates,
delegates, and renders.

### 6.2 The `respond()` trick: dynamic status, honest `response_model`

`app/infrastructure/http/routers/common.py`:

```python
RouteBody = BaseModel | Response


def respond(outcome: HttpOutcome, response: Response) -> RouteBody:
    """Set dynamic status/headers but return the model, never JSON by hand."""
    response.status_code = outcome.status_code
    if outcome.headers:
        response.headers.update(outcome.headers)
    if outcome.body is None:
        return Response(status_code=outcome.status_code)
    return outcome.body
```

`HttpOutcome` is `(status_code, body, headers)`. The route declares
`response_model`, FastAPI injects a mutable `Response`, and the controller's
status wins while FastAPI still validates and serialises the Pydantic body.
Returning a hand-built `JSONResponse` would silently disable schema validation.

### 6.3 Controller: translation + outcome metrics

```python
async def checkout(principal, body, idempotency_key, use_case, metrics) -> HttpOutcome:
    result = await use_case.execute(
        principal,
        CheckoutInput(
            customer_id=body.customer_id,
            currency=body.currency,
            idempotency_key=idempotency_key or "",
        ),
    )

    if isinstance(result, Err):
        if result.error.type == "payment_declined":
            metrics.payment_failure("declined")
        metrics.checkout(result.error.type)
        raise ApplicationException(result.error)

    if result.value.requires_confirmation:
        metrics.checkout("requires_confirmation")
        return HttpOutcome(202, checkout_response(result.value))

    if result.value.replayed:
        metrics.checkout("replayed")
        return HttpOutcome(200, checkout_response(result.value))

    metrics.checkout("succeeded")
    return HttpOutcome(201, checkout_response(result.value))
```

Controllers are the only place where an `Err` becomes an HTTP concern
(`ApplicationException`), and where a status is chosen. This is the whole
"business logic in routes" problem, solved by keeping the route 3 lines long.

### 6.4 Schemas: camelCase wire, snake_case Python

```python
class ApiModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=False)


class StrictRequest(ApiModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class CheckoutRequest(StrictRequest):
    customer_id: str = Field(alias="customerId", min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=3)
```

Two deliberate choices:

- `extra="forbid"` on every request body → unknown fields are a `422`, so typos
  and mass-assignment attempts fail loudly.
- Passwords are **not** stripped by the model: `StrictRequest` carries only
  `extra="forbid"`, and the comment says secrets must reach the domain
  byte-for-byte. Only identifier fields are trimmed, inside the use case.

Response models exist for every JSON route (`OrderResponse`, `PaymentResponse`,
`CheckoutResponse`, `ErrorResponse`, `ReadyResponse`, …). ORM rows never reach
them.

### 6.5 Presenters: pure mapping

```python
def order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        customer_id=order.customer_id,
        items=[OrderItemResponse(product_id=i.product_id, quantity=i.quantity,
                                 unit_price=money_response(i.unit_price),
                                 line_total=money_response(i.line_total))
               for i in order.items],
        total=money_response(order.total),
        status=order.status,
        ...
    )
```

No branching, no business rules. If a presenter needs an `if`, the rule belongs
in the domain.

### 6.6 Errors: one explicit table, then narrow fallbacks

`app/infrastructure/http/exception_handlers/mapping.py`:

```python
ERROR_STATUSES: dict[str, int] = {
    "unauthorized": 401,
    "forbidden": 403,
    "customer_not_found": 404, "product_not_found": 404,
    "order_not_found": 404, "cart_not_found": 404, "item_not_in_cart": 404,
    "email_taken": 409, "cart_empty": 409, "cart_currency_mismatch": 409,
    "cart_price_changed": 409, "order_conflict": 409,
    "order_already_paid": 409, "order_cancelled": 409,
    "payment_already_resolved": 409,
    "payment_requires_reconciliation": 409,
    "checkout_in_progress": 409, "checkout_timed_out": 409,
    "checkout_conflict": 409, "checkout_state_corrupt": 500,
    "idempotency_key_reused": 409, "idempotency_key_required": 400,
    "payment_declined": 402,
    "payment_decline_compensation_failed": 500,
    "rate_limited": 429, "conflict": 409, "internal_error": 500,
}


def status_for_error(error: Error) -> int:
    explicit = ERROR_STATUSES.get(error.type)
    if explicit is not None:
        return explicit
    if error.type.endswith("_not_found"):
        return 404
    if error.type.startswith("invalid_"):
        return 400
    return 500
```

Every response body has exactly one shape:

```json
{"error": {"type": "insufficient_stock", "message": "...", "details": {"productId": "prd_9"}}}
```

`ERROR_RESPONSES` derives the OpenAPI error set from the same table, so docs and
behaviour cannot drift. Validation errors (`422`) are given the same envelope by
the handler layer. A 5xx message is generic; the detail goes to logs.

### 6.7 Middleware: only truly cross-cutting concerns

`RequestContextMiddleware` — accepts or mints `X-Request-ID` (validated against
`^[A-Za-z0-9._:-]{1,128}$`), times the request, observes HTTP metrics,
attaches `Cache-Control: no-store` plus security headers
(`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`,
`Content-Security-Policy`), and emits one structured log line.

`RateLimitMiddleware` — skips `/health`, `/ready`, `/metrics`, `/docs`, `/redoc`,
`/openapi.json`; uses a stricter limiter for `/auth/`; returns `429` with
`Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`.

Neither touches business state, and authentication is **not** middleware — it is
a dependency (`get_principal`), because it produces a typed value the route
needs.

### 6.8 Dependencies: auth extraction, admin gate, use-case resolution

```python
async def get_principal(container, credentials) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        container.metrics.auth_failure("missing_bearer")
        raise ApplicationException(Error(type="unauthorized", ...))

    result = container.authenticate_token.execute(TokenInput(token=credentials.credentials))
    if isinstance(result, Err):
        container.metrics.auth_failure(result.error.type)
        raise ApplicationException(result.error)
    return result.value
```

`require_admin` wraps it with `can_manage_catalogue`. Both are thin; the decision
itself lives in `policies.py`.

---

## 7. Layer 3b — Infrastructure: persistence, Redis, Kafka

### 7.1 Session and engine

```python
def create_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(
        database_url,
        pool_pre_ping=True, pool_size=10, max_overflow=20,
        pool_timeout=5, pool_recycle=1800,
        connect_args={"server_settings": {"application_name": "ecommerce-backend"}},
    )


def create_session_factory(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=engine, class_=AsyncSession,
                              expire_on_commit=False, autoflush=False)
```

`expire_on_commit=False` so domain objects built from rows stay usable after
commit; `autoflush=False` so nothing hits the database implicitly — writes happen
only where the code says so.

### 7.2 Unit of work: SERIALIZABLE, explicit commit

```python
class SqlAlchemyUnitOfWork:
    async def __aenter__(self):
        self._session = self._session_factory()
        self._committed = False
        await self._session.connection(
            execution_options={"isolation_level": "SERIALIZABLE"}
        )
        ...
        self.orders = SqlAlchemyOrderRepository(self._session)
        self.inventory = SqlAlchemyInventoryRepository(self._session)
        ...
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        try:
            if not self._committed:
                await session.rollback()
        finally:
            await session.close()
            self._session = None
            self._committed = False

    async def commit(self) -> None:
        try:
            await self._session.commit()
        except SQLAlchemyError as exc:
            translated = translate_db_error(exc)
            await self._session.rollback()
            if translated is not None:
                raise translated from exc
            raise
        self._committed = True
```

Three properties fall out of this design:

- **No ambient transaction.** A use case decides where a transaction starts and
  ends; there is no request-scoped session middleware.
- **Rollback is the default.** Forgetting `commit()` loses the work, which is the
  safe failure direction.
- **Errors are translated at the boundary.** SQLSTATE `23505` → `ConflictError`,
  `40001`/`40P01` → `SerializationFailureError`, `55P03`/`57014` →
  `LockTimeoutError`. Anything unrecognised stays an unexpected exception → `500`.

### 7.3 Repositories: real SQL, upserts and row locks

```python
class SqlAlchemyInventoryRepository(_BaseRepository):
    async def find_by_product_id(self, product_id: str) -> InventoryItem | None:
        result = await self._execute(
            select(InventoryItemModel)
            .where(InventoryItemModel.product_id == product_id)
            .with_for_update()
        )
        ...
```

- Reads that participate in a decision use `SELECT ... FOR UPDATE`
  (`inventory`, `orders`, `cart`, `payments`). A plain `session.get()` is used for
  `products` and `customers`, which are not contended.
- Writes are genuine upserts, not read-modify-write:

```python
statement = pg_insert(InventoryItemModel).values(...)
await self._execute(
    statement.on_conflict_do_update(
        index_elements=[InventoryItemModel.id],
        set_={"available": item.available, "reserved": item.reserved,
              "updated_at": parse_instant(item.updated_at)},
    )
)
```

- Child collections use "delete then re-insert" inside the same transaction
  (`cart_items`, `order_items`), which keeps the aggregate write atomic without
  change-tracking complexity.

### 7.4 Mappers: the ORM never leaks

`mappers.py` has one function per aggregate: `order_from_row`, `payment_from_row`,
… constructing domain dataclasses and converting `datetime` → ISO strings with
`format_instant`. Types flow one way: ORM model → domain entity on read;
domain entity → explicit column values on write. No `session.add(order)` anywhere.

### 7.5 Redis: three optional uses, all failing safely

`RedisIdempotencyStore` implements the port with three Lua scripts so
check-and-set is indivisible:

```lua
local state = redis.call('HMGET', KEYS[1], 'state', 'fingerprint', 'body')
if state[1] == 'completed' then return {'completed', state[2], state[3]} end
if state[1] == 'in_progress' then return {'in_progress', state[2], false} end
redis.call('HSET', KEYS[1], 'state', 'in_progress', 'fingerprint', ARGV[1],
  'claim', ARGV[2], 'body', '')
redis.call('EXPIRE', KEYS[1], ARGV[3])
return {'miss', ARGV[1], false}
```

`complete` and `release` only succeed when the stored `claim` token matches, so a
slow request can never overwrite a newer attempt's record. TTLs: 30 s for an
in-progress claim, 24 h for a completed record.

| Use | Key | If Redis is down |
| --- | --- | --- |
| Product cache | `product:v1:{id}`, 60 s | read falls back to PostgreSQL |
| Checkout idempotency | `idem:v1:checkout:{customer}:{key}` | checkout **fails closed** |
| Rate limiting | `rl:v1:{scope}:{ip}` | **fails open**, logged |

"Fails closed" for idempotency is intentional: without a shared claim store you
cannot promise a single charge, so refusing is safer than double charging.

`GetProduct` shows cache-aside done defensively — a cache exception is logged and
ignored, and an unparsable cached value is discarded:

```python
try:
    cached = await self.cache.get(key)
except Exception:
    logger.warning("cache_read_failed", exc_info=True)
    cached = None
```

### 7.6 Kafka producer and consumer

Producer (`KafkaEventPublisher`) is constructed with `acks="all"` and
`enable_idempotence=True`, and keyed by `orderId` so all events for one order
land on the same partition and stay ordered:

```python
await self._producer.send_and_wait(
    self._subject,
    json.dumps(event).encode("utf-8"),
    key=str(event.get("payload", {}).get("orderId", "")).encode("utf-8"),
)
```

Consumer (`KafkaEventConsumer`) uses `enable_auto_commit=False` and
`auto_offset_reset="earliest"`, polls with `getmany(timeout_ms=1000,
max_records=50)`, and:

```python
async with self._uow_factory() as uow:
    claimed = await uow.inbox.mark_processed(
        event_id=message.id, event_name=message.name,
        processed_at=self._clock.now_iso(),
    )
    if claimed:
        await self._handle(uow, message)
    await uow.commit()
...
await self._consumer.commit()      # offset only after the work committed
```

`claimed` is the idempotency signal: `False` means the inbox already has this
`event_id`, so the business effect is skipped but the offset is still committed
(at-least-once delivery, exactly-once effect). On failure it seeks back and
retries; on a schema-invalid ("poison") message it logs and commits to avoid a
hot loop.

### 7.7 Observability

- `metrics.py`: a **per-instance** `CollectorRegistry` (no duplicate-collector
  crash in tests), counters for HTTP/auth/rate-limit/checkout/payment/outbox/
  consumer, a latency histogram, and an outbox-pending gauge.
- `logging.py`: JSON formatter with a reserved-key blocklist and a
  `SENSITIVE_KEYS` set (`password`, `authorization`, `token`, `jwt_secret`,
  card fields) that renders `[redacted]`. Request bodies are never logged.
- `tracing.py`: OpenTelemetry instrumentation, enabled only when
  `OTEL_ENABLED=true`, so startup never depends on a collector.

---

## 8. Layer 4 — Bootstrap and composition root

### 8.1 Settings: parse once, fail fast

```python
class Settings(BaseSettings):
    port: int = Field(default=3000, ge=1, le=65535)
    node_env: Literal["development", "test", "production"] = "development"
    database_url: str | None = None
    redis_url: str | None = None
    kafka_brokers: str = ""
    jwt_secret: str | None = None
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=86_400)
    rate_limit_max: int = 120
    auth_rate_limit_max: int = 10
    outbox_poll_interval_ms: int = Field(default=1000, ge=100)
    ...

    @model_validator(mode="after")
    def _production_safety(self) -> Settings:
        if self.node_env == "production" and self.jwt_secret is None:
            raise ValueError("JWT_SECRET is required in production")
        if self.node_env == "production" and any(
            "localhost" in broker or "127.0.0.1" in broker
            for broker in self.kafka_broker_list
        ):
            raise ValueError("KAFKA_BROKERS must not point at localhost in production")
        return self
```

`load_settings()` converts a `ValidationError` into a `ConfigurationError` with a
readable list, and `server.py` exits with code 1. A short JWT secret, an invalid
log level, or a missing production secret stops the process before it serves
traffic.

### 8.2 Container: one object graph per process

```python
class Container:
    def __init__(self, settings, *, clock=None, ids=None, password_hasher=None,
                 token_service=None, cache=None, idempotency_store=None,
                 gateway=None, publisher=None, uow_factory=None,
                 redis_client=None, engine=None):
        self.metrics = Metrics()
        self.clock: Clock = clock or UtcClock()
        self.ids: IdGenerator = ids or UuidIdGenerator()
        ...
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
```

The same file selects every other adapter by configuration:

| Setting present | Adapter | Absent |
| --- | --- | --- |
| `DATABASE_URL` | `SqlAlchemyUnitOfWork` | `InMemoryUnitOfWork` (snapshot + asyncio lock) |
| `REDIS_URL` | `RedisCache`, `RedisIdempotencyStore`, `RedisRateLimiter` | in-memory equivalents |
| `KAFKA_BROKERS` | `KafkaEventPublisher` + consumer | `LoggingEventPublisher` (logs envelope metadata only) |
| — | `InMemoryPaymentGateway` | (a real PSP would replace this one adapter) |

Then it constructs every use case exactly once:

```python
self.checkout = Checkout(
    uow_factory=self.uow_factory,
    idempotency_store=self.idempotency_store,
    gateway=self.gateway,
    clock=self.clock,
    ids=self.ids,
)
```

Every collaborator is injectable, which is how tests swap the clock (`FakeClock`),
the ID generator (sequential ids), the hasher (cheap Argon2), the gateway
(decline/raise modes), and the store.

### 8.3 Lifespan: start forward, stop in reverse

```python
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await container.start()
    try:
        yield
    finally:
        await container.close()
```

`start()`: probe PostgreSQL (raise → process exits), ping Redis (warn only),
construct and start the Kafka producer and consumer **inside the running loop**,
then start the outbox worker.

`close()`: stop outbox worker → stop Kafka consumer → stop producer → close Redis
→ dispose the engine. Reverse order prevents "publish to a closed producer" and
"worker using a disposed engine".

`asgi.py` is the three-line production module:

```python
settings = load_settings()
container = build_container(settings)
app = create_http_app(container, build_lifespan(container))
```

---

## 9. Workflow A — Request lifecycle (generic)

```text
HTTP request
   │
   ▼ RateLimitMiddleware        (429 or headers)
   ▼ RequestContextMiddleware   (X-Request-ID, timing, security headers, log)
   ▼ FastAPI route              Pydantic validation (422 on failure)
   ▼ Depends(get_principal)     bearer → TokenService → Principal (401)
   ▼ Depends(_checkout)         already-built use case from container
   ▼ controller.<action>()      translate input; call use case; Result → HttpOutcome
   ▼ application use case       policy → UoW → domain → save → stage event → commit
   ▼ presenter                  domain → response model
   ▼ respond(outcome, response) set status/headers, return model
   ▼ response_model validation + serialization
HTTP response
```

Anything raised anywhere becomes one of: `ApplicationException` (mapped business
error), `RequestValidationError` (422 envelope), or an unexpected exception
(500 with a generic message, detail in logs).

---

## 10. Workflow B — Registration, login, authorization

**Register** — `RegisterCustomer`:

```python
email = data.email.strip().lower()
password = validate_password(data.password)         # 12..128, domain rule
if not password.ok:
    return err(password.error)

password_hash = await self.password_hasher.hash(password.value)   # Argon2id in a thread
now = self.clock.now_iso()
customer_id = f"cus_{self.ids.next_id()}"
customer = create_customer(id=customer_id, email=email, name=data.name, created_at=now)
role = ADMIN if customer.value.email in self.bootstrap_admin_emails else CUSTOMER
...
async with self.uow_factory() as uow:
    if await uow.customers.find_by_email(customer.value.email):
        return err(Error(type="email_taken", ...))
    await uow.customers.save(customer.value)
    await uow.accounts.save(account.value)
    await stage_event(uow.outbox, customer_registered(customer.value, now), ...)
    await uow.commit()
```

The unique constraint on `customers.email` is the real guard; the pre-check is
for a nicer error, and a race that slips past it surfaces as `ConflictError` →
`email_taken`.

**Login** — enumeration resistance is explicit:

```python
if customer is None or account is None:
    await self.password_hasher.dummy_verify()     # spend the same time
    return err(_invalid_credentials())
if not await self.password_hasher.verify(password, account.password_hash):
    return err(_invalid_credentials())
```

One message, one timing profile, regardless of whether the email exists.

**Authentication** — `JwtTokenService`:

```python
claims = jwt.decode(
    token, self._secret,
    algorithms=[ALGORITHM],              # HS256 only, pinned
    audience=self._audience, issuer=self._issuer,
    options={"require": ["exp", "iat", "sub", "iss", "aud"]},
)
```

`create_principal` then validates `sub` length and the role against the closed
set, so a forged-but-validly-signed token with a made-up role still fails.

**Authorization** — two layers: `require_admin` dependency for catalogue routes,
`can_act_for_customer` policy inside use cases for everything customer-scoped.
Cross-customer access returns `403` (documented: a privacy-first deployment
would return `404`).

---

## 11. Workflow C — One full request trace: `POST /checkout`

**Request**

```http
POST /checkout
authorization: Bearer eyJ...
idempotency-key: 6b1f0c9e-checkout-1
content-type: application/json

{"customerId": "cus_4f2a", "currency": "USD"}
```

| # | Where | What happens |
| --- | --- | --- |
| 1 | `RateLimitMiddleware` | `rl:v1:api:127.0.0.1` — under 120/min, adds `X-RateLimit-*` |
| 2 | `RequestContextMiddleware` | reuses/creates request id, starts timer |
| 3 | `routers/checkout.py` | `CheckoutRequest` validated (`extra="forbid"`), header read |
| 4 | `providers.get_principal` | `AuthenticateToken` → `Principal(customer_id, role, email)` |
| 5 | `providers._checkout` | returns the singleton `Checkout` use case |
| 6 | `controllers/checkout.py` | builds `CheckoutInput`, calls `execute` |
| 7 | `Checkout.execute` | `can_act_for_customer`; key non-empty (`idempotency_key_required`) |
| 8 | `Checkout.execute` | `claim = ids.next_id()`; `idempotency_store.begin("checkout", "cus_4f2a:6b1f...", "customer:cus_4f2a\|currency:USD", claim)` |
| 9 | Redis Lua | `miss` → writes `in_progress`, claim, fingerprint, TTL 30 s |
| 10 | `Checkout.execute` | runs `_run()` in a task; waits at most 8 s |
| 11 | `_create_pending_order` | UoW (SERIALIZABLE): load cart `FOR UPDATE`; empty → `cart_empty` |
| 12 | `_create_pending_order` | total from `cart_total(cart)`; currency must match request |
| 13 | `_create_pending_order` | for each line sorted by `product_id`: load product, compare price (`cart_price_changed`), load inventory `FOR UPDATE`, `reserve_stock`, save |
| 14 | `_create_pending_order` | `create_order` (derived total) + `create_payment(pending)`; assert reserved total == order total (`order_total_mismatch`) |
| 15 | `_create_pending_order` | save order + payment; `clear_cart` if totals match; `stage_event(order.created)`; **commit** |
| 16 | `_run` | `gateway.charge(PaymentRequest(..., reference=payment.id))` — outside any transaction |
| 17a | success | `_finalize`: re-load order/payment, `pay_order`, `succeed_payment`, `commit_reserved_stock`, save both, stage `order.paid` + `payment.succeeded`, commit |
| 17b | declined | `_compensate_decline`: `fail_payment`, `cancel_order`, `release_reserved_stock`, `restore_cart_from_order`, stage `order.cancelled` + `payment.failed`, commit |
| 17c | provider raised | log `payment_provider_outcome_unknown` CRITICAL, return `requires_confirmation=True` |
| 18 | `Checkout.execute` | `Err` → `idempotency_store.release(...)`; `Ok` → `complete(..., body)` with 24 h TTL |
| 19 | `controllers/checkout.py` | `Err` → `ApplicationException` (e.g. 402); Ok → 202 / 200 / 201 |
| 20 | `routers/common.respond` | sets status on injected `Response`, returns `CheckoutResponse` |
| 21 | FastAPI | validates against `response_model`, serialises camelCase JSON |
| 22 | middleware | metrics + `X-Request-ID` + security headers + one log line |

Wire response for the first success (`201`):

```json
{
  "order": {
    "id": "ord_9c1e...", "customerId": "cus_4f2a",
    "items": [{"productId": "prd_7", "quantity": 2,
               "unitPrice": {"amountInMinorUnits": 12999, "currency": "USD"},
               "lineTotal": {"amountInMinorUnits": 25998, "currency": "USD"}}],
    "total": {"amountInMinorUnits": 25998, "currency": "USD"},
    "status": "paid", "createdAt": "...", "updatedAt": "...",
    "paidAt": "...", "cancelledAt": null
  },
  "payment": {
    "id": "pay_3ab7...", "orderId": "ord_9c1e...",
    "amount": {"amountInMinorUnits": 25998, "currency": "USD"},
    "status": "succeeded", "providerReference": "inmem_pay_3ab7...",
    "failureReason": null, "createdAt": "...", "updatedAt": "..."
  },
  "replayed": false,
  "requiresConfirmation": false
}
```

Replay with the same key returns the **stored** body with `"replayed": true`
and status `200` — no second charge, no second order.

---

## 12. Workflow D — Checkout saga: success, decline, ambiguity

```text
                     ┌──────────────────────────────────────────┐
 request ──claim────▶│ TX1  cart/price check, reserve stock,    │
 (Redis)             │      order+pending payment, clear cart,  │
                     │      stage order.created      COMMIT     │
                     └───────────────────┬──────────────────────┘
                                         │  (no DB transaction held)
                                         ▼
                              gateway.charge(reference=payment.id)
                    ┌────────────────────┼─────────────────────┐
                 success              declined               raised/timeout
                    │                    │                     │
                    ▼                    ▼                     ▼
             TX2a finalise        TX2b compensate        202 requiresConfirmation
             pay order            payment failed         claim released as
             payment succeeded    order cancelled        completed result
             commit reservation   release stock          pending order stays
             stage order.paid     restore cart           replay returns same state
             stage payment.succeeded  stage cancellations
             COMMIT                   COMMIT
```

Why not one transaction? **PostgreSQL cannot roll back a card charge.** Holding a
transaction open across a network call also pins a pooled connection and lengthens
lock waits, so a slow PSP would stall checkouts and drain the pool. The workflow
is a saga with explicit compensations and one unavoidable ambiguous state.

Why the `202`? A timeout means "money may or may not have moved". Guessing is
worse than reporting uncertainty: the pending order and reservation are kept, a
CRITICAL log records order/payment ids, and the stored idempotent result makes a
replay return exactly the same `requiresConfirmation: true` state.

Compensation is atomic — payment, order, stock and cart move in one transaction:

```python
failed = fail_payment(current_payment, reason, now)
cancelled = cancel_order(current_order, now)
released = await release_reserved_stock(uow, current_order, now)
restored = await restore_cart_from_order(uow, customer_id=..., order=..., now=now, ids=self.ids)
...
await uow.payments.save(failed.value)
await uow.orders.save(cancelled.value)
await stage_event(uow.outbox, order_cancelled(...), ...)
await stage_event(uow.outbox, payment_failed(...), ...)
await uow.commit()
```

Three different kinds of idempotency coexist here — a common interview question:

| Kind | Mechanism | Failure it prevents |
| --- | --- | --- |
| HTTP | `customer_id + Idempotency-Key`, Redis Lua claim, fingerprint, stored body | double-click creates two orders |
| Provider | payment id used as the provider reference | retry charges the card twice |
| Consumer | `inbox_messages(event_id)` row in the same transaction as the effect | a redelivered Kafka message applies twice |

**Declines are not cached as success.** The claim is released so the customer can
fix the cart and retry; the cart is restored because the first attempt cleared it.

---

## 13. Workflow E — Outbox → Kafka → Inbox

```text
use case                        worker (1 s poll)                Kafka              consumer group
────────                        ─────────────────                ─────              ──────────────
BEGIN
  business write
  INSERT outbox_messages  ──┐
COMMIT  (both or neither)   │
                            ▼
                       list_due(now, 50)
                       publisher.publish(envelope)   ──▶  order-events
                       mark_published (new TX)             key = orderId
                                                               │
                                                               ▼
                                                        inbox INSERT event_id
                                                        if new → _handle()
                                                        COMMIT
                                                        commit offset
```

`stage_event` deliberately has no commit of its own:

```python
async def stage_event(outbox, event, *, message_id, now) -> None:
    """The caller commits business state and this record atomically."""
    await outbox.add(id=message_id, name=event.name, payload=event.payload,
                     occurred_at=event.occurred_at, next_attempt_at=now)
```

This is the **dual-write problem** solved: you cannot atomically "write the
database and publish to Kafka", so you write the intent to publish into the same
database transaction and let a worker do the publishing.

`DispatchOutbox.execute()` publishes each due record, then marks it in a *new*
transaction (publishing must not be inside the producing transaction):

```python
for record in due:
    try:
        await self.publisher.publish(self._message(record))
    except Exception:
        await self._record_failure(record)
        ...
        continue
    await self._mark_published(record)
```

Retry policy: `MAX_PUBLISH_ATTEMPTS = 5`, `next_attempt_delay_ms(attempts) =
min(1000 * 2**(attempts-1), 60_000)` → 1 s, 2 s, 4 s, 8 s, then dead-lettered.

Two shapes are kept apart on purpose:

```python
# domain: a business fact
DomainEvent(name="order.paid", occurred_at="...", payload={...})

# infrastructure: a transport envelope
class IntegrationEventMessage(BaseModel):
    id: str
    name: str
    occurred_at: str = Field(alias="occurredAt")
    payload: dict[str, Any] = Field(default_factory=dict)
```

The worker maps one to the other (`_message`), which is exactly where an
anti-corruption layer belongs.

The database side is two tables with one hot-path index
(`ix_outbox_due`, partial on `published_at IS NULL AND dead_lettered_at IS NULL`),
so the poll stays cheap no matter how much history accumulates.

---

## 14. Workflow F — Cart → order → payment → cancel

```text
POST /customers/{id}/cart/items   AddCartItem
   product lookup → create cart on first use → domain add_item
   (merge lines, 1..99, single currency) → save → commit

POST /orders                      CreateOrder
   policy → UoW → load cart → for each line sorted by product_id:
   reserve stock → order_item_from_cart_item
   → create_order (total derived) → save → clear cart if total matches
   → stage order.created → commit                 status: pending_payment

POST /orders/{id}/pay             ProcessPayment
   load order FOR UPDATE → policy → if already PAID: return existing payment
   → pay_order as a precondition guard (not persisted yet)
   → ensure a pending payment row → commit
   → gateway.charge OUTSIDE the transaction
   → success: re-load, pay_order + succeed_payment + commit_reservation + events
   → decline: compensate (fail payment, cancel order, release stock,
     restore cart, two events) and return payment_declined (402)

POST /orders/{id}/cancel          CancelOrder
   cancel_order → release_stock per item → stage order.cancelled → commit
```

`POST /orders/{id}/pay` is safe to retry after success: it returns the resolved
payment instead of charging again, and the payment id is the provider reference
so the PSP deduplicates. Checkout remains the recommended path because it also
has an explicit HTTP idempotency key.

---

## 15. Workflow G — Startup and shutdown

```text
startup                                             shutdown
───────                                             ────────
load_settings()  ── invalid? exit(1)                stop OutboxWorker (5 s grace)
  │                                                  stop Kafka consumer
build Container (adapters, use cases)                stop Kafka producer
  │                                                  close Redis client
lifespan: container.start()                          dispose AsyncEngine
  ├─ SELECT 1        ── fail? process exits
  ├─ redis ping      ── fail? warn and continue
  ├─ Kafka producer.start() + attach
  ├─ Kafka consumer.start()
  └─ OutboxWorker.start()
serve HTTP                                            process exits
```

Readiness reflects that ordering: `database` is **critical**; `redis` and `kafka`
are **non-critical** — the API can serve reads and writes while the event bus
catches up, and `/ready` reports `503` only if a critical check fails.

`/health` → `{"status":"ok"}`; `/ready` → per-check list; `/metrics` → Prometheus
exposition, excluded from OpenAPI.

---

## 16. Concurrency, locking and retries

**Isolation.** Every unit of work runs `SERIALIZABLE`. Correctness first: the
database detects dangerous interleavings rather than relying on the application
to reason about them.

**Retries.** A serialization failure is safe to retry when the transaction
contains no external side effects. That is precisely why the provider call sits
outside the transaction: retrying a transaction that already charged a card would
be catastrophic. Bounded retries (3) live in the use case, each with a fresh UoW:

```python
for _ in range(self.max_db_retries):
    try:
        async with self.uow_factory() as uow:
            ...
        break
    except (SerializationFailureError, ConflictError):
        continue
return err(Error(type="checkout_conflict", message="Checkout could not be serialised; retry"))
```

**Locking.** `SELECT ... FOR UPDATE` on inventory, order, cart and payment rows.
Every multi-line writer iterates `sorted(items, key=product_id)` — a global lock
order, which removes the classic AB/BA deadlock. Deadlocks that still occur
(`40P01`) are treated like serialization failures and retried.

**Connection pool.** `pool_size=10`, `max_overflow=20`, `pool_timeout=5`. Under
load, waiting more than 5 s for a connection is converted to a fast failure
rather than an unbounded queue. `pool_pre_ping` avoids handing out dead
connections after a failover.

**Async discipline.** All I/O is async; Argon2 hashing runs in a thread pool
because it is CPU-heavy (`ASYNC` ruff rules catch blocking calls in async paths).
The outbox worker is a cancellable `asyncio.Task` that waits on an `asyncio.Event`
with a timeout, so shutdown is prompt and never kills a batch mid-flight.

**The 8-second checkout guard.** `Checkout.execute` wraps `_run` in
`asyncio.wait(..., timeout=8.0)`. If the request budget is exceeded the client
gets `checkout_timed_out` (`409`) and is told to retry with the same key — the
claim TTL (30 s) stops the key being stuck forever.

---

## 17. Database schema and invariants

Nine tables, two migrations (`0001_initial`, `0002_messaging`).

| Table | Key columns | Constraints |
| --- | --- | --- |
| `customers` | `id` PK, `email` UNIQUE, `name`, `created_at` | — |
| `accounts` | `customer_id` PK/FK → customers (CASCADE), `password_hash`, `role` | `role IN ('customer','admin')` |
| `products` | `id` PK, `name`, `amount_in_minor_units`, `currency`, `created_at` | price > 0; index on `created_at` |
| `inventory_items` | `id` PK, `product_id` UNIQUE/FK (RESTRICT), `available`, `reserved` | both >= 0; sum <= 2147483647 |
| `carts` | `id` PK, `customer_id` UNIQUE/FK (CASCADE) | one cart per customer |
| `cart_items` | (`cart_id`, `product_id`) PK | `quantity BETWEEN 1 AND 99` |
| `orders` | `id` PK, `customer_id` FK (RESTRICT), `status`, `paid_at`, `cancelled_at` | status set closed; index on `customer_id` |
| `order_items` | (`order_id`, `product_id`) PK | quantity > 0 |
| `payments` | `id` PK, `order_id` UNIQUE/FK (RESTRICT), `status`, `provider_reference` | status set closed |
| `outbox_messages` | `id` PK, `name`, `payload` JSONB, `attempts`, `next_attempt_at` | partial index `ix_outbox_due` |
| `inbox_messages` | `event_id` PK, `event_name`, `processed_at` | PK is the dedupe |

Design notes worth internalising:

- **Constraints duplicate domain rules on purpose.** Another service, a migration
  script, or a human with `psql` cannot write data the domain would reject.
- **Money is two columns** (`amount_in_minor_units BIGINT`, `currency CHAR(3)`),
  never a float, never a formatted string.
- **`payments.order_id` is UNIQUE** → at most one payment per order, enforced by
  the database, not just by code.
- **Snapshots, not references.** `cart_items` and `order_items` store the unit
  price at the time of the action, so a later catalogue price change cannot
  retroactively alter an order.
- **Partial index for the outbox.** The worker queries only
  `published_at IS NULL AND dead_lettered_at IS NULL`, so the index holds just the
  live backlog.
- **JSONB for payloads** lets the outbox carry heterogeneous events without a
  schema change per event type; the envelope is validated on consume.

Migrations are the only way schema changes happen: no `create_all()` at startup.
Every migration has a working `downgrade()`, and Compose runs
`alembic upgrade head` in a separate `migrate` service *before* the app starts.

---

## 18. Failure matrix

| Failure | Behaviour |
| --- | --- |
| PostgreSQL unavailable at startup | `container.start()` raises, process exits; `/ready` never green |
| PostgreSQL unavailable mid-flight | transaction fails → unexpected exception → safe `500`; no partial state |
| Unique email race | `23505` → `ConflictError` → `email_taken` `409` |
| Serialization abort (`40001`) | retried up to 3× with a fresh transaction, then `*_conflict` `409` |
| Deadlock (`40P01`) | same as serialization failure |
| Lock timeout (`55P03`) | `LockTimeoutError` |
| Redis down — product read | falls back to PostgreSQL, logs a warning |
| Redis down — checkout | fails closed (`idempotency` unavailable → error, no charge) |
| Redis down — rate limit | fails open, logged |
| Redis down at startup | warning only; API starts |
| Kafka down at startup | producer/consumer start logged as failed; API serves; outbox rows accumulate; `/ready` shows kafka not ready (non-critical) |
| Kafka down at publish | `outbox_publish_failed`, backoff, dead-letter after 5 attempts |
| Duplicate Kafka message | one inbox row, `claimed=False`, effect skipped, offset committed |
| Poison Kafka message | schema validation fails → logged and offset committed |
| Provider timeout / exception | `202` + `requiresConfirmation`; pending order kept; replay returns same |
| Provider decline | `402`, full atomic compensation, claim released |
| Payment captured, DB finalisation failed | `202`, CRITICAL log with order/payment/provider reference; payment pending for an operator |
| Duplicate checkout request | one charge; stored result replayed with `replayed: true` |
| Same key, different payload | `409 idempotency_key_reused` (fingerprint mismatch) |
| Concurrent same-key requests | `409 checkout_in_progress` (in-progress claim) |
| Missing Idempotency-Key | `400 idempotency_key_required` |
| Cart empty / wrong currency / price changed | `409 cart_empty` / `cart_currency_mismatch` / `cart_price_changed` |
| Insufficient stock | `409`-class `insufficient_stock` with `details.productId` |
| Unknown field in body | `422` (`extra="forbid"`) |
| Cross-customer access | `403 forbidden` |

---

## 19. Error codes → HTTP status

Two routes: the explicit table (§6.6) and the two narrow fallbacks
(`*_not_found` → 404, `invalid_*` → 400). Everything else is `500` with
`{"error":{"type":"internal_error","message":"..."}}`.

| Status | Codes |
| --- | --- |
| 400 | `idempotency_key_required`, `invalid_*` |
| 401 | `unauthorized`, `invalid_credentials`* |
| 402 | `payment_declined` |
| 403 | `forbidden` |
| 404 | `*_not_found`, `item_not_in_cart` |
| 409 | `email_taken`, `cart_empty`, `cart_currency_mismatch`, `cart_price_changed`, `order_conflict`, `order_already_paid`, `order_cancelled`, `payment_already_resolved`, `payment_requires_reconciliation`, `checkout_in_progress`, `checkout_timed_out`, `checkout_conflict`, `idempotency_key_reused`, `conflict` |
| 422 | Pydantic validation |
| 429 | `rate_limited` (+ `Retry-After`) |
| 500 | `checkout_state_corrupt`, `payment_decline_compensation_failed`, `internal_error` |

\* `invalid_credentials` is login's `401`-class error; the controller maps it
through the same envelope (add an explicit entry if you want it pinned).

---

## 20. Testing strategy

| Level | Location | What it proves |
| --- | --- | --- |
| Domain unit | `tests/unit/domain` | Money arithmetic, currency mismatch, cart merge/cap, inventory transitions, order/payment state machines, `Result` semantics. No I/O at all. |
| Application unit | `tests/unit/application` | Registration/login (incl. timing equalisation), ownership, reservation, cancellation, payment, checkout replay, decline compensation, unknown provider outcome, outbox backoff/dead-lettering — with fake ports. |
| Infrastructure unit | `tests/unit/infrastructure` | JWT issue/verify, expired/wrong-audience/forged-role rejection. |
| HTTP e2e | `tests/e2e/test_api_flow.py` | Real routing, DI, middleware, validation, error mapping, status codes, pagination, metrics. `httpx.AsyncClient` + `ASGITransport`, in-memory adapters, cheap Argon2. |
| Integration | `tests/integration/test_postgres_checkout.py`, `test_redis_adapters.py` | Real PostgreSQL (migrations, locks, two concurrent checkouts for the last unit) and real Redis (TTL, Lua claim/complete/replay, rate limit). Testcontainers, or `TEST_DATABASE_URL` if set. |
| Architecture | `tests/architecture/test_import_boundaries.py` | Layer rules from §3, parsed with `ast`. |

The headline integration test: two checkouts race for the last unit — exactly one
succeeds, the other gets `insufficient_stock`, stock ends at `(0, 0)`, exactly one
paid order exists. That is the concurrency guarantee, tested rather than asserted
in prose.

The HTTP harness shows how to make FastAPI tests fast without mocking the
framework:

```python
def make_test_container(*, settings_overrides=None, **overrides) -> Container:
    overrides.setdefault("password_hasher", cheap_hasher())
    return build_container(test_settings(**(settings_overrides or {})), **overrides)


@asynccontextmanager
async def http_client(container):
    app = create_http_app(container)          # real app, no lifespan needed
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    await container.close()
```

Because the container takes overrides, a test can inject a `FakeClock`, a
sequential `IdGenerator`, a gateway that declines, or a gateway that raises —
without patching a single import.

Commands:

```bash
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/mypy app
.venv/bin/python -m pytest -q
```

---

## 21. Running it locally, Docker, CI

**Zero infrastructure** (in-memory store, resets on restart):

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main.asgi:app --reload --port 3000
```

Then <http://127.0.0.1:3000/docs>.

**Full stack**:

```bash
docker compose up --build -d
docker compose ps
curl -s http://127.0.0.1:3000/health
```

Compose services: `postgres` (16-alpine), `redis` (7-alpine), `kafka`
(apache/kafka 3.9.1, KRaft — no ZooKeeper), `migrate` (runs
`alembic upgrade head`, exits), `app` (waits for migrate + healthy deps,
read-only FS with `/tmp` tmpfs), `prometheus` (:9090), `grafana` (:3001,
`admin`/`admin`).

**First admin and product**:

```bash
docker compose exec app python -m app.main.grant_admin owner@example.com   # grant admin (needs DATABASE_URL)
# or set BOOTSTRAP_ADMIN_EMAILS and register:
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

**Migrations**:

```bash
export DATABASE_URL='postgresql+asyncpg://app:app@127.0.0.1:5432/ecommerce'
.venv/bin/alembic upgrade head
.venv/bin/alembic downgrade -1
```

**Environment variables** (all optional locally; `NODE_ENV=production` makes JWT
secret mandatory):

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | 3000 | HTTP port |
| `NODE_ENV` | development | `development` / `test` / `production` |
| `DATABASE_URL` | — | absent → in-memory store |
| `REDIS_URL` | — | absent → in-memory cache/idempotency/limiter |
| `KAFKA_BROKERS` | — | absent → logging publisher, no consumer |
| `KAFKA_CONSUMER_GROUP` | ecommerce-order-events | consumer group id |
| `JWT_SECRET` | dev placeholder | must be ≥ 32 chars; required in production |
| `JWT_ISSUER` / `JWT_AUDIENCE` | ecommerce-backend / ecommerce-api | pinned on verify |
| `ACCESS_TOKEN_TTL_SECONDS` | 900 | 60–86400 |
| `BOOTSTRAP_ADMIN_EMAILS` | — | comma list granted `admin` at registration |
| `RATE_LIMIT_MAX` / `_WINDOW_SECONDS` | 120 / 60 | general limiter |
| `AUTH_RATE_LIMIT_MAX` / `_WINDOW_SECONDS` | 10 / 60 | `/auth` limiter |
| `OUTBOX_POLL_INTERVAL_MS` | 1000 | worker poll |
| `LOG_JSON` / `LOG_LEVEL` | true / INFO | logging |
| `OTEL_ENABLED` / `OTEL_*` | false | optional tracing |
| `CORS_ORIGINS` | empty | allowlist; disabled when empty |

**Docker image**: multi-stage (`builder` installs into `/opt/venv`; `runtime`
copies it), `python:3.12-slim`, non-root UID 10001, healthcheck on `/health`,
migrations and `alembic.ini` shipped in the image.

**CI** (`.github/workflows`): format check → lint → mypy → compile → full pytest
against PostgreSQL and Redis service containers → Docker build → non-root
assertion → secret scan. Architecture tests run inside the pytest step, so a
layer violation fails the build.

**Load testing** (k6): `loadtest/reads.js`, `loadtest/checkout.js`. Raise
`RATE_LIMIT_MAX` for the run or the `429`s are the correct result and hide the
database behaviour.

---

## 22. Design decisions and trade-offs

| Decision | Why | Cost / trade-off |
| --- | --- | --- |
| Modular monolith, not microservices | One transaction boundary for cart/order/inventory; easy local run; boundaries already exist in code | shared deploy; extraction later needs the outbox anyway (already present) |
| `Result` for expected failures | Callers cannot forget to handle `insufficient_stock`; error codes are typed and stable | more verbose than `raise`; needs discipline to keep unexpected faults as exceptions |
| Frozen dataclasses + `replace()` | Value semantics, safe sharing, trivial testability | rebuilds the aggregate on each change (fine at this size) |
| Domain owns `now`, not `datetime.now()` | deterministic tests, no timezone surprises | every call site threads `now` through |
| Separate ORM models + mappers | domain/API cannot accidentally depend on SQLAlchemy; schema can evolve independently | explicit mapping code to maintain |
| `SERIALIZABLE` everywhere | avoids reasoning about anomalies per query | more aborts, hence bounded retries; throughput ceiling |
| Repositories with `FOR UPDATE` | stock/payment decisions must see the latest committed row | lock contention on hot products |
| Upserts (`ON CONFLICT DO UPDATE`) | idempotent writes, no read-modify-write race | last writer wins for whole-row updates |
| Transactional outbox | removes dual writes without 2PC | extra table + worker + lag to observe |
| Durable inbox | at-least-once delivery becomes exactly-once effect | one insert per message |
| Provider call outside transaction | retries stay safe; no long-held connections | requires saga + compensation + ambiguity state |
| `202 requiresConfirmation` | honest answer when money state is unknown | an operator workflow is required (gap) |
| Redis for idempotency only | fast atomic claim across replicas | Redis becomes a availability dependency for checkout (fails closed) |
| `Depends()` as wiring only | keeps FastAPI out of the business layers | one extra provider function per use case |
| camelCase wire, snake_case Python | matches client ecosystems without polluting internals | `alias=` on every field |
| Pydantic at the edge, dataclasses inside | validation where untrusted data enters | two model families to keep in sync (presenters make it explicit) |
| `extra="forbid"` | typos and mass-assignment fail loudly | clients must not send extra fields |
| Health checks split liveness/readiness | a dead Kafka should not kill the API | readiness logic must encode which deps are critical |

Where FastAPI is concerned, the recurring principle is: **use the framework's
features, don't let them decide your architecture.** `Depends` wires,
`response_model` validates, lifespan owns resources, middleware handles transport
concerns — and none of them appear below `infrastructure/`.

---

## 23. Known gaps

Deliberate, documented in blueprint §60.5 — do not mistake them for features:

- Terraform is a reviewed baseline; not applied.
- No automated Kafka Testcontainers test (Compose smoke test only).
- No admin reconciliation endpoint for ambiguous captures — operator workflow.
- No refresh tokens, revocation, MFA or password reset.
- `/pay` concurrency relies on provider-side dedupe via the payment reference.
- Rate limiting is per-IP and per-replica without Redis.
- The payment gateway is local and deterministic; a real PSP adapter must add
  provider idempotency and webhook signature verification.
- The Kafka consumer's downstream effect is a logged seam (no fulfilment/email/
  analytics).
- `OUTBOX_MAX_PENDING` is declared in `backoff.py` but not enforced anywhere.

---

## 24. Interview questions and model answers

**"Why is `Depends()` not dependency inversion?"**
Because it resolves objects; it does not control which layer may import which.
Inversion is the `Protocol` the application owns plus the container that injects
an implementation. `Depends()` is a convenience at the edge — and the domain has
never heard of it.

**"Why not charge the card inside the transaction?"**
No database can roll back a network call to a PSP. Holding a transaction across
an external call also pins a connection and lengthens locks, so one slow provider
would exhaust the pool. The charge happens after commit; failures are compensated
or surfaced as `202`.

**"What exactly makes a transaction retryable?"**
Only that it had no external side effect and its invariants are re-evaluated on
the fresh attempt. `SERIALIZABLE` aborts (`40001`) and deadlocks (`40P01`) are
safe because PostgreSQL rolled everything back; a charge at the provider is not.

**"How do you avoid overselling the last unit?"**
`SELECT ... FOR UPDATE` on the inventory row inside a `SERIALIZABLE` transaction,
the decision made by the domain (`reserve_stock`), plus a `CHECK (available >= 0)`
constraint as a backstop. Two concurrent checkouts: one commits, the other sees
`insufficient_stock` — proven by the integration test.

**"Explain idempotency at three levels here."**
HTTP (`Idempotency-Key` + Redis Lua claim + stored response), provider (payment id
as reference), consumer (durable inbox row). Each prevents a different duplicate:
double-click, double charge, replay of a Kafka message.

**"Why store the response body in Redis instead of just a flag?"**
A retry must return the *same* order and payment, including ids and amounts. A
flag would force a re-derivation, which could observe a different state and
answer differently — which is exactly what idempotency forbids.

**"What happens if Kafka is down for an hour?"**
Nothing user-visible: API requests commit business state plus outbox rows. The
worker retries with backoff, `/ready` reports kafka non-critical, and the backlog
is observable as `outbox_pending_events`. When Kafka returns, the backlog drains;
dead-lettered rows after 5 attempts need attention.

**"Why is the total computed in the domain and not from the request?"**
A client-supplied total is an authorization bug waiting to happen. `create_order`
derives it from line items with `add_money`, and checkout additionally asserts the
reserved-line total equals the order total.

**"How would you extract a service?"**
Identify a bounded context (e.g. Inventory), keep its HTTP contract, and replace
in-process calls with async commands over the outbox you already have plus a
consumer that owns that context's data. The outbox/inbox means the extraction is
a transport change, not a redesign.

**"What would you change first for higher throughput?"**
Measure. Then likely: relax `SERIALIZABLE` to `READ COMMITTED` for read-heavy
paths, shard lock hot spots (reservation table per product), batch the outbox
poll, and add a read replica for catalogue reads — each with a load test before
and after.

---

## 25. Glossary

| Term | Meaning here |
| --- | --- |
| Aggregate | Consistency boundary: Order owns its items; Inventory owns its counts |
| Port | `Protocol` in `application/ports` describing a capability |
| Adapter | Infrastructure class implementing a port |
| Use case | Frozen dataclass with `execute()` orchestrating one operation |
| UoW | Unit of work: transaction + repository registry |
| Outbox | Table of pending integration events written in the business transaction |
| Inbox | Table of processed event ids for consumer dedupe |
| Saga | Multi-step workflow with explicit compensations (checkout) |
| Compensation | Inverse action for a completed step (release stock, restore cart) |
| Dual write | Writing two systems non-atomically — what the outbox removes |
| Claim | Short-lived Redis record proving one request owns an idempotency key |
| Fingerprint | Hash of the request inputs stored with the claim, to detect key reuse |
| Poison message | A message that can never be processed (schema-invalid) |
| Dead letter | Outbox row retired after max attempts, kept for inspection |
| Readiness vs liveness | Can I serve dependencies / is the process alive at all |

---

## 26. Recipe: add a new endpoint

Example: `POST /products/{id}/restock`.

1. **Domain** — if you need a new rule, add a pure function in
   `app/domain/<context>/`, returning `Result`, taking `now` as an argument
   (`restock` already exists in `inventory_item.py`).
2. **Port** — only if a new capability is needed. Probably not: the UoW already
   exposes `inventory`.
3. **Use case** — `app/application/product/restock_product.py`: frozen dataclass,
   injected `uow_factory` / `clock` / `ids`, policy check, `async with` UoW, load,
   domain call, `save`, `stage_event` if other systems care, `commit`, return
   `Result`. Retry `SerializationFailureError` / `ConflictError` if it mutates
   contended rows.
4. **Wiring** — construct it once in `Container.__init__`, expose it on
   `HttpContainer`, add `_restock_product` + `RestockProductDep` in
   `dependencies/providers.py`.
5. **Schema** — `RestockRequest(StrictRequest)` with camelCase aliases and bounds;
   a response model if the shape is new.
6. **Presenter** — map domain → response model.
7. **Controller + router** — controller returns `HttpOutcome(status, body)`;
   router declares `response_model`, `status_code`, `responses=ERROR_RESPONSES`
   and one line of delegation.
8. **Errors** — add any new code to `ERROR_STATUSES`; the OpenAPI error set
   updates itself.
9. **Tests** — a domain test if a rule changed, an application test with fakes, an
   e2e assertion for the status/body. No architecture test needed unless you
   touched imports.

---

## 27. Gotchas worth knowing

Real behaviours in this codebase that surprise readers:

1. **`ProcessPayment` calls `pay_order` before charging without saving it.**
   The call is a *precondition guard*: it rejects cancelled/already-paid orders
   early. `_finalize` re-loads the order and performs the real transition after
   the charge. Don't "fix" it by saving the transition early — the order must stay
   pending while the provider outcome is unknown.
2. **The cart is only cleared when `cart_total(cart) == order.total`.**
   This guards against clearing a cart that changed concurrently mid-checkout.
3. **`Checkout.execute` releases the claim on `Err`.** That is why a declined
   checkout can be retried with the same key, while a successful one replays.
4. **Ambiguous outcomes are stored as completed results.** A replay of a `202` is
   another `202`; it never issues a second charge with the same reference.
5. **`respond()` mutates the injected `Response`.** Returning
   `JSONResponse(...)` instead would bypass `response_model` validation — the
   blueprint calls that a defect, and it is.
6. **Passwords are not stripped by Pydantic.** `StrictRequest` only sets
   `extra="forbid"`; trimming happens on identifiers inside use cases.
7. **`DispatchOutbox` opens a new UoW per publish/acknowledge.** The publish is
   not inside the transaction that created the event — that is the whole point.
8. **The in-memory UoW is a real transaction**: it takes an `asyncio.Lock` and
   snapshots the store, so a rollback genuinely undoes writes. Tests therefore
   catch rollback bugs the way PostgreSQL would.
9. **The Kafka consumer commits poison messages.** Skipping is intentional to
   avoid an infinite hot loop; a production deployment should route them to a DLQ.
10. **`/metrics` is excluded from OpenAPI and returns a Starlette `Response`.**
    It is the one route that legitimately does not use `response_model`.
11. **Readiness treats Redis and Kafka as non-critical.** Killing Kafka will not
    make the load balancer drop the task — on purpose.
12. **`LoggingEventPublisher` logs metadata only.** Payloads can contain customer
    ids; the JSON logger redacts known sensitive keys but the event path never
    logs bodies at all.

---

### One-page summary

```text
domain        pure rules: Money, Inventory, Cart, Order, Payment, Account
              -> Result[T, Error]; no I/O, no clock, no uuid
application   ports (Protocols) + use cases + policies
              UoW = transaction + repositories; Clock/Ids injected
infrastructure
              HTTP: router -> controller -> presenter, Pydantic at the edge,
                    Depends() = wiring, one error table
              DB: SERIALIZABLE UoW, FOR UPDATE, upserts, mappers
              Redis: cache / idempotency (Lua) / rate limit
              Kafka: outbox producer, manual-commit inbox consumer
main          settings -> container -> lifespan -> ASGI app
workflows     checkout = TX1 reserve -> charge outside TX -> TX2 finalise
                        or compensate, with 202 for ambiguity
              events   = business write + outbox row commit together
guarantees    no oversell (locks + constraints + test)
              one charge per key (Lua claim + stored body)
              exactly-once effect (inbox row in the same transaction)
verify        ruff format --check . && ruff check . && mypy app && pytest -q
```
