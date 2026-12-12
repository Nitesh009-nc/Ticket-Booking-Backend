import uuid

import pytest

from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    password = "CorrectHorseBatteryStaple!"
    password_hash = hash_password(password)

    assert password_hash != password
    assert verify_password(password, password_hash) is True
    assert verify_password("wrong-password", password_hash) is False


def test_access_token_roundtrip():
    user_id = uuid.uuid4()
    token, expires_in = create_access_token(user_id, "admin")

    payload = decode_access_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["role"] == "admin"
    assert payload["type"] == "access"
    assert expires_in > 0


def test_invalid_token_is_rejected():
    with pytest.raises(InvalidTokenError):
        decode_access_token("not-a-real-token")
