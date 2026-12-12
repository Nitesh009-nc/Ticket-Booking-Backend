from __future__ import annotations

import asyncio
import os
from urllib.parse import urlsplit, urlunsplit


def _replace_database(url: str, database: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(
        (parts.scheme, parts.netloc, f"/{database}", parts.query, parts.fragment)
    )


BASE_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://app:app@db:5432/tickets",
)
TEST_DATABASE_NAME = os.environ.get("TEST_DATABASE_NAME", "tickets_test")
TEST_DATABASE_URL = _replace_database(BASE_DATABASE_URL, TEST_DATABASE_NAME)
ADMIN_DATABASE_URL = _replace_database(BASE_DATABASE_URL, "postgres")

BASE_REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
TEST_REDIS_URL = _replace_database(BASE_REDIS_URL, "15")

# Environment must be configured before the application modules import settings.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["REDIS_URL"] = TEST_REDIS_URL
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = os.environ.get("JWT_SECRET", "test-secret-" + "x" * 40)
os.environ["RATE_LIMIT_RESERVE_PER_MINUTE"] = "1000"
os.environ["EXPIRY_JOB_INTERVAL_SECONDS"] = "3600"
os.environ["DEBUG"] = "false"

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
import redis.asyncio as redis  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

import app.models  # noqa: E402,F401  (register metadata)
from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


async def _prepare_database() -> None:
    admin_engine = create_async_engine(
        ADMIN_DATABASE_URL,
        isolation_level="AUTOCOMMIT",
        poolclass=NullPool,
    )
    async with admin_engine.connect() as connection:
        exists = await connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": TEST_DATABASE_NAME},
        )
        if not exists:
            await connection.execute(
                text(f'CREATE DATABASE "{TEST_DATABASE_NAME}"')
            )
    await admin_engine.dispose()

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def prepare_database():
    asyncio.run(_prepare_database())


@pytest_asyncio.fixture(autouse=True)
async def clean_state():
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE TABLE "
                "idempotency_keys, payments, reservations, "
                "ticket_tiers, events, users "
                "RESTART IDENTITY CASCADE"
            )
        )

    redis_client = redis.from_url(TEST_REDIS_URL, decode_responses=True)
    await redis_client.flushdb()
    await redis_client.aclose()

    yield


@pytest_asyncio.fixture
async def client():
    redis_client = redis.from_url(TEST_REDIS_URL, decode_responses=True)
    app.state.redis = redis_client

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as test_client:
        yield test_client

    await redis_client.aclose()
