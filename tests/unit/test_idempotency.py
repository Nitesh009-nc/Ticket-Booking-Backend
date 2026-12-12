from app.services.idempotency import hash_request_payload


def test_request_hash_is_order_independent():
    first = {"quantity": 2, "tier_id": "abc"}
    second = {"tier_id": "abc", "quantity": 2}

    assert hash_request_payload(first) == hash_request_payload(second)


def test_request_hash_changes_with_payload():
    first = {"quantity": 1, "tier_id": "abc"}
    second = {"quantity": 2, "tier_id": "abc"}

    assert hash_request_payload(first) != hash_request_payload(second)
    assert len(hash_request_payload(first)) == 64
