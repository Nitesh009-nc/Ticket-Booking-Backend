from __future__ import annotations

import asyncio

import pytest

from app.core.config import settings
from tests.helpers import (
    admin_headers,
    count_reservations,
    create_event_and_tier,
    get_tier_available,
    register_and_login,
    reserve,
)


@pytest.mark.parametrize("total_tickets,requests", [(1, 20), (5, 25)])
@pytest.mark.parametrize("use_row_lock", [False, True])
async def test_concurrent_requests_never_oversell(
    client,
    monkeypatch,
    total_tickets,
    requests,
    use_row_lock,
):
    monkeypatch.setattr(settings, "RESERVATION_USE_ROW_LOCK", use_row_lock)

    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=total_tickets,
    )

    async def attempt():
        return await reserve(client, user_auth, tier["id"], quantity=1)

    responses = await asyncio.gather(*(attempt() for _ in range(requests)))
    statuses = [response.status_code for response in responses]

    assert statuses.count(201) == total_tickets
    assert statuses.count(409) == requests - total_tickets
    assert await get_tier_available(tier["id"]) == 0
    assert await count_reservations() == total_tickets
