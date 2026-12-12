from __future__ import annotations

import time
import uuid
from typing import Annotated

import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ForbiddenError, RateLimitError, UnauthorizedError
from app.core.security import InvalidTokenError, decode_access_token
from app.db.session import get_db
from app.models import User, UserRole

logger = structlog.get_logger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[AsyncSession, Depends(get_db)]
BearerCredentials = Annotated[
    HTTPAuthorizationCredentials | None,
    Depends(bearer_scheme),
]


def get_redis(request: Request):
    return request.app.state.redis


async def _resolve_user(
    credentials: HTTPAuthorizationCredentials | None,
    db: AsyncSession,
) -> User | None:
    if credentials is None:
        return None

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (InvalidTokenError, KeyError, ValueError, TypeError):
        return None

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        return None

    return user


async def get_current_user(
    credentials: BearerCredentials,
    db: DbSession,
) -> User:
    user = await _resolve_user(credentials, db)
    if user is None:
        raise UnauthorizedError("Invalid or expired bearer token")
    return user


async def get_optional_current_user(
    credentials: BearerCredentials,
    db: DbSession,
) -> User | None:
    return await _resolve_user(credentials, db)


async def require_admin(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if user.role != UserRole.ADMIN:
        raise ForbiddenError("Administrator access is required")
    return user


async def enforce_reservation_rate_limit(
    user: Annotated[User, Depends(get_current_user)],
    redis=Depends(get_redis),
) -> None:
    """Apply a per-user fixed-window rate limit, failing open if Redis is down."""

    limit = settings.RATE_LIMIT_RESERVE_PER_MINUTE
    if limit <= 0:
        return

    window = int(time.time() // 60)
    key = f"ratelimit:reservations:{user.id}:{window}"

    try:
        count = await redis.incr(key)
        # Refresh the TTL on every hit so a partially failed request can never
        # leave an orphaned counter behind without an expiry.
        await redis.expire(key, 60)
        if count > limit:
            ttl = await redis.ttl(key)
            raise RateLimitError(
                "Too many reservation attempts. Please try again shortly.",
                retry_after=max(int(ttl), 1),
            )
    except RateLimitError:
        raise
    except Exception:
        logger.warning("rate_limit_unavailable", exc_info=True)
