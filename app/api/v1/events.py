from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.core.deps import DbSession, get_redis
from app.schemas.event import EventRead
from app.services import event_service

router = APIRouter(prefix="/events", tags=["Events"])


@router.get("", response_model=list[EventRead])
async def list_events(
    db: DbSession,
    redis=Depends(get_redis),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[EventRead]:
    return await event_service.list_events(
        db,
        redis,
        published_only=True,
        limit=limit,
        offset=offset,
    )


@router.get("/{event_id}", response_model=EventRead)
async def get_event(event_id: uuid.UUID, db: DbSession) -> EventRead:
    return await event_service.get_event(db, event_id, published_only=True)
