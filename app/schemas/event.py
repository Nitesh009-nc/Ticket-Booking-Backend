from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import EventStatus
from app.schemas.tier import TicketTierRead


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    venue: str = Field(min_length=1, max_length=255)
    starts_at: datetime
    status: EventStatus = EventStatus.DRAFT


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    venue: str | None = Field(default=None, min_length=1, max_length=255)
    starts_at: datetime | None = None
    status: EventStatus | None = None


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    venue: str
    starts_at: datetime
    status: EventStatus
    created_by: uuid.UUID
    created_at: datetime
    tiers: list[TicketTierRead] = Field(default_factory=list)
