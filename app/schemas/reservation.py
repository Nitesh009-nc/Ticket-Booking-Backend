from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ReservationStatus


class ReservationCreate(BaseModel):
    tier_id: uuid.UUID
    quantity: int = Field(ge=1)


class ReservationRead(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    tier_id: uuid.UUID
    event_id: uuid.UUID
    tier_name: str
    quantity: int
    unit_price_cents: int
    total_price_cents: int
    status: ReservationStatus
    expires_at: datetime
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
