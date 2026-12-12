from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.core.deps import DbSession
from app.schemas.tier import TicketTierRead
from app.services import tier_service

router = APIRouter(prefix="/events", tags=["Ticket Tiers"])


@router.get("/{event_id}/tiers", response_model=list[TicketTierRead])
async def list_tiers(
    event_id: uuid.UUID,
    db: DbSession,
) -> list[TicketTierRead]:
    return await tier_service.list_tiers_for_event(
        db,
        event_id,
        published_only=True,
    )
