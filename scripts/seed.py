"""Seed a local development environment with an admin and a demo event."""

from __future__ import annotations

import asyncio
import os
from datetime import timedelta

from sqlalchemy import select

from app.core.security import hash_password
from app.core.time import utcnow
from app.db.session import AsyncSessionLocal
from app.models import (
    Event,
    EventStatus,
    TicketTier,
    User,
    UserRole,
)


async def seed() -> None:
    admin_email = os.getenv("SEED_ADMIN_EMAIL", "admin@eventflow.local")
    admin_password = os.getenv("SEED_ADMIN_PASSWORD", "AdminPass123!")

    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.email == admin_email))
        if admin is None:
            admin = User(
                email=admin_email,
                password_hash=hash_password(admin_password),
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            await db.flush()
            print(f"Created admin: {admin_email}")
        else:
            print(f"Admin already exists: {admin_email}")

        existing_event = await db.scalar(select(Event).limit(1))
        if existing_event is None:
            event = Event(
                title="EventFlow Launch Night",
                description="A demo event created by the seed script.",
                venue="Main Hall",
                starts_at=utcnow() + timedelta(days=30),
                status=EventStatus.PUBLISHED,
                created_by=admin.id,
            )
            db.add(event)
            await db.flush()

            db.add_all(
                [
                    TicketTier(
                        event_id=event.id,
                        name="General",
                        price_cents=2500,
                        total_quantity=100,
                        available_quantity=100,
                    ),
                    TicketTier(
                        event_id=event.id,
                        name="VIP",
                        price_cents=7500,
                        total_quantity=20,
                        available_quantity=20,
                    ),
                ]
            )
            print(f"Created demo event: {event.title}")
        else:
            print("An event already exists; skipping demo event creation")

        await db.commit()

    print("\nSeed complete.")
    print(f"Admin email:    {admin_email}")
    print(f"Admin password: {admin_password}")


if __name__ == "__main__":
    asyncio.run(seed())
