# Ticket Booking Backend

A scalable, backend-only ticket booking system built with **FastAPI**, **PostgreSQL**, **SQLAlchemy**, and **Redis**. The project is designed to provide reliable event management, ticket reservations, payment workflows, and concurrency-safe booking operations.

The goal is to build a production-oriented backend with a clean architecture, secure APIs, database consistency, and reliable handling of simultaneous booking requests.

---

## Project Overview

The Ticket Booking Backend provides REST APIs for managing users, events, ticket categories, reservations, and payments.

The system is being designed with particular attention to:

- Secure user authentication and authorization.
- Event and ticket category management.
- Reservation and booking workflows.
- Prevention of duplicate bookings.
- Concurrency-safe ticket allocation.
- Idempotent API operations.
- Temporary seat or ticket holds with expiration.
- Background processing for time-sensitive tasks.
- Automated testing and performance testing.

**Project type:** Backend application (REST API)
**Development status:** In Progress

---

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python 3.12 |
| Backend Framework | FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| Caching and Temporary Storage | Redis |
| Background Tasks | ARQ (planned) |
| API Documentation | Swagger UI / OpenAPI |
| Testing | Pytest |
| Code Quality | Ruff |
| Performance Testing | Locust |
| Containerization | Docker |
| Container Orchestration | Docker Compose |
| Version Control | Git and GitHub |

---

## Project Architecture

The application follows a modular structure that separates API routes, business logic, database models, schemas, and core configuration.

```text
ticket-booking/
│
├── app/
│   ├── main.py
│   │
│   ├── api/
│   │   └── v1/
│   │       ├── auth.py
│   │       ├── events.py
│   │       ├── tiers.py
│   │       ├── reservations.py
│   │       ├── payments.py
│   │       ├── admin.py
│   │       └── health.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── deps.py
│   │   ├── errors.py
│   │   └── logging.py
│   │
│   ├── db/
│   │   ├── base.py
│   │   └── session.py
│   │
│   ├── models/
│   ├── schemas/
│   ├── services/
│   └── workers/
│
├── alembic/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── concurrency/
│
├── locust/
├── scripts/
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── docker-compose.yml
├── Dockerfile
├── Makefile
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── .gitignore
└── README.md
```

### Main Components

| Directory / File | Responsibility |
|---|---|
| `app/api/v1/` | REST API endpoints |
| `app/core/` | Configuration, security, dependencies, error handling and logging |
| `app/db/` | Database connection and session management |
| `app/models/` | SQLAlchemy database models |
| `app/schemas/` | Request and response validation schemas |
| `app/services/` | Business logic and application operations |
| `app/workers/` | Background job processing |
| `alembic/` | Database migration management |
| `tests/` | Unit, integration and concurrency tests |
| `locust/` | Load and performance testing |
| `scripts/` | Utility and maintenance scripts |
| `.github/workflows/` | GitHub Actions automation |

---

## Core Functional Modules

The application is organized around the following modules.

### 1. Authentication and Authorization

- User registration and login.
- Secure password handling.
- Token-based authentication.
- Role-based access control for administrative operations.

### 2. Event Management

- Create and manage events.
- Retrieve event details.
- Support event availability and status management.

### 3. Ticket Tier Management

- Define ticket categories or tiers.
- Configure ticket prices and availability.
- Track available ticket inventory.

### 4. Reservation Management

- Create ticket reservations.
- Manage reservation status.
- Prevent duplicate reservation requests.
- Handle temporary ticket holds and expiration.

### 5. Payment Management

- Integrate payment workflows.
- Track payment status.
- Associate payments with reservations.
- Handle payment failures and retries safely.

### 6. Administration

- Manage events and ticket categories.
- Monitor reservations and payments.
- Provide administrative