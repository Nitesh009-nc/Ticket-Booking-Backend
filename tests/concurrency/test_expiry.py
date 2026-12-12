from __future__ import annotations

import asyncio

from app.db.session import AsyncSessionLocal
from app.services.expiry import sweep_expired_reservations
from tests.helpers import (
    admin_headers,
    create_event_and_tier,
    force_expire_reservation,
    get_reservation,
    get_tier_available,
    register_and_login,
    reserve,
)


async def _sweep() -> int:
    async with AsyncSessionLocal() as db:
        return await sweep_expired_reservations(db)


async def test_expired_hold_returns_inventory_exactly_once(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=5,
    )

    reservation_response = await reserve(
        client,
        user_auth,
        tier["id"],
        quantity=2,
    )
    reservation_id = reservation_response.json()["id"]
    assert await get_tier_available(tier["id"]) == 3

    await force_expire_reservation(reservation_id)

    first_results = await asyncio.gather(_sweep(), _sweep())
    assert sum(first_results) == 1

    reservation = await get_reservation(reservation_id)
    assert reservation.status.value == "expired"
    assert await get_tier_available(tier["id"]) == 5

    assert await _sweep() == 0
    assert await get_tier_available(tier["id"]) == 5
