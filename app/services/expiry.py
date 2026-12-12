from __future__ import annotations

import uuid
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.models import Reservation, ReservationStatus
from app.services.reservation_service import increment_inventory


async def sweep_expired_reservations(
    db: AsyncSession,
    batch_size: int = 100,
) -> int:
    """Return inventory for expired holds in one safe batch.

    ``FOR UPDATE SKIP LOCKED`` lets multiple API instances sweep concurrently
    without processing the same reservation twice.
    """

    reservations = (
        await db.scalars(
            select(Reservation)
            .where(
                Reservation.status == ReservationStatus.HELD,
                Reservation.expires_at <= utcnow(),
            )
            .order_by(Reservation.expires_at.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
    ).all()

    if not reservations:
        await db.rollback()
        return 0

    tier_quantities: Counter[uuid.UUID] = Counter()
    for reservation in reservations:
        reservation.status = ReservationStatus.EXPIRED
        tier_quantities[reservation.tier_id] += reservation.quantity

    # Update tiers in a stable order so concurrent sweeps touching overlapping
    # tiers cannot deadlock on the inventory rows.
    for tier_id in sorted(tier_quantities):
        await increment_inventory(db, tier_id, tier_quantities[tier_id])

    await db.commit()
    return len(reservations)
