from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import DbSession, get_redis, require_admin
from app.models import User
from app.schemas.admin import AdminStats
from app.schemas.event import EventCreate, EventRead, EventUpdate
from app.schemas.payment import PaymentRead
from app.schemas.reservation import ReservationRead
from app.schemas.tier import TicketTierCreate, TicketTierRead, TicketTierUpdate
from app.services import event_service, payment_service, reservation_service, tier_service
from app.workers.expiry import get_admin_stats, run_expiry_job_once

router = APIRouter(prefix="/admin", tags=["Administration"])

AdminUser = Annotated[User, Depends(require_admin)]


@router.get("/events", response_model=list[EventRead])
async def list_all_events(
    admin: AdminUser,
    db: DbSession,
    redis=Depends(get_redis),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[EventRead]:
    return await event_service.list_events(
        db,
        redis,
        published_only=False,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/events",
    response_model=EventRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_event(
    payload: EventCreate,
    admin: AdminUser,
    db: DbSession,
    redis=Depends(get_redis),
) -> EventRead:
    return await event_service.create_event(db, redis, admin, payload)


@router.patch("/events/{event_id}", response_model=EventRead)
async def update_event(
    event_id: uuid.UUID,
    payload: EventUpdate,
    admin: AdminUser,
    db: DbSession,
    redis=Depends(get_redis),
) -> EventRead:
    return await event_service.update_event(db, redis, event_id, payload)


@router.get(
    "/events/{event_id}/tiers",
    response_model=list[TicketTierRead],
)
async def list_event_tiers(
    event_id: uuid.UUID,
    admin: AdminUser,
    db: DbSession,
) -> list[TicketTierRead]:
    return await tier_service.list_tiers_for_event(
        db,
        event_id,
        published_only=False,
    )


@router.post(
    "/events/{event_id}/tiers",
    response_model=TicketTierRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_tier(
    event_id: uuid.UUID,
    payload: TicketTierCreate,
    admin: AdminUser,
    db: DbSession,
    redis=Depends(get_redis),
) -> TicketTierRead:
    return await tier_service.create_tier(db, redis, event_id, payload)


@router.patch("/tiers/{tier_id}", response_model=TicketTierRead)
async def update_tier(
    tier_id: uuid.UUID,
    payload: TicketTierUpdate,
    admin: AdminUser,
    db: DbSession,
    redis=Depends(get_redis),
) -> TicketTierRead:
    return await tier_service.update_tier(db, redis, tier_id, payload)


@router.get("/reservations", response_model=list[ReservationRead])
async def list_all_reservations(
    admin: AdminUser,
    db: DbSession,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ReservationRead]:
    return await reservation_service.list_all_reservations(
        db,
        limit=limit,
        offset=offset,
    )


@router.get("/payments", response_model=list[PaymentRead])
async def list_all_payments(
    admin: AdminUser,
    db: DbSession,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[PaymentRead]:
    return await payment_service.list_all_payments(
        db,
        limit=limit,
        offset=offset,
    )


@router.get("/stats", response_model=AdminStats)
async def stats(admin: AdminUser, db: DbSession) -> AdminStats:
    return await get_admin_stats(db)


@router.post("/expiry/run")
async def run_expiry(admin: AdminUser) -> dict[str, int]:
    expired, cleaned = await run_expiry_job_once()
    return {
        "expired_reservations": expired,
        "cleaned_idempotency_keys": cleaned,
    }
