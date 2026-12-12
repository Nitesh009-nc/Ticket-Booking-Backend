from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PaymentStatus


class PaymentCreate(BaseModel):
    reservation_id: uuid.UUID
    card_token: str = Field(min_length=3, max_length=100)
    card_last4: str | None = Field(default=None, min_length=4, max_length=4)


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reservation_id: uuid.UUID
    amount_cents: int
    status: PaymentStatus
    provider_ref: str | None
    card_last4: str | None
    created_at: datetime
