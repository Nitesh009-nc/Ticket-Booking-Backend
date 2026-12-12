from __future__ import annotations

import json
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

EVENTS_VERSION_KEY = "events:version"


async def get_events_version(redis) -> str:
    try:
        version = await redis.get(EVENTS_VERSION_KEY)
        return str(version or "0")
    except Exception:
        logger.warning("cache_version_unavailable", exc_info=True)
        return "0"


async def bump_events_version(redis) -> None:
    try:
        await redis.incr(EVENTS_VERSION_KEY)
    except Exception:
        logger.warning("cache_version_bump_failed", exc_info=True)


async def cache_get_json(redis, key: str) -> Any | None:
    try:
        raw = await redis.get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        logger.warning("cache_get_failed", key=key, exc_info=True)
        return None


async def cache_set_json(redis, key: str, value: Any, ttl: int) -> None:
    try:
        await redis.set(key, json.dumps(value, default=str), ex=ttl)
    except Exception:
        logger.warning("cache_set_failed", key=key, exc_info=True)


async def cache_delete(redis, key: str) -> None:
    try:
        await redis.delete(key)
    except Exception:
        logger.warning("cache_delete_failed", key=key, exc_info=True)
