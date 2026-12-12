from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import (
    ConflictError,
    InsufficientInventoryError,
    NotFoundError,
    ReservationExpiredError,
)
from app.core.time import utcnow
from app.models import (
    EventStatus,
    Reservation,
    ReservationStatus,
    TicketTier,
    User,
    UserRole,
)
from app.schemas.reservation import ReservationCreate, ReservationRead
from app.services.idempotency import (
    IdempotentResult,
    begin_idempotent_request,
    finish_idempotent_request,
)

RESERVATION_ENDPOINT = "POST /reservations"


def reservation_to_read(
    reservation: Reservation,
    tier: TicketTier | None = None,
) -> ReservationRead:
    resolved_tier = tier or reservation.tier
    return ReservationRead(
        id=reservation.id,
        user_id=reservation.user_id,
        tier_id=reservation.tier_id,
        event_id=resolved_tier.event_id,
        tier_name=resolved_tier.name,
        quantity=reservation.quantity,
        unit_price_cents=resolved_tier.price_cents,
        total_price_cents=resolved_tier.price_cents * reservation.quantity,
        status=reservation.status,
        expires_at=reservation.expires_at,
        confirmed_at=reservation.confirmed_at,
        cancelled_at=reservation.cancelled_at,
        created_at=reservation.created_at,
    )


async def increment_inventory(
    db: AsyncSession,
    tier_id: uuid.UUID,
    quantity: int,
) -> None:
    await db.execute(
        update(TicketTier)
        .where(TicketTier.id == tier_id)
        .values(
            available_quantity=TicketTier.available_quantity + quantity
        )
    )


async def expire_reservation_locked(
    db: AsyncSession,
    reservation: Reservation,
) -> None:
    """Expire a held reservation and return its inventory exactly once.

    Caller must hold a row lock on the reservation (``SELECT ... FOR UPDATE``)
    or be processing it through the SKIP LOCKED expiry sweep.
    """

    reservation.status = ReservationStatus.EXPIRED
    await increment_inventory(db, reservation.tier_id, reservation.quantity)


async def create_reservation(
    db: AsyncSession,
    user: User,
    payload: ReservationCreate,
    idempotency_key: str,
) -> IdempotentResult:
    if payload.quantity > settings.MAX_TICKETS_PER_RESERVATION:
        raise ConflictError(
            f"At most {settings.MAX_TICKETS_PER_RESERVATION} tickets "
            "can be reserved at once"
        )

    record, replay_body, replay_status = await begin_idempotent_request(
        db,
        user_id=user.id,
        endpoint=RESERVATION_ENDPOINT,
        key=idempotency_key,
        payload=payload.model_dump(mode="json"),
    )

    if replay_body is not None:
        return IdempotentResult(
            data=replay_body,
            status_code=replay_status or 200,
            replayed=True,
        )

    try:
        if settings.RESERVATION_USE_ROW_LOCK:
            # Lock and load the tier in one statement. Loading it twice would
            # leave the identity-map copy stale and let concurrent transactions
            # pass the availability check against the same old value.
            tier = await db.scalar(
                select(TicketTier)
                .options(selectinload(TicketTier.event))
                .where(TicketTier.id == payload.tier_id)
                .with_for_update()
            )
            if tier is None:
                raise NotFoundError("Ticket tier not found")
            if tier.event.status != EventStatus.PUBLISHED:
                raise ConflictError(
                    "This event is not currently open for booking"
                )
            if tier.available_quantity < payload.quantity:
                raise InsufficientInventoryError(
                    details={
                        "requested": payload.quantity,
                        "available": tier.available_quantity,
                    }
                )
            tier.available_quantity -= payload.quantity
            await db.flush()
        else:
            tier = await db.scalar(
                select(TicketTier)
                .options(selectinload(TicketTier.event))
                .where(TicketTier.id == payload.tier_id)
            )
            if tier is None:
                raise NotFoundError("Ticket tier not found")
            if tier.event.status != EventStatus.PUBLISHED:
                raise ConflictError(
                    "This event is not currently open for booking"
                )

            result = await db.execute(
                update(TicketTier)
                .where(
                    TicketTier.id == payload.tier_id,
                    TicketTier.available_quantity >= payload.quantity,
                )
                .values(
                    available_quantity=(
                        TicketTier.available_quantity - payload.quantity
                    )
                )
                .returning(TicketTier.available_quantity)
            )
            if result.scalar_one_or_none() is None:
                raise InsufficientInventoryError(
                    details={"requested": payload.quantity}
                )

        now = utcnow()
        reservation = Reservation(
            user_id=user.id,
            tier_id=tier.id,
            quantity=payload.quantity,
            status=ReservationStatus.HELD,
            expires_at=now
            + timedelta(minutes=settings.RESERVATION_HOLD_MINUTES),
        )
        db.add(reservation)
        await db.flush()
        await db.refresh(reservation)

        data = reservation_to_read(reservation, tier)
        finish_idempotent_request(
            record,
            201,
            data.model_dump(mode="json"),
        )
        await db.commit()

        return IdempotentResult(data=data, status_code=201)

    except Exception:
        await db.rollback()
        raise


async def get_reservation(
    db: AsyncSession,
    user: User,
    reservation_id: uuid.UUID,
) -> ReservationRead:
    reservation = await db.scalar(
        select(Reservation)
        .options(selectinload(Reservation.tier))
        .where(Reservation.id == reservation_id)
    )
    if reservation is None:
        raise NotFoundError("Reservation not found")
    if reservation.user_id != user.id and user.role != UserRole.ADMIN:
        raise NotFoundError("Reservation not found")
    return reservation_to_read(reservation)


async def list_user_reservations(
    db: AsyncSession,
    user: User,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[ReservationRead]:
    reservations = (
        await db.scalars(
            select(Reservation)
            .options(selectinload(Reservation.tier))
            .where(Reservation.user_id == user.id)
            .order_by(Reservation.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [reservation_to_read(reservation) for reservation in reservations]


async def list_all_reservations(
    db: AsyncSession,
    *,
    limit: int = 100,
    offset: int = 0,
) -> list[ReservationRead]:
    reservations = (
        await db.scalars(
            select(Reservation)
            .options(selectinload(Reservation.tier))
            .order_by(Reservation.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [reservation_to_read(reservation) for reservation in reservations]


async def cancel_reservation(
    db: AsyncSession,
    user: User,
    reservation_id: uuid.UUID,
) -> ReservationRead:
    reservation = await db.scalar(
        select(Reservation)
        .options(selectinload(Reservation.tier))
        .where(Reservation.id == reservation_id)
        .with_for_update()
    )
    if reservation is None:
        raise NotFoundError("Reservation not found")
    if reservation.user_id != user.id and user.role != UserRole.ADMIN:
        raise NotFoundError("Reservation not found")

    if reservation.status == ReservationStatus.CANCELLED:
        return reservation_to_read(reservation)

    if reservation.status == ReservationStatus.CONFIRMED:
        raise ConflictError("Confirmed reservations cannot be cancelled")
    if reservation.status == ReservationStatus.EXPIRED:
        raise ReservationExpiredError()

    if reservation.expires_at <= utcnow():
        await expire_reservation_locked(db, reservation)
        await db.commit()
        raise ReservationExpiredError()

    reservation.status = ReservationStatus.CANCELLED
    reservation.cancelled_at = utcnow()
    await increment_inventory(db, reservation.tier_id, reservation.quantity)
    await db.commit()

    return reservation_to_read(reservation)
