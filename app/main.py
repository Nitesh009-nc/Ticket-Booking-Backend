from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

import redis.asyncio as redis
import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401  (register tables on Base.metadata)
from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.events import router as events_router
from app.api.v1.health import router as health_router
from app.api.v1.payments import router as payments_router
from app.api.v1.reservations import router as reservations_router
from app.api.v1.tiers import router as tiers_router
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.db.base import Base
from app.db.session import engine
from app.workers.expiry import expiry_loop

configure_logging()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application resources during startup and shutdown."""

    # Create any missing tables from the SQLAlchemy models. Existing tables are
    # left untouched; see docs/schema.sql for the schema reference.
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    app.state.redis = redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
    )

    stop_event = asyncio.Event()
    expiry_task = asyncio.create_task(
        expiry_loop(stop_event),
        name="reservation-expiry-worker",
    )
    app.state.expiry_stop_event = stop_event
    app.state.expiry_task = expiry_task

    logger.info("application_started")

    try:
        yield
    finally:
        stop_event.set()
        await expiry_task
        await app.state.redis.aclose()
        await engine.dispose()
        logger.info("application_stopped")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""

    application = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        debug=settings.DEBUG,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID", "Idempotency-Replayed"],
    )

    @application.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next,
    ):
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id

        structlog.contextvars.bind_contextvars(request_id=request_id)

        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            structlog.contextvars.clear_contextvars()

    register_error_handlers(application)

    application.include_router(health_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(events_router, prefix="/api/v1")
    application.include_router(tiers_router, prefix="/api/v1")
    application.include_router(reservations_router, prefix="/api/v1")
    application.include_router(payments_router, prefix="/api/v1")
    application.include_router(admin_router, prefix="/api/v1")

    @application.get("/", tags=["Health"])
    async def root():
        return {
            "name": settings.APP_NAME,
            "version": "1.0.0",
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    return application


app = create_app()
