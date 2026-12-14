"""Redis connection client module."""

import redis.asyncio as redis

from app.core.config import Settings, get_settings


async def create_redis_client(settings: Settings | None = None) -> redis.Redis:
    """Create an async Redis client with timeouts and periodic health checks."""
    cfg = settings or get_settings()
    return redis.from_url(
        cfg.redis_url,
        encoding="utf-8",
        decode_responses=False,
        socket_timeout=cfg.redis_socket_timeout_seconds,
        socket_connect_timeout=cfg.redis_socket_connect_timeout_seconds,
        health_check_interval=cfg.redis_health_check_interval_seconds,
        retry_on_timeout=True,
    )


async def close_redis_client(client: redis.Redis | None) -> None:
    """Close Redis client connection pool gracefully."""
    if not client:
        return
    aclose = getattr(client, "aclose", None)
    if callable(aclose):
        await aclose()
    else:
        await client.close()
