from __future__ import annotations

from tests.helpers import admin_headers, create_event_and_tier, register_and_login


async def test_admin_can_create_and_public_can_read_event(client):
    admin_auth = await admin_headers(client)
    event, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=25,
        price_cents=3000,
    )

    listing = await client.get("/api/v1/events")
    assert listing.status_code == 200
    assert any(item["id"] == event["id"] for item in listing.json())

    detail = await client.get(f"/api/v1/events/{event['id']}")
    assert detail.status_code == 200
    assert detail.json()["tiers"][0]["id"] == tier["id"]

    tiers = await client.get(f"/api/v1/events/{event['id']}/tiers")
    assert tiers.status_code == 200
    assert tiers.json()[0]["available_quantity"] == 25


async def test_draft_events_are_hidden_from_public(client):
    admin_auth = await admin_headers(client)
    event, _ = await create_event_and_tier(
        client,
        admin_auth,
        status="draft",
    )

    detail = await client.get(f"/api/v1/events/{event['id']}")
    assert detail.status_code == 404

    listing = await client.get("/api/v1/events")
    assert all(item["id"] != event["id"] for item in listing.json())


async def test_regular_user_cannot_create_events(client):
    user_auth = await register_and_login(client)
    response = await client.post(
        "/api/v1/admin/events",
        headers=user_auth,
        json={
            "title": "Unauthorized Event",
            "venue": "Test Hall",
            "starts_at": "2030-01-01T12:00:00+00:00",
        },
    )
    assert response.status_code == 403
