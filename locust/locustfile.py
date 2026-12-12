"""Locust load profile for EventFlow.

Run against a seeded environment:

    locust -f locust/locustfile.py --host http://localhost:8000
"""

from __future__ import annotations

import uuid

from locust import HttpUser, between, task


class EventFlowUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        self.email = f"load-{uuid.uuid4().hex[:12]}@example.com"
        self.password = "LoadTest123!"
        self.headers = {}

        self.client.post(
            "/api/v1/auth/register",
            json={"email": self.email, "password": self.password},
        )
        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": self.email, "password": self.password},
        )
        if response.status_code == 200:
            token = response.json()["access_token"]
            self.headers = {"Authorization": f"Bearer {token}"}

        self.tier_id = None
        events = self.client.get("/api/v1/events")
        if events.status_code == 200 and events.json():
            tiers = events.json()[0].get("tiers", [])
            if tiers:
                self.tier_id = tiers[0]["id"]

    @task(3)
    def browse_events(self) -> None:
        self.client.get("/api/v1/events")

    @task(1)
    def reserve_and_pay(self) -> None:
        if not self.headers or not self.tier_id:
            return

        reservation = self.client.post(
            "/api/v1/reservations",
            headers={
                **self.headers,
                "Idempotency-Key": uuid.uuid4().hex,
            },
            json={"tier_id": self.tier_id, "quantity": 1},
        )
        if reservation.status_code != 201:
            return

        reservation_id = reservation.json()["id"]
        self.client.post(
            "/api/v1/payments",
            headers={
                **self.headers,
                "Idempotency-Key": uuid.uuid4().hex,
            },
            json={
                "reservation_id": reservation_id,
                "card_token": "tok_visa",
                "card_last4": "4242",
            },
        )
