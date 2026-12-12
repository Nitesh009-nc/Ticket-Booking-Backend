from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import NotFoundError
from app.core.time import ensure_aware
from app.models import Event, EventStatus, User
from app.schemas.event import EventCreate, EventRead, EventUpdate
from app.services.cache import (
    bump_events_version,
    cache_get_json,
    cache_set_json,
    get_events_version,
)


async def create_event(
    db: AsyncSession,
    redis,
    creator: User,
    payload: EventCreate,
) -> EventRead:
    event = Event(
        title=payload.title,
        description=payload.description,
        venue=payload.venue,
        starts_at=ensure_aware(payload.starts_at),
        status=payload.status,
        created_by=creator.id,
    )
    db.add(event)
    await db.commit()
    await bump_events_version(redis)
    return await get_event(db, event.id, published_only=False)


async def update_event(
    db: AsyncSession,
    redis,
    event_id: uuid.UUID,
    payload: EventUpdate,
) -> EventRead:
    event = await db.scalar(
        select(Event)
        .options(selectinload(Event.tiers))
        .where(Event.id == event_id)
    )
    if event is None:
        raise NotFoundError("Event not found")

    changes = payload.model_dump(exclude_unset=True)
    if "starts_at" in changes and changes["starts_at"] is not None:
        changes["starts_at"] = ensure_aware(changes["starts_at"])

    for field, value in changes.items():
        setattr(event, field, value)

    await db.commit()
    await bump_events_version(redis)
    return await get_event(db, event.id, published_only=False)


async def get_event(
    db: AsyncSession,
    event_id: uuid.UUID,
    *,
    published_only: bool = True,
) -> EventRead:
    event = await db.scalar(
        select(Event)
        .options(selectinload(Event.tiers))
        .where(Event.id == event_id)
    )
    if event is None:
        raise NotFoundError("Event not found")
    if published_only and event.status != EventStatus.PUBLISHED:
        raise NotFoundError("Event not found")
    return EventRead.model_validate(event)


async def list_events(
    db: AsyncSession,
    redis,
    *,
    published_only: bool = True,
    limit: int = 50,
    offset: int = 0,
) -> list[EventRead]:
    version = await get_events_version(redis)
    cache_key = (
        f"events:v{version}:list:{int(published_only)}:{limit}:{offset}"
    )

    cached = await cache_get_json(redis, cache_key)
    if cached is not None:
        return [EventRead.model_validate(item) for item in cached]

    query = (
        select(Event)
        .options(selectinload(Event.tiers))
        .order_by(Event.starts_at.asc())
        .limit(limit)
        .offset(offset)
    )
    if published_only:
        query = query.where(Event.status == EventStatus.PUBLISHED)

    events = (await db.scalars(query)).all()
    result = [EventRead.model_validate(event) for event in events]
    await cache_set_json(
        redis,
        cache_key,
        [event.model_dump(mode="json") for event in result],
        ttl=settings.CACHE_TTL_SECONDS,
    )
    return result
