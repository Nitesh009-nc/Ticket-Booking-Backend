from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import IdempotencyConflictError
from app.models import IdempotencyKey


@dataclass
class IdempotentResult:
    data: Any
    status_code: int = 200
    replayed: bool = False


def hash_request_payload(payload: Any) -> str:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def begin_idempotent_request(
    db: AsyncSession,
    *,
    user_id,
    endpoint: str,
    key: str,
    payload: Any,
) -> tuple[IdempotencyKey | None, dict[str, Any] | None, int | None]:
    """Claim an idempotency key.

    Returns ``(record, replay_body, replay_status)``.  When a replay body is
    present the caller must return it without executing the operation again.

    The claim is inserted and flushed in the caller's transaction.  PostgreSQL
    serializes concurrent inserts for the same unique key, so duplicate requests
    either wait for the first transaction or receive the stored response.
    """

    request_hash = hash_request_payload(payload)
    record = IdempotencyKey(
        user_id=user_id,
        endpoint=endpoint,
        key=key,
        request_hash=request_hash,
    )
    db.add(record)

    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        existing = await db.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.key == key,
            )
        )
        if existing is None:
            raise IdempotencyConflictError(
                "The idempotency key could not be claimed. Please retry."
            ) from None
        if existing.request_hash != request_hash:
            raise IdempotencyConflictError(
                "This idempotency key was already used with a different request."
            ) from None
        if existing.response_status is not None:
            return None, existing.response_body, existing.response_status
        raise IdempotencyConflictError(
            "A request with this idempotency key is still in progress."
        ) from None

    return record, None, None


def finish_idempotent_request(
    record: IdempotencyKey | None,
    status_code: int,
    body: Any,
) -> None:
    if record is None:
        return
    record.response_status = status_code
    record.response_body = body


async def cleanup_expired_idempotency_keys(db: AsyncSession) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(
        hours=settings.IDEMPOTENCY_TTL_HOURS
    )
    result = await db.execute(
        delete(IdempotencyKey).where(IdempotencyKey.created_at < cutoff)
    )
    await db.commit()
    return result.rowcount or 0
