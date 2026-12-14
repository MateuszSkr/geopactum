"""Resilient Redis Pub/Sub broker with Redis Streams replay, retry, DLQ, and deduplication."""
import asyncio
import inspect
import json
import logging
import uuid
from collections import deque
from collections.abc import Awaitable, Callable

import redis.asyncio as redis
from fastapi import WebSocketDisconnect

from app.core.metrics import metrics

logger = logging.getLogger(__name__)


def _supports_streams(redis_client) -> bool:
    if redis_client is None:
        return False
    return (
        inspect.iscoroutinefunction(getattr(redis_client, "xadd", None))
        and inspect.iscoroutinefunction(getattr(redis_client, "xrange", None))
        and inspect.iscoroutinefunction(getattr(redis_client, "xrevrange", None))
    )


class PubSubBroker:
    """Manages Redis Pub/Sub publishing with optional Streams replay and resilient subscriber loops."""

    def __init__(
        self,
        redis_client: redis.Redis,
        base_retry_delay: float = 0.25,
        max_retry_delay: float = 5.0,
        publish_retries: int = 3,
        stream_maxlen: int = 500,
        stream_ttl_seconds: int = 3600,
        dlq_maxlen: int = 256,
    ):
        self.redis = redis_client
        self.base_retry_delay = base_retry_delay
        self.max_retry_delay = max_retry_delay
        self.publish_retries = max(1, publish_retries)
        self.stream_maxlen = stream_maxlen
        self.stream_ttl_seconds = stream_ttl_seconds
        self.dlq: deque[tuple[str, str]] = deque(maxlen=dlq_maxlen)

    def _stream_key(self, channel: str) -> str:
        return f"stream:{channel}"

    async def _flush_dlq_to_redis(self) -> None:
        if not self.dlq or not inspect.iscoroutinefunction(getattr(self.redis, "lpush", None)):
            return
        while self.dlq:
            channel, serialized = self.dlq[0]
            try:
                await self.redis.lpush("dlq:pubsub", json.dumps({"channel": channel, "payload": serialized}))
                if inspect.iscoroutinefunction(getattr(self.redis, "ltrim", None)):
                    await self.redis.ltrim("dlq:pubsub", 0, 999)
                self.dlq.popleft()
            except Exception:
                break

    async def publish(self, channel: str, payload: dict) -> str:
        """Attach an event_id, persist to Redis Stream if available, and publish with retry."""
        message = dict(payload)
        event_id = message.setdefault("event_id", str(uuid.uuid4()))
        serialized = json.dumps(message)
        delay = min(0.1, self.base_retry_delay)
        use_streams = _supports_streams(self.redis)

        for attempt in range(1, self.publish_retries + 1):
            try:
                pub_payload = serialized
                if use_streams:
                    stream_key = self._stream_key(channel)
                    stream_id = await self.redis.xadd(
                        stream_key,
                        {"data": serialized},
                        maxlen=self.stream_maxlen,
                        approximate=True,
                    )
                    if inspect.iscoroutinefunction(getattr(self.redis, "expire", None)):
                        await self.redis.expire(stream_key, self.stream_ttl_seconds)
                    if isinstance(stream_id, bytes):
                        stream_id = stream_id.decode("utf-8", errors="ignore")
                    if isinstance(stream_id, str) and stream_id:
                        pub_payload = json.dumps({**message, "_stream_id": stream_id})
                await self.redis.publish(channel, pub_payload)
                if self.dlq:
                    await self._flush_dlq_to_redis()
                return str(event_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if attempt >= self.publish_retries:
                    metrics.inc_pubsub_error()
                    self.dlq.append((channel, serialized))
                    logger.error(
                        "Failed to publish event %s to %s after %d attempts (queued in DLQ): %s",
                        event_id,
                        channel,
                        attempt,
                        exc,
                        extra={"event_id": str(event_id)},
                    )
                    return str(event_id)
                logger.warning(
                    "Redis publish retry %d/%d on %s (%s)",
                    attempt,
                    self.publish_retries,
                    channel,
                    exc,
                )
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.max_retry_delay)
        return str(event_id)

    async def _deliver_payload(
        self,
        channel: str,
        raw_data,
        on_message: Callable[[dict], Awaitable[bool | None]],
        seen_event_ids: deque[str],
        seen_set: set[str],
        stream_id_sink: list[str] | None = None,
    ) -> bool:
        if isinstance(raw_data, bytes):
            raw_data = raw_data.decode("utf-8")
        try:
            data_dict = json.loads(raw_data)
        except (TypeError, json.JSONDecodeError) as exc:
            logger.warning("Invalid JSON payload on channel %s: %s", channel, exc)
            return True

        embedded_stream_id = data_dict.pop("_stream_id", None) if isinstance(data_dict, dict) else None
        if embedded_stream_id and stream_id_sink is not None:
            stream_id_sink[:] = [str(embedded_stream_id)]

        event_id = data_dict.get("event_id")
        event_id_str = str(event_id) if event_id else None
        if event_id_str and event_id_str in seen_set:
            return True

        for attempt in range(1, 3):
            try:
                keep_running = await on_message(data_dict)
                if event_id_str:
                    if len(seen_event_ids) == seen_event_ids.maxlen:
                        evicted = seen_event_ids.popleft()
                        seen_set.discard(evicted)
                    seen_event_ids.append(event_id_str)
                    seen_set.add(event_id_str)
                return keep_running is not False
            except (WebSocketDisconnect, RuntimeError):
                return False
            except asyncio.CancelledError:
                raise
            except Exception:
                if attempt >= 2:
                    metrics.inc_pubsub_error()
                    self.dlq.append((f"dlq:{channel}", json.dumps(data_dict)))
                    logger.exception(
                        "Subscriber handler failed permanently for event %s on %s",
                        event_id_str,
                        channel,
                    )
                    return True
                await asyncio.sleep(0.05)
        return True

    async def subscribe_loop(
        self,
        channel: str,
        on_message: Callable[[dict], Awaitable[bool | None]],
        ready_event: asyncio.Event | None = None,
        should_continue: Callable[[], bool] | None = None,
    ) -> None:
        """
        Subscribe to a Redis channel with automatic reconnect, Stream gap-replay,
        handler error isolation, and post-delivery event_id deduplication.
        """
        seen_event_ids: deque[str] = deque(maxlen=256)
        seen_set: set[str] = set()
        delay = self.base_retry_delay
        use_streams = _supports_streams(self.redis)
        last_stream_id: str | None = None
        stream_key = self._stream_key(channel)

        if use_streams:
            try:
                latest = await self.redis.xrevrange(stream_key, count=1)
                if latest:
                    raw_id = latest[0][0]
                    last_stream_id = raw_id.decode("utf-8") if isinstance(raw_id, bytes) else str(raw_id)
                else:
                    last_stream_id = "0-0"
            except Exception:
                last_stream_id = None

        while should_continue is None or should_continue():
            pubsub = self.redis.pubsub()
            try:
                await pubsub.subscribe(channel)
                if ready_event is not None and not ready_event.is_set():
                    ready_event.set()
                delay = self.base_retry_delay

                if use_streams and last_stream_id is not None:
                    try:
                        min_id = f"({last_stream_id}" if last_stream_id != "0-0" else "0-0"
                        missed = await self.redis.xrange(stream_key, min=min_id, max="+")
                        for entry_id, fields in missed:
                            entry_id_str = entry_id.decode("utf-8") if isinstance(entry_id, bytes) else str(entry_id)
                            raw_payload = fields.get(b"data") if isinstance(fields, dict) else None
                            if raw_payload is None and isinstance(fields, dict):
                                raw_payload = fields.get("data")
                            last_stream_id = entry_id_str
                            if raw_payload is not None:
                                keep = await self._deliver_payload(
                                    channel, raw_payload, on_message, seen_event_ids, seen_set
                                )
                                if not keep:
                                    return
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.warning("Stream replay failed on %s: %s", channel, exc)

                async for message in pubsub.listen():
                    if should_continue is not None and not should_continue():
                        return
                    if not isinstance(message, dict) or message.get("type") != "message":
                        continue

                    stream_id_sink: list[str] = []
                    keep = await self._deliver_payload(
                        channel,
                        message.get("data"),
                        on_message,
                        seen_event_ids,
                        seen_set,
                        stream_id_sink=stream_id_sink,
                    )
                    if use_streams and stream_id_sink:
                        last_stream_id = stream_id_sink[0]
                    if not keep:
                        return
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Redis Pub/Sub subscriber error on %s (%s). Reconnecting in %.2fs...",
                    channel,
                    exc,
                    delay,
                )
            finally:
                try:
                    await pubsub.unsubscribe(channel)
                except Exception:
                    pass
                try:
                    await pubsub.close()
                except Exception:
                    pass

            if should_continue is not None and not should_continue():
                return

            await asyncio.sleep(delay)
            delay = min(delay * 2, self.max_retry_delay)
