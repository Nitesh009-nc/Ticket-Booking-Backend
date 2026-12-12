from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select

from app.core.security import hash_password
from app.core.time import utcnow
from app.db.session import AsyncSessionLocal
from app.models import Reservation, TicketTier, User, UserRole


async def create_admin(
    email: str = "admin@example.com",
    password: str = "AdminPass123!",
) -> User:
    async with AsyncSessionLocal() as db:
        user = User(
            email=email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


async def login(
    client,
    email: str,
    password: str,
) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def register_and_login(
    client,
    email: str = "user@example.com",
    password: str = "UserPass123!",
) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    return await login(client, email, password)


async def admin_headers(
    client,
    email: str = "admin@example.com",
    password: str = "AdminPass123!",
) -> dict[str, str]:
    await create_admin(email, password)
    return await login(client, email, password)


async def create_event_and_tier(
    client,
    admin_auth: dict[str, str],
    *,
    total_quantity: int = 10,
    price_cents: int = 2500,
    status: str = "published",
) -> tuple[dict, dict]:
    event_response = await client.post(
        "/api/v1/admin/events",
        headers=admin_auth,
        json={
            "title": f"Test Event {uuid.uuid4().hex[:8]}",
            "description": "An event used by automated tests",
            "venue": "Test Hall",
            "starts_at": (utcnow() + timedelta(days=10)).isoformat(),
            "status": status,
        },
    )
    assert event_response.status_code == 201, event_response.text
    event = event_response.json()

    tier_response = await client.post(
        f"/api/v1/admin/events/{event['id']}/tiers",
        headers=admin_auth,
        json={
            "name": "General",
            "price_cents": price_cents,
            "total_quantity": total_quantity,
        },
    )
    assert tier_response.status_code == 201, tier_response.text
    return event, tier_response.json()


def idempotency_headers(
    auth: dict[str, str],
    key: str | None = None,
) -> dict[str, str]:
    return {
        **auth,
        "Idempotency-Key": key or uuid.uuid4().hex,
    }


async def reserve(
    client,
    auth: dict[str, str],
    tier_id: str,
    *,
    quantity: int = 1,
    key: str | None = None,
):
    return await client.post(
        "/api/v1/reservations",
        headers=idempotency_headers(auth, key),
        json={"tier_id": tier_id, "quantity": quantity},
    )


async def pay(
    client,
    auth: dict[str, str],
    reservation_id: str,
    *,
    card_token: str = "tok_visa",
    card_last4: str = "4242",
    key: str | None = None,
):
    return await client.post(
        "/api/v1/payments",
        headers=idempotency_headers(auth, key),
        json={
            "reservation_id": reservation_id,
            "card_token": card_token,
            "card_last4": card_last4,
        },
    )


async def get_tier_available(tier_id: str) -> int:
    async with AsyncSessionLocal() as db:
        available = await db.scalar(
            select(TicketTier.available_quantity).where(
                TicketTier.id == uuid.UUID(tier_id)
            )
        )
        assert available is not None
        return available


async def get_reservation(reservation_id: str) -> Reservation:
    async with AsyncSessionLocal() as db:
        reservation = await db.get(Reservation, uuid.UUID(reservation_id))
        assert reservation is not None
        return reservation


async def count_reservations() -> int:
    async with AsyncSessionLocal() as db:
        return len((await db.scalars(select(Reservation))).all())


async def force_expire_reservation(reservation_id: str) -> None:
    async with AsyncSessionLocal() as db:
        reservation = await db.get(Reservation, uuid.UUID(reservation_id))
        assert reservation is not None
        reservation.expires_at = utcnow() - timedelta(minutes=1)
        await db.commit()
