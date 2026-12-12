from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.models import Event, EventStatus, TicketTier
from app.schemas.tier import TicketTierCreate, TicketTierRead, TicketTierUpdate
from app.services.cache import bump_events_version


async def create_tier(
    db: AsyncSession,
    redis,
    event_id: uuid.UUID,
    payload: TicketTierCreate,
) -> TicketTierRead:
    event = await db.get(Event, event_id)
    if event is None:
        raise NotFoundError("Event not found")

    tier = TicketTier(
        event_id=event_id,
        name=payload.name,
        price_cents=payload.price_cents,
        total_quantity=payload.total_quantity,
        available_quantity=payload.total_quantity,
    )
    db.add(tier)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise ConflictError(
            "A ticket tier with this name already exists for the event"
        ) from None

    await db.refresh(tier)
    await bump_events_version(redis)
    return TicketTierRead.model_validate(tier)


async def update_tier(
    db: AsyncSession,
    redis,
    tier_id: uuid.UUID,
    payload: TicketTierUpdate,
) -> TicketTierRead:
    tier = await db.scalar(
        select(TicketTier).where(TicketTier.id == tier_id).with_for_update()
    )
    if tier is None:
        raise NotFoundError("Ticket tier not found")

    changes = payload.model_dump(exclude_unset=True)

    new_total = changes.get("total_quantity", tier.total_quantity)
    new_available = changes.get("available_quantity", tier.available_quantity)

    if new_total >= tier.total_quantity and "available_quantity" not in changes:
        # Preserve the number of tickets already sold when capacity grows.
        new_available = tier.available_quantity + (
            new_total - tier.total_quantity
        )
    elif new_total < tier.total_quantity and "available_quantity" not in changes:
        sold = tier.total_quantity - tier.available_quantity
        new_available = new_total - sold

    if new_available < 0:
        raise ConflictError(
            "Total quantity cannot be lower than the number of sold tickets"
        )
    if new_available > new_total:
        raise ConflictError(
            "Available quantity cannot exceed total quantity"
        )

    tier.total_quantity = new_total
    tier.available_quantity = new_available
    for field in ("name", "price_cents"):
        if field in changes:
            setattr(tier, field, changes[field])

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise ConflictError(
            "A ticket tier with this name already exists for the event"
        ) from None

    await db.refresh(tier)
    await bump_events_version(redis)
    return TicketTierRead.model_validate(tier)


async def list_tiers_for_event(
    db: AsyncSession,
    event_id: uuid.UUID,
    *,
    published_only: bool = True,
) -> list[TicketTierRead]:
    event = await db.get(Event, event_id)
    if event is None:
        raise NotFoundError("Event not found")
    if published_only and event.status != EventStatus.PUBLISHED:
        raise NotFoundError("Event not found")

    tiers = (
        await db.scalars(
            select(TicketTier)
            .where(TicketTier.event_id == event_id)
            .order_by(TicketTier.price_cents.asc())
        )
    ).all()
    return [TicketTierRead.model_validate(tier) for tier in tiers]
