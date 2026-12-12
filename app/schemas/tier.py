from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class TicketTierCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price_cents: int = Field(ge=0)
    total_quantity: int = Field(gt=0)


class TicketTierUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    price_cents: int | None = Field(default=None, ge=0)
    total_quantity: int | None = Field(default=None, gt=0)
    available_quantity: int | None = Field(default=None, ge=0)


class TicketTierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    name: str
    price_cents: int
    total_quantity: int
    available_quantity: int
