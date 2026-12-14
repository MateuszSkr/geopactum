"""WebSocket handlers for the lobby room lifecycle and Pub/Sub updates."""
import asyncio
import logging

import redis.asyncio as redis
from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.routes.handlers.ws_common import iter_ws_json_messages
from app.services.pubsub import PubSubBroker

logger = logging.getLogger(__name__)

_ALLOWED_LOBBY_EVENTS = {
    "update_players",
    "status",
    "game_start",
    "bot_countdown",
    "bot_added",
}


async def ws_timeout_killer(websocket: WebSocket, timeout_seconds: int = 1500):
    """Close connection after idle timeout if not already closed."""
    await asyncio.sleep(timeout_seconds)
    try:
        await websocket.close(code=1000, reason="Session timeout")
    except Exception:
        pass


async def handle_lobby_pubsub(
    room_id: str,
    websocket: WebSocket,
    redis_client: redis.Redis,
    websocket_manager,
    pubsub_broker: PubSubBroker | None = None,
    ready_event: asyncio.Event | None = None,
):
    """Subscribe to lobby Redis channel with retry/dedup and forward updates to client."""
    broker = pubsub_broker or PubSubBroker(redis_client)
    channel = f"room:updates:{room_id}"

    async def on_message(data_dict: dict) -> bool:
        if websocket.application_state != WebSocketState.CONNECTED:
            return False
        if data_dict.get("type") in _ALLOWED_LOBBY_EVENTS:
            try:
                await websocket_manager.send_message(websocket, data_dict)
            except (WebSocketDisconnect, RuntimeError):
                return False
        return True

    await broker.subscribe_loop(
        channel=channel,
        on_message=on_message,
        ready_event=ready_event,
        should_continue=lambda: websocket.application_state == WebSocketState.CONNECTED,
    )


async def handle_lobby_ws(
    websocket: WebSocket,
    max_message_bytes: int = 4096,
    max_messages_per_second: int = 10,
    heartbeat_interval_seconds: float = 30.0,
    max_missed_heartbeats: int = 2,
):
    """Listen for incoming lobby WebSocket messages until disconnect with rate, size, and heartbeat guards."""
    try:
        async for _ in iter_ws_json_messages(
            websocket,
            max_message_bytes=max_message_bytes,
            max_messages_per_second=max_messages_per_second,
            heartbeat_interval_seconds=heartbeat_interval_seconds,
            max_missed_heartbeats=max_missed_heartbeats,
            context_label="lobby WS",
        ):
            pass
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("Lobby WebSocket receive loop ended with error: %s", exc)
