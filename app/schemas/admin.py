from __future__ import annotations

from pydantic import BaseModel


class AdminStats(BaseModel):
    total_events: int
    published_events: int
    total_reservations: int
    held_reservations: int
    confirmed_reservations: int
    expired_reservations: int
    total_payments: int
    succeeded_payments: int
    revenue_cents: int
