from __future__ import annotations

import asyncio
import uuid

from tests.helpers import (
    admin_headers,
    count_reservations,
    create_event_and_tier,
    get_tier_available,
    register_and_login,
    reserve,
)


async def test_concurrent_duplicate_requests_create_one_reservation(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=10,
    )

    key = uuid.uuid4().hex

    async def attempt():
        return await reserve(
            client,
            user_auth,
            tier["id"],
            quantity=1,
            key=key,
        )

    responses = await asyncio.gather(*(attempt() for _ in range(10)))

    assert all(response.status_code == 201 for response in responses)
    reservation_ids = {response.json()["id"] for response in responses}
    assert len(reservation_ids) == 1
    assert await count_reservations() == 1
    assert await get_tier_available(tier["id"]) == 9
