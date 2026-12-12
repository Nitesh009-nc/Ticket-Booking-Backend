from __future__ import annotations

import uuid

from app.core.config import settings
from tests.helpers import (
    admin_headers,
    create_event_and_tier,
    get_tier_available,
    register_and_login,
    reserve,
)


async def test_reservation_lifecycle_and_idempotent_replay(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=5,
    )

    key = uuid.uuid4().hex
    created = await reserve(client, user_auth, tier["id"], quantity=2, key=key)
    assert created.status_code == 201, created.text
    reservation = created.json()
    assert reservation["status"] == "held"
    assert reservation["total_price_cents"] == 5000
    assert await get_tier_available(tier["id"]) == 3

    replay = await reserve(client, user_auth, tier["id"], quantity=2, key=key)
    assert replay.status_code == 201
    assert replay.json()["id"] == reservation["id"]
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert await get_tier_available(tier["id"]) == 3

    reused = await reserve(client, user_auth, tier["id"], quantity=1, key=key)
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "idempotency_key_reused"
    assert await get_tier_available(tier["id"]) == 3

    cancelled = await client.post(
        f"/api/v1/reservations/{reservation['id']}/cancel",
        headers=user_auth,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert await get_tier_available(tier["id"]) == 5

    cancelled_again = await client.post(
        f"/api/v1/reservations/{reservation['id']}/cancel",
        headers=user_auth,
    )
    assert cancelled_again.status_code == 200
    assert cancelled_again.json()["status"] == "cancelled"
    assert await get_tier_available(tier["id"]) == 5


async def test_insufficient_inventory_is_rejected(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=1,
    )

    first = await reserve(client, user_auth, tier["id"], quantity=1)
    assert first.status_code == 201
    assert await get_tier_available(tier["id"]) == 0

    second = await reserve(client, user_auth, tier["id"], quantity=1)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "insufficient_inventory"
    assert await get_tier_available(tier["id"]) == 0


async def test_row_lock_mode_is_also_safe(client, monkeypatch):
    monkeypatch.setattr(settings, "RESERVATION_USE_ROW_LOCK", True)

    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=2,
    )

    first = await reserve(client, user_auth, tier["id"], quantity=2)
    assert first.status_code == 201
    assert await get_tier_available(tier["id"]) == 0

    second = await reserve(client, user_auth, tier["id"], quantity=1)
    assert second.status_code == 409


async def test_maximum_tickets_per_reservation(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=20,
    )

    response = await reserve(
        client,
        user_auth,
        tier["id"],
        quantity=settings.MAX_TICKETS_PER_RESERVATION + 1,
    )
    assert response.status_code == 409
    assert await get_tier_available(tier["id"]) == 20


async def test_users_only_see_their_own_reservations(client):
    admin_auth = await admin_headers(client)
    first_user = await register_and_login(client, email="first@example.com")
    second_user = await register_and_login(client, email="second@example.com")
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=5,
    )

    created = await reserve(client, first_user, tier["id"])
    assert created.status_code == 201
    reservation_id = created.json()["id"]

    own = await client.get(
        f"/api/v1/reservations/{reservation_id}",
        headers=first_user,
    )
    assert own.status_code == 200

    other = await client.get(
        f"/api/v1/reservations/{reservation_id}",
        headers=second_user,
    )
    assert other.status_code == 404

    listing = await client.get("/api/v1/reservations", headers=second_user)
    assert listing.status_code == 200
    assert listing.json() == []


async def test_reservation_endpoint_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_RESERVE_PER_MINUTE", 1)

    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(client, admin_auth)

    first = await reserve(client, user_auth, tier["id"])
    assert first.status_code == 201

    second = await reserve(client, user_auth, tier["id"])
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "rate_limited"
    assert first.headers.get("X-Request-ID")
    assert second.headers.get("Retry-After")


async def test_quantity_validation(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(client, admin_auth)

    response = await client.post(
        "/api/v1/reservations",
        headers={
            **user_auth,
            "Idempotency-Key": uuid.uuid4().hex,
        },
        json={"tier_id": tier["id"], "quantity": 0},
    )
    assert response.status_code == 422
