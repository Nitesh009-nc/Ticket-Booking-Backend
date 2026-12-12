from __future__ import annotations

import uuid

from tests.helpers import (
    admin_headers,
    create_event_and_tier,
    force_expire_reservation,
    get_reservation,
    get_tier_available,
    pay,
    register_and_login,
    reserve,
)


async def test_successful_payment_confirms_reservation_once(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=5,
        price_cents=2500,
    )

    reservation_response = await reserve(
        client,
        user_auth,
        tier["id"],
        quantity=2,
    )
    assert reservation_response.status_code == 201
    reservation_id = reservation_response.json()["id"]

    key = uuid.uuid4().hex
    payment_response = await pay(
        client,
        user_auth,
        reservation_id,
        key=key,
    )
    assert payment_response.status_code == 200, payment_response.text
    payment = payment_response.json()
    assert payment["status"] == "succeeded"
    assert payment["amount_cents"] == 5000
    assert payment["provider_ref"].startswith("sim_")

    confirmed = await get_reservation(reservation_id)
    assert confirmed.status.value == "confirmed"
    assert await get_tier_available(tier["id"]) == 3

    replay = await pay(client, user_auth, reservation_id, key=key)
    assert replay.status_code == 200
    assert replay.json()["id"] == payment["id"]
    assert replay.headers.get("Idempotency-Replayed") == "true"

    already_paid = await pay(client, user_auth, reservation_id)
    assert already_paid.status_code == 409
    assert already_paid.json()["error"]["code"] == "conflict"

    payments = await client.get("/api/v1/payments", headers=user_auth)
    assert payments.status_code == 200
    assert len(payments.json()) == 1


async def test_failed_payment_keeps_hold_until_cancelled(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=5,
        price_cents=1000,
    )

    reservation_response = await reserve(
        client,
        user_auth,
        tier["id"],
        quantity=2,
    )
    reservation_id = reservation_response.json()["id"]

    failed = await pay(
        client,
        user_auth,
        reservation_id,
        card_token="fail_card",
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"

    held = await get_reservation(reservation_id)
    assert held.status.value == "held"
    assert await get_tier_available(tier["id"]) == 3

    cancelled = await client.post(
        f"/api/v1/reservations/{reservation_id}/cancel",
        headers=user_auth,
    )
    assert cancelled.status_code == 200
    assert await get_tier_available(tier["id"]) == 5


async def test_payment_after_hold_expiry_returns_inventory(client):
    admin_auth = await admin_headers(client)
    user_auth = await register_and_login(client)
    _, tier = await create_event_and_tier(
        client,
        admin_auth,
        total_quantity=5,
        price_cents=1000,
    )

    reservation_response = await reserve(
        client,
        user_auth,
        tier["id"],
        quantity=2,
    )
    reservation_id = reservation_response.json()["id"]
    await force_expire_reservation(reservation_id)

    key = uuid.uuid4().hex
    expired = await pay(
        client,
        user_auth,
        reservation_id,
        key=key,
    )
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "reservation_expired"

    reservation = await get_reservation(reservation_id)
    assert reservation.status.value == "expired"
    assert await get_tier_available(tier["id"]) == 5

    retry = await pay(
        client,
        user_auth,
        reservation_id,
        key=key,
    )
    assert retry.status_code == 409
    assert retry.json()["error"]["code"] == "reservation_expired"


async def test_user_cannot_pay_for_another_users_reservation(client):
    admin_auth = await admin_headers(client)
    first_user = await register_and_login(client, email="first@example.com")
    second_user = await register_and_login(client, email="second@example.com")
    _, tier = await create_event_and_tier(client, admin_auth)

    reservation_response = await reserve(client, first_user, tier["id"])
    reservation_id = reservation_response.json()["id"]

    response = await pay(client, second_user, reservation_id)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
