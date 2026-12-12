from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import (
    ConflictError,
    NotFoundError,
    ReservationExpiredError,
)
from app.core.time import utcnow
from app.models import (
    Payment,
    PaymentStatus,
    Reservation,
    ReservationStatus,
    User,
)
from app.schemas.payment import PaymentCreate, PaymentRead
from app.services.idempotency import (
    IdempotentResult,
    begin_idempotent_request,
    finish_idempotent_request,
)
from app.services.reservation_service import expire_reservation_locked

PAYMENT_ENDPOINT = "POST /payments"


async def create_payment(
    db: AsyncSession,
    user: User,
    payload: PaymentCreate,
    idempotency_key: str,
) -> IdempotentResult:
    record, replay_body, replay_status = await begin_idempotent_request(
        db,
        user_id=user.id,
        endpoint=PAYMENT_ENDPOINT,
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
        reservation = await db.scalar(
            select(Reservation)
            .options(selectinload(Reservation.tier))
            .where(Reservation.id == payload.reservation_id)
            .with_for_update()
        )
        if reservation is None or reservation.user_id != user.id:
            raise NotFoundError("Reservation not found")

        if reservation.status == ReservationStatus.CONFIRMED:
            raise ConflictError("This reservation is already paid")
        if reservation.status == ReservationStatus.CANCELLED:
            raise ConflictError("This reservation was cancelled")
        if reservation.status == ReservationStatus.EXPIRED:
            raise ReservationExpiredError()

        now = utcnow()
        if reservation.expires_at <= now:
            await expire_reservation_locked(db, reservation)
            # Persist the inventory return, but release the idempotency claim so
            # a later retry observes the expired state instead of an in-progress
            # key.
            if record is not None:
                await db.delete(record)
            await db.commit()
            raise ReservationExpiredError()

        amount_cents = reservation.tier.price_cents * reservation.quantity
        payment = Payment(
            reservation_id=reservation.id,
            amount_cents=amount_cents,
            status=PaymentStatus.PENDING,
            card_last4=payload.card_last4,
        )
        db.add(payment)

        succeeded = not payload.card_token.lower().startswith("fail")
        if succeeded:
            payment.status = PaymentStatus.SUCCEEDED
            payment.provider_ref = f"sim_{uuid.uuid4().hex[:16]}"
            reservation.status = ReservationStatus.CONFIRMED
            reservation.confirmed_at = now
        else:
            payment.status = PaymentStatus.FAILED

        await db.flush()
        await db.refresh(payment)

        data = PaymentRead.model_validate(payment)
        finish_idempotent_request(record, 200, data.model_dump(mode="json"))
        await db.commit()

        return IdempotentResult(data=data, status_code=200)

    except Exception:
        await db.rollback()
        raise


async def get_payment(
    db: AsyncSession,
    user: User,
    payment_id: uuid.UUID,
) -> PaymentRead:
    payment = await db.scalar(
        select(Payment)
        .join(Reservation, Payment.reservation_id == Reservation.id)
        .where(
            Payment.id == payment_id,
            Reservation.user_id == user.id,
        )
    )
    if payment is None:
        raise NotFoundError("Payment not found")
    return PaymentRead.model_validate(payment)


async def list_user_payments(
    db: AsyncSession,
    user: User,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[PaymentRead]:
    payments = (
        await db.scalars(
            select(Payment)
            .join(Reservation, Payment.reservation_id == Reservation.id)
            .where(Reservation.user_id == user.id)
            .order_by(Payment.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [PaymentRead.model_validate(payment) for payment in payments]


async def list_all_payments(
    db: AsyncSession,
    *,
    limit: int = 100,
    offset: int = 0,
) -> list[PaymentRead]:
    payments = (
        await db.scalars(
            select(Payment)
            .order_by(Payment.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [PaymentRead.model_validate(payment) for payment in payments]
