from __future__ import annotations

import asyncio

import structlog
from sqlalchemy import func, select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models import (
    Event,
    EventStatus,
    Payment,
    PaymentStatus,
    Reservation,
    ReservationStatus,
)
from app.schemas.admin import AdminStats
from app.services.expiry import sweep_expired_reservations
from app.services.idempotency import cleanup_expired_idempotency_keys

logger = structlog.get_logger(__name__)


async def run_expiry_job_once() -> tuple[int, int]:
    async with AsyncSessionLocal() as db:
        expired = await sweep_expired_reservations(
            db,
            settings.EXPIRY_BATCH_SIZE,
        )
        cleaned = await cleanup_expired_idempotency_keys(db)
        return expired, cleaned


async def expiry_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            expired, cleaned = await run_expiry_job_once()
            if expired or cleaned:
                logger.info(
                    "expiry_sweep_completed",
                    expired_reservations=expired,
                    cleaned_idempotency_keys=cleaned,
                )
        except Exception:
            logger.exception("expiry_sweep_failed")

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=settings.EXPIRY_JOB_INTERVAL_SECONDS,
            )
        except TimeoutError:
            continue


async def get_admin_stats(db) -> AdminStats:
    total_events = await db.scalar(select(func.count()).select_from(Event)) or 0
    published_events = (
        await db.scalar(
            select(func.count())
            .select_from(Event)
            .where(Event.status == EventStatus.PUBLISHED)
        )
        or 0
    )
    total_reservations = (
        await db.scalar(select(func.count()).select_from(Reservation)) or 0
    )
    held_reservations = (
        await db.scalar(
            select(func.count())
            .select_from(Reservation)
            .where(Reservation.status == ReservationStatus.HELD)
        )
        or 0
    )
    confirmed_reservations = (
        await db.scalar(
            select(func.count())
            .select_from(Reservation)
            .where(Reservation.status == ReservationStatus.CONFIRMED)
        )
        or 0
    )
    expired_reservations = (
        await db.scalar(
            select(func.count())
            .select_from(Reservation)
            .where(Reservation.status == ReservationStatus.EXPIRED)
        )
        or 0
    )
    total_payments = (
        await db.scalar(select(func.count()).select_from(Payment)) or 0
    )
    succeeded_payments = (
        await db.scalar(
            select(func.count())
            .select_from(Payment)
            .where(Payment.status == PaymentStatus.SUCCEEDED)
        )
        or 0
    )
    revenue_cents = (
        await db.scalar(
            select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(
                Payment.status == PaymentStatus.SUCCEEDED
            )
        )
        or 0
    )

    return AdminStats(
        total_events=total_events,
        published_events=published_events,
        total_reservations=total_reservations,
        held_reservations=held_reservations,
        confirmed_reservations=confirmed_reservations,
        expired_reservations=expired_reservations,
        total_payments=total_payments,
        succeeded_payments=succeeded_payments,
        revenue_cents=int(revenue_cents),
    )
