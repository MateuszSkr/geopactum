"""Shared WebSocket receive loop with heartbeat liveness, rate limiting, and size guards."""
import asyncio
import json
import logging
import time
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


async def iter_ws_json_messages(
    websocket: WebSocket,
    *,
    max_message_bytes: int,
    max_messages_per_second: int,
    heartbeat_interval_seconds: float,
    max_missed_heartbeats: int,
    context_label: str,
    log_extra: dict[str, Any] | None = None,
    log_malformed: bool = False,
) -> AsyncIterator[Any]:
    """Yield decoded JSON payloads from `websocket`, handling ping/pong, rate limits, and size caps."""
    msg_timestamps: deque[float] = deque()
    missed_heartbeats = 0
    extra = log_extra or {}

    while True:
        try:
            raw_text = await asyncio.wait_for(
                websocket.receive_text(),
                timeout=heartbeat_interval_seconds,
            )
            missed_heartbeats = 0
        except TimeoutError:
            missed_heartbeats += 1
            if missed_heartbeats > max_missed_heartbeats:
                logger.info(
                    "Closing unresponsive %s after %d missed heartbeats",
                    context_label,
                    missed_heartbeats,
                )
                try:
                    await websocket.close(code=1001, reason="Heartbeat timeout")
                except Exception:
                    pass
                return
            try:
                await websocket.send_text(json.dumps({"type": "ping"}))
            except Exception:
                return
            continue

        now = time.monotonic()
        while msg_timestamps and (now - msg_timestamps[0]) > 1.0:
            msg_timestamps.popleft()
        if len(msg_timestamps) >= max_messages_per_second:
            logger.warning("Rate-limited WS message flood (%s)", context_label, extra=extra)
            continue
        msg_timestamps.append(now)

        if len(raw_text.encode("utf-8", errors="ignore")) > max_message_bytes:
            logger.warning(
                "Ignored oversized WS message (%d bytes, %s)",
                len(raw_text),
                context_label,
                extra=extra,
            )
            continue

        try:
            parsed = json.loads(raw_text)
        except (json.JSONDecodeError, TypeError) as exc:
            if log_malformed:
                logger.warning(
                    "Ignored malformed WS message (%s): %s",
                    context_label,
                    exc,
                    extra=extra,
                )
            continue

        if isinstance(parsed, dict):
            msg_type = parsed.get("type")
            if msg_type == "pong":
                continue
            if msg_type == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
                continue

        yield parsed

