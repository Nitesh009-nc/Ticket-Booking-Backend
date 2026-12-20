# EventFlow

**EventFlow** is a backend-only event ticketing API built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0 (async)**, and **Redis**.

It is designed around the hard parts of ticketing: preventing oversells under concurrent load, making retries safe with idempotency keys, holding inventory for a limited time while a customer pays, and automatically releasing inventory when a hold expires.

---

## Table of Contents

- [Highlights](#highlights)
- [Architecture](#architecture)
- [Domain model](#domain-model)
- [Booking lifecycle](#booking-lifecycle)
- [Concurrency and consistency](#concurrency-and-consistency)
- [Idempotency](#idempotency)
- [Reservation expiry](#reservation-expiry)
- [Authentication and RBAC](#authentication-and-rbac)
- [API overview](#api-overview)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Database schema](#database-schema)
- [Testing](#testing)
- [Load testing](#load-testing)
- [Error format](#error-format)
- [Project layout](#project-layout)
- [Design notes](#design-notes)

---

## Highlights

- **Concurrency-safe inventory** using a conditional atomic `UPDATE ... WHERE available_quantity >= qty` (with an optional `SELECT ... FOR UPDATE` mode).
- **Idempotent** reservation and payment endpoints via the `Idempotency-Key` header.
- **Time-boxed holds** with automatic expiry and inventory restoration.
- **JWT authentication** with Argon2 password hashing and role-based access control.
- **Redis-backed** event caching and per-user reservation rate limiting.
- **Async SQLAlchemy 2.0** models, schema created automatically on startup, and a full test suite including concurrency tests.
- **Docker Compose** stack that creates the schema on startup, plus GitHub Actions CI and a Locust load profile.

---

## Architecture

```text
Client
  │  HTTPS + JWT
  ▼
FastAPI application
  ├── API routers (auth, events, tiers, reservations, payments, admin, health)
  ├── Service layer (business rules, transactions, idempotency)
  ├── SQLAlchemy 2.0 async ORM ──────────────► PostgreSQL 16
  ├── Redis (event cache, rate limits, health) ► Redis 7
  └── In-process expiry worker (asyncio task)
```

The service layer owns transactions. Routers stay thin: they validate input, resolve the current user, and delegate to services. Errors are raised as typed application exceptions and rendered as a consistent JSON envelope.

---

## Domain model

| Entity | Purpose |
|---|---|
| `User` | Account with `user` / `admin` role, Argon2 password hash |
| `Event` | Event metadata and lifecycle status (`draft`, `published`, `cancelled`, `completed`) |
| `TicketTier` | Price and inventory (`total_quantity`, `available_quantity`) |
| `Reservation` | A hold or confirmed purchase of N tickets from one tier |
| `Payment` | A simulated payment attempt tied to a reservation |
| `IdempotencyKey` | Stored request fingerprint and replayable response |

`Reservation` transition rules:

```text
held ──pay──► confirmed
held ──cancel──► cancelled   (inventory returned)
held ──expire──► expired     (inventory returned)
```

Inventory is decremented **when the hold is created**, not when payment succeeds. Confirming a reservation therefore never touches inventory; only cancellation or expiry returns tickets to the pool.

---

## Booking lifecycle

1. Customer registers and logs in, receiving a JWT.
2. Customer browses published events and their ticket tiers.
3. Customer creates a reservation with an `Idempotency-Key`.
   - A conditional update reserves inventory atomically.
   - The reservation is stored as `held` with `expires_at = now + RESERVATION_HOLD_MINUTES`.
4. Customer pays with a new `Idempotency-Key`.
   - A successful payment moves the reservation `held → confirmed`.
   - If the hold has already expired, payment is rejected with `409 reservation_expired`.
5. If the customer never pays, the expiry worker marks the hold `expired` and returns the tickets.

---

## Concurrency and consistency

The default mode uses a single conditional update:

```sql
UPDATE ticket_tiers
SET available_quantity = available_quantity - :qty
WHERE id = :tier_id AND available_quantity >= :qty
RETURNING available_quantity;
```

If no row is returned, the request fails with `409 insufficient_inventory`. PostgreSQL serializes the writes at row level, so two concurrent requests cannot both take the last ticket. This avoids the read-modify-write race of loading the tier and decrementing in Python.

For comparison and testing, `RESERVATION_USE_ROW_LOCK=true` switches to an explicit `SELECT ... FOR UPDATE` path. Both paths are covered by the same concurrency tests.

Additional guarantees:

- Reservation rows and inventory changes commit in **one transaction**.
- `available_quantity` is guarded by a `CHECK (available_quantity >= 0)` constraint.
- Inventory restoration on cancel/expiry is idempotent because it only applies to reservations still in `held` status.

---

## Idempotency

Reservation and payment creation require an `Idempotency-Key` header (8–255 characters).

Behavior:

- The key is scoped to **user + endpoint**.
- The key row is inserted and flushed inside the same transaction as the operation, so the unique constraint serializes concurrent duplicates.
- The request body is hashed. If the same key is reused with a different body, the API returns `409 idempotency_key_reused`.
- A completed request replays the original status code and response body, with `Idempotency-Replayed: true`.
- A duplicate that arrives while the first request is still in flight returns `409 idempotency_in_progress` and is safe to retry.
- Keys are cleaned up after `IDEMPOTENCY_TTL_HOURS` by the expiry worker.

---

## Reservation expiry

A lightweight background task runs inside the FastAPI lifespan (no external worker required for local or single-instance deployments). Every `EXPIRY_JOB_INTERVAL_SECONDS` it:

1. Selects a batch of expired `held` reservations with `FOR UPDATE SKIP LOCKED`.
2. Marks them `expired`.
3. Returns their quantity to `ticket_tiers.available_quantity`.

`SKIP LOCKED` makes concurrent sweeps safe: two instances can run the worker at the same time without double-restoring inventory. The same job is also exposed to admins via `POST /api/v1/admin/expiry/run` for manual draining.

For multi-instance production deployments the worker can be moved to a dedicated process without changing the sweep logic.

---

## Authentication and RBAC

- Passwords hashed with **Argon2** (`argon2-cffi`).
- Stateless **JWT** access tokens signed with `JWT_SECRET` (HS256 by default).
- `Authorization: Bearer <token>` header on protected routes.
- Two roles:
  - `user`: browse events, manage own reservations and payments.
  - `admin`: manage events and tiers, inspect all reservations/payments, view stats, trigger expiry.
- Reservation creation is rate limited per user via Redis (`RATE_LIMIT_RESERVE_PER_MINUTE`).

---

## API overview

Base path: `/api/v1`

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | Public | DB + Redis health check |
| `POST` | `/auth/register` | Public | Create an account |
| `POST` | `/auth/login` | Public | Obtain a JWT |
| `GET` | `/auth/me` | User | Current user profile |
| `GET` | `/events` | Public | List published events |
| `GET` | `/events/{event_id}` | Public | Event details with tiers |
| `GET` | `/events/{event_id}/tiers` | Public | Tiers for a published event |
| `POST` | `/reservations` | User | Create a hold (`Idempotency-Key`) |
| `GET` | `/reservations` | User | List own reservations |
| `GET` | `/reservations/{id}` | User | Reservation details |
| `POST` | `/reservations/{id}/cancel` | User | Cancel a held reservation |
| `POST` | `/payments` | User | Pay for a reservation (`Idempotency-Key`) |
| `GET` | `/payments` | User | List own payments |
| `GET` | `/payments/{id}` | User | Payment details |
| `GET` | `/admin/events` | Admin | List all events (including drafts) |
| `POST` | `/admin/events` | Admin | Create an event |
| `PATCH` | `/admin/events/{id}` | Admin | Update or publish an event |
| `GET` | `/admin/events/{id}/tiers` | Admin | Tiers including unpublished events |
| `POST` | `/admin/events/{id}/tiers` | Admin | Create a tier |
| `PATCH` | `/admin/tiers/{id}` | Admin | Update price/inventory |
| `GET` | `/admin/reservations` | Admin | List all reservations |
| `GET` | `/admin/payments` | Admin | List all payments |
| `GET` | `/admin/stats` | Admin | Aggregate booking/revenue stats |
| `POST` | `/admin/expiry/run` | Admin | Run the expiry sweep immediately |

Interactive docs are available at `/docs` and the OpenAPI schema at `/openapi.json`.

---

## Getting started

### Docker Compose (recommended)

```bash
cp .env.example .env
# set a real JWT_SECRET; the default DB credentials match docker-compose
docker compose up --build -d
```

The API creates any missing tables automatically on startup. Check readiness:

```bash
curl http://localhost:8000/api/v1/health
# {"status":"healthy","checks":{"database":"healthy","redis":"healthy"}}
```

Seed an admin and a demo event:

```bash
docker compose exec api python -m scripts.seed
```

Default development credentials (change them anywhere real):

```text
admin@eventflow.local / AdminPass123!
```

The API is then at `http://localhost:8000` and Swagger UI at `http://localhost:8000/docs`.

### Local development

Requires Python 3.12+, PostgreSQL, and Redis.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env             # point DATABASE_URL/REDIS_URL at your services
uvicorn app.main:app --reload    # tables are created on startup
```

For a quick end-to-end flow:

```bash
# 1. Log in as the seeded admin
# 2. POST /api/v1/admin/events with status "published"
# 3. POST /api/v1/admin/events/{event_id}/tiers
# 4. Register/login a customer
# 5. POST /api/v1/reservations with an Idempotency-Key
# 6. POST /api/v1/payments with a new Idempotency-Key
```

---

## Configuration

All settings are environment variables (see `.env.example`).

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `EventFlow API` | Application title |
| `APP_ENV` | `development` | Environment name |
| `DEBUG` | `false` | FastAPI debug mode |
| `DATABASE_URL` | required | `postgresql+asyncpg://...` |
| `REDIS_URL` | required | `redis://...` |
| `JWT_SECRET` | required, min 32 chars | Token signing secret |
| `JWT_ALGORITHM` | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Token lifetime |
| `RESERVATION_HOLD_MINUTES` | `10` | Hold duration before expiry |
| `MAX_TICKETS_PER_RESERVATION` | `10` | Per-request quantity cap |
| `RATE_LIMIT_RESERVE_PER_MINUTE` | `5` | Reservation rate limit per user |
| `EXPIRY_JOB_INTERVAL_SECONDS` | `30` | Sweeper interval |
| `EXPIRY_BATCH_SIZE` | `100` | Rows per sweep batch |
| `CACHE_TTL_SECONDS` | `60` | Event list cache TTL |
| `IDEMPOTENCY_TTL_HOURS` | `24` | Idempotency key retention |
| `DB_POOL_SIZE` | `10` | SQLAlchemy pool size |
| `DB_MAX_OVERFLOW` | `20` | SQLAlchemy max overflow |
| `RESERVATION_USE_ROW_LOCK` | `false` | Use `SELECT ... FOR UPDATE` mode |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed origins |

---

## Database schema

The application creates any missing tables at startup from the SQLAlchemy models
(`Base.metadata.create_all`), so there is no migration command to run. A plain SQL
reference of the same schema lives in [`docs/schema.sql`](docs/schema.sql).

`create_all` only creates missing tables; it does not alter existing ones. During
development, reset the database after changing a model:

```bash
docker compose down -v    # drop the data volume
docker compose up -d      # recreate the schema on startup
```

For production you would reintroduce versioned migrations (for example Alembic) so
schema changes can be applied to an existing database without dropping data.

---

## Testing

```bash
pytest -q                  # full suite
pytest tests/unit -q       # fast unit tests
pytest tests/integration -q
pytest tests/concurrency -q
ruff check .

# full suite inside the API container (see Windows note below)
docker compose up -d db redis
docker compose run --rm --no-deps api \
  sh -c "pip install -q -r requirements-dev.txt && pytest -q"
```

Coverage areas:

- **Unit** — config, security helpers, schema validation, time utilities.
- **Integration** — auth, event/tier administration, reservation and payment flows, RBAC, error responses.
- **Concurrency** — no oversell under parallel requests (both inventory strategies), duplicate idempotency keys collapsing into one reservation, and expiry returning inventory exactly once.

Tests use a separate database derived from `DATABASE_URL` and Redis DB `15`, and they create/drop the schema per run.

> **Windows note:** the `asyncpg` and SQLAlchemy C extensions may be blocked by Application Control policies on some hosts. Running the test suite inside the Docker image avoids that entirely:
>
> ```bash
> docker compose up -d db redis
> docker compose run --rm --no-deps api \
>   sh -c "pip install -q -r requirements-dev.txt && pytest -q"
> ```

---

## Load testing

A Locust profile simulates browsing plus reserve-and-pay traffic:

```bash
locust -f locust/locustfile.py --host http://localhost:8000
```

Open `http://localhost:8089` to configure users and spawn rate. Seed an event first so users have inventory to book.

---

## Error format

All handled errors share one envelope:

```json
{
  "error": {
    "code": "insufficient_inventory",
    "message": "Not enough tickets are available",
    "details": {"requested": 2}
  },
  "request_id": "9f0c..."
}
```

Notable codes: `insufficient_inventory` (409), `reservation_expired` (409), `idempotency_key_reused` (409), `idempotency_in_progress` (409), `rate_limited` (429), `unauthorized` (401), `forbidden` (403), `validation_error` (422).

Every response includes an `X-Request-ID` header (client-supplied values are preserved), which is also bound to structured logs.

---

## Project layout

```text
app/
├── main.py                  # App factory, lifespan, middleware, routers
├── api/v1/                  # HTTP routers
├── core/                    # Config, security, deps, errors, logging, time
├── db/                      # Declarative base and async session/engine
├── models/                  # SQLAlchemy models and enums
├── schemas/                 # Pydantic request/response models
├── services/                # Business logic and transactions
└── workers/                 # Reservation expiry loop and admin stats
docs/                        # Plain SQL schema reference
locust/                      # Load-test profile
scripts/                     # Seed and utility scripts
tests/
├── unit/
├── integration/
└── concurrency/
```

---

## Design notes

- **Why hold inventory at reservation time?** It prevents the classic race where many customers pass a "tickets available" check, pay, and only then discover the event is sold out.
- **Why a portable enum representation?** Enums are stored as non-native strings with check constraints, keeping the schema predictable and avoiding PostgreSQL type churn.
- **Why in-process expiry?** It keeps local development and single-instance deployments simple. The sweep uses `SKIP LOCKED`, so it remains safe when scaled horizontally, and the loop can be moved to a dedicated worker without code changes.
- **Why idempotency keys in the database?** The unique constraint provides the serialization point; Redis alone cannot guarantee exactly-once side effects across a transaction boundary.
- **Cache staleness:** event listings are cached for `CACHE_TTL_SECONDS`. The `available_quantity` shown there can lag live inventory by at most that TTL, but reservation creation always checks and updates the database atomically, so a stale listing can never cause an oversell.
- **Payment simulation:** the payment provider is mocked intentionally. A real integration would call the gateway before committing the `held → confirmed` transition and would use webhook reconciliation for asynchronous settlement.
