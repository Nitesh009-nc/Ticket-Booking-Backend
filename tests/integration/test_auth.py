from __future__ import annotations

from tests.helpers import admin_headers, register_and_login


async def test_register_login_and_me(client):
    register_response = await client.post(
        "/api/v1/auth/register",
        json={"email": "User@Example.com", "password": "UserPass123!"},
    )
    assert register_response.status_code == 201
    user = register_response.json()
    assert user["email"] == "user@example.com"
    assert user["role"] == "user"

    login_response = await client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "UserPass123!"},
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    me_response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["id"] == user["id"]


async def test_duplicate_email_and_bad_password(client):
    payload = {"email": "user@example.com", "password": "UserPass123!"}
    assert (await client.post("/api/v1/auth/register", json=payload)).status_code == 201

    duplicate = await client.post("/api/v1/auth/register", json=payload)
    assert duplicate.status_code == 409

    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "WrongPass123!"},
    )
    assert bad_login.status_code == 401


async def test_admin_endpoints_require_admin(client):
    user_auth = await register_and_login(client)
    forbidden = await client.get("/api/v1/admin/events", headers=user_auth)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    admin_auth = await admin_headers(client)
    allowed = await client.get("/api/v1/admin/events", headers=admin_auth)
    assert allowed.status_code == 200
