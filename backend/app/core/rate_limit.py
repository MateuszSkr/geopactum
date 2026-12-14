"""Shared trusted-proxy client IP resolution and Redis-backed rate limiting."""
import hashlib
import hmac
import ipaddress
import logging
import time
from collections import defaultdict, deque
from collections.abc import Iterable

from starlette.requests import HTTPConnection

from app.core.config import get_settings
from app.core.metrics import metrics

logger = logging.getLogger(__name__)

_rate_hits: dict[str, deque[float]] = defaultdict(deque)
_MAX_IN_MEMORY_RATE_KEYS = 4096


def _parse_trusted_networks(cidrs: Iterable[str]) -> list[ipaddress._BaseNetwork]:
    networks: list[ipaddress._BaseNetwork] = []
    for raw in cidrs:
        text = str(raw).strip()
        if not text or text == "*":
            continue
        try:
            networks.append(ipaddress.ip_network(text, strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted_proxy(ip_str: str, networks: list[ipaddress._BaseNetwork]) -> bool:
    if not ip_str:
        return False
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return any(addr in net for net in networks)


def resolve_client_ip(
    conn: HTTPConnection,
    trusted_proxy_cidrs: Iterable[str] | None = None,
) -> str:
    """
    Resolve client IP safely. Only honors X-Real-IP / rightmost untrusted X-Forwarded-For
    entry when the immediate TCP peer is within `trusted_proxy_cidrs`.
    """
    peer_host = conn.client.host if conn.client else ""
    if trusted_proxy_cidrs is None:
        settings = getattr(getattr(conn, "app", None), "state", None)
        cfg = getattr(settings, "settings", None)
        cidrs = getattr(
            cfg,
            "trusted_proxy_cidrs",
            ("127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"),
        )
    else:
        cidrs = trusted_proxy_cidrs

    networks = _parse_trusted_networks(cidrs)
    if peer_host and _is_trusted_proxy(peer_host, networks):
        real_ip = conn.headers.get("x-real-ip")
        if real_ip:
            candidate = real_ip.strip()
            try:
                ipaddress.ip_address(candidate)
                return candidate
            except ValueError:
                pass

        forwarded = conn.headers.get("x-forwarded-for")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            for candidate in reversed(parts):
                try:
                    ipaddress.ip_address(candidate)
                except ValueError:
                    continue
                if not _is_trusted_proxy(candidate, networks):
                    return candidate
            if parts:
                return parts[-1]

    return peer_host or "unknown"


def _hash_client_ip(client_ip: str, secret: str | None = None) -> str:
    """Pseudonymize client IP with HMAC-SHA256 so raw IPs are never stored in Redis or memory."""
    key = secret if secret is not None else get_settings().session_secret_key
    return hmac.new(key.encode("utf-8"), client_ip.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


_RATE_LIMIT_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 or redis.call('TTL', KEYS[1]) == -1 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
end
return current
"""


async def allow_rate_limited_request(
    scope: str,
    client_ip: str,
    window_seconds: int,
    max_requests: int,
    redis_client=None,
    secret: str | None = None,
) -> bool:
    """Check and increment fixed-window rate limit counter atomically in Redis with in-memory fallback."""
    ip_hash = _hash_client_ip(client_ip, secret=secret)
    if redis_client is not None:
        key = f"ratelimit:{scope}:{ip_hash}"
        try:
            eval_fn = getattr(redis_client, "eval", None)
            if callable(eval_fn):
                count = await eval_fn(_RATE_LIMIT_LUA, 1, key, int(window_seconds))
            else:
                count = await redis_client.incr(key)
                if count == 1:
                    await redis_client.expire(key, window_seconds)
            return int(count) <= max_requests
        except Exception as exc:
            metrics.inc_rate_limit_fallback()
            logger.warning("Redis rate limiter failed for scope=%s; using in-memory fallback: %s", scope, exc)

    now = time.monotonic()
    bucket_key = f"{scope}:{ip_hash}"
    if bucket_key in _rate_hits:
        bucket = _rate_hits.pop(bucket_key)
        _rate_hits[bucket_key] = bucket
    else:
        if len(_rate_hits) >= _MAX_IN_MEMORY_RATE_KEYS:
            stale = [k for k, q in _rate_hits.items() if not q or (now - q[-1]) > window_seconds]
            for k in stale:
                _rate_hits.pop(k, None)
            while len(_rate_hits) >= _MAX_IN_MEMORY_RATE_KEYS:
                oldest_key = next(iter(_rate_hits), None)
                if oldest_key is None:
                    break
                _rate_hits.pop(oldest_key, None)
        bucket = _rate_hits[bucket_key]

    while bucket and (now - bucket[0]) > window_seconds:
        bucket.popleft()
    if len(bucket) >= max_requests:
        return False
    bucket.append(now)
    return True

